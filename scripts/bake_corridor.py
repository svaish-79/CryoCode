"""One-time offline corridor graph baker for BreatheMap.

Fetches OpenStreetMap walkable/cyclable ways and traffic signal nodes via:
  1. Active public Overpass API mirrors (lz4.overpass-api.de first)
  2. One-shot Geofabrik Postpass (PostGIS SQL) fallback if Overpass is overloaded
  3. Optional local --osm-file JSON export

Caches the raw OSM pull in the OS temp folder so re-runs do not re-query Overpass.
Samples Copernicus DEM GLO-90 elevations on a 0.002 deg (~220 m) grid via
Open-Meteo (434 pts = 5 batches, staying under the 600 calls/min free limit) and
bilinearly interpolates elevations onto every road node.

100% Python standard library — no pip install required.
"""

from __future__ import annotations

import argparse
from collections import deque
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

OVERPASS_ENDPOINTS = [
    "https://lz4.overpass-api.de/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://maps.vk.com/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
POSTPASS_ENDPOINT = "https://postpass.geofabrik.de/api/0.2/interpreter"
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
USER_AGENT = "BreatheMap-Baker/1.0 (Winter Hacks 2026 student hackathon; one-time corridor bake)"

HIGHWAY_CLASSES = (
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "pedestrian",
    "footway",
    "path",
    "cycleway",
)
HIGHWAY_REGEX = "^(" + "|".join(HIGHWAY_CLASSES) + ")$"

CORRIDORS = {
    "blr-central": {
        "name": "Bengaluru Central (Cubbon Park - MG Road - Indiranagar)",
        # (south, west, north, east)
        "bbox": (12.963, 77.584, 12.988, 77.644),
        "center": (12.9756, 77.6069),
        "landmarks": [
            {"id": "vidhana_soudha", "label": "Vidhana Soudha", "lat": 12.9796, "lon": 77.5906},
            {"id": "cubbon_park", "label": "Cubbon Park", "lat": 12.9747, "lon": 77.5930},
            {"id": "mg_road_metro", "label": "MG Road Metro", "lat": 12.9756, "lon": 77.6069},
            {"id": "brigade_road", "label": "Brigade Road", "lat": 12.9706, "lon": 77.6067},
            {"id": "ulsoor_lake", "label": "Ulsoor Lake", "lat": 12.9815, "lon": 77.6192},
            {"id": "indiranagar_metro", "label": "Indiranagar Metro", "lat": 12.9786, "lon": 77.6389},
        ],
    }
}


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def _post_json(url: str, form_data: dict[str, str], timeout_s: int = 90) -> dict:
    payload = urllib.parse.urlencode(form_data).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        method="POST",
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        status = getattr(resp, "status", "?")
        raw = resp.read().decode("utf-8", errors="replace").strip()
        if not raw:
            raise RuntimeError(f"HTTP {status} returned empty response body")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            snippet = raw[:180].replace("\n", " ")
            raise RuntimeError(f"HTTP {status} non-JSON response ({exc}): {snippet!r}") from exc


def fetch_overpass(bbox: tuple[float, float, float, float]) -> dict:
    s, w, n, e = bbox
    query = (
        "[out:json][timeout:60];\n"
        "(\n"
        f'  way["highway"~"{HIGHWAY_REGEX}"]["access"!~"^(private|no)$"]'
        f'["indoor"!="yes"]["area"!="yes"]({s},{w},{n},{e});\n'
        f'  node["highway"="traffic_signals"]({s},{w},{n},{e});\n'
        ");\n"
        "out body;\n"
        ">;\n"
        "out skel qt;\n"
    )
    last_err = None
    for endpoint in OVERPASS_ENDPOINTS:
        print(f"[Overpass] Querying {endpoint}...")
        try:
            data = _post_json(endpoint, {"data": query}, timeout_s=75)
            elements = data.get("elements")
            if not isinstance(elements, list) or not elements:
                remark = str(data.get("remark", ""))[:180]
                raise RuntimeError(f"Empty elements list. remark={remark!r}")
            print(f"[Overpass] Success: received {len(elements)} elements.")
            return data
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, RuntimeError) as exc:
            last_err = exc
            print(f"[Overpass] Failed: {exc}")
            time.sleep(1.5)

    raise RuntimeError(f"All Overpass endpoints failed: {last_err}")


def fetch_postpass_as_osm(bbox: tuple[float, float, float, float]) -> dict:
    s, w, n, e = bbox
    hw_in = ",".join(f"'{h}'" for h in HIGHWAY_CLASSES)
    env = f"ST_MakeEnvelope({w}, {s}, {e}, {n}, 4326)"

    ways_sql = (
        "SELECT osm_id, tags, geom FROM postpass_line "
        f"WHERE geom && {env} "
        f"AND tags->>'highway' IN ({hw_in}) "
        "AND COALESCE(tags->>'access', '') NOT IN ('private', 'no') "
        "AND COALESCE(tags->>'indoor', '') <> 'yes' "
        "AND COALESCE(tags->>'area', '') <> 'yes'"
    )
    sig_sql = (
        "SELECT osm_id, geom FROM postpass_point "
        f"WHERE geom && {env} "
        "AND tags->>'highway' = 'traffic_signals'"
    )

    print(f"[Postpass] Falling back to one-shot Geofabrik query at {POSTPASS_ENDPOINT}...")
    ways_gj = _post_json(POSTPASS_ENDPOINT, {"data": ways_sql}, timeout_s=90)
    way_features = ways_gj.get("features") or []
    if not way_features:
        raise RuntimeError("Postpass returned 0 highway features.")
    time.sleep(1.0)
    sig_gj = _post_json(POSTPASS_ENDPOINT, {"data": sig_sql}, timeout_s=60)
    sig_features = sig_gj.get("features") or []

    nodes_map: dict[tuple[float, float], dict] = {}
    way_elements: list[dict] = []

    def get_or_add_node(lat: float, lon: float) -> int:
        key = (round(float(lat), 6), round(float(lon), 6))
        existing = nodes_map.get(key)
        if existing is not None:
            return existing["id"]
        nid = len(nodes_map) + 1
        nodes_map[key] = {"type": "node", "id": nid, "lat": key[0], "lon": key[1]}
        return nid

    def add_linestring(coords: list, tags: dict, way_idx: int) -> None:
        if len(coords) < 2:
            return
        nids = [get_or_add_node(pt[1], pt[0]) for pt in coords if len(pt) >= 2]
        if len(nids) >= 2:
            way_elements.append(
                {
                    "type": "way",
                    "id": way_idx,
                    "nodes": nids,
                    "tags": {
                        "highway": tags.get("highway") or "unclassified",
                        "name": tags.get("name") or "",
                    },
                }
            )

    way_counter = 1
    for feat in way_features:
        geom = feat.get("geometry") or {}
        props = feat.get("properties") or {}
        tags = props.get("tags", props)
        if isinstance(tags, str):
            tags = json.loads(tags)
        if not isinstance(tags, dict):
            tags = {}

        gtype = geom.get("type")
        coords = geom.get("coordinates") or []
        if gtype == "LineString":
            add_linestring(coords, tags, way_counter)
            way_counter += 1
        elif gtype == "MultiLineString":
            for part in coords:
                add_linestring(part, tags, way_counter)
                way_counter += 1

    for feat in sig_features:
        geom = feat.get("geometry") or {}
        if geom.get("type") == "Point":
            coords = geom.get("coordinates") or []
            if len(coords) >= 2:
                key = (round(float(coords[1]), 6), round(float(coords[0]), 6))
                if key in nodes_map:
                    nodes_map[key]["tags"] = {"highway": "traffic_signals"}

    return {"elements": list(nodes_map.values()) + way_elements}


def fetch_osm_data(corridor_id: str, bbox: tuple[float, float, float, float]) -> dict:
    cache_path = Path(tempfile.gettempdir()) / f"breathemap_{corridor_id}_osm.json"
    if cache_path.exists():
        print(f"[Cache] Reusing cached OSM data from {cache_path}")
        return json.loads(cache_path.read_text(encoding="utf-8"))

    try:
        data = fetch_overpass(bbox)
    except RuntimeError as overpass_err:
        print(f"[Fallback] Overpass unavailable ({overpass_err}). Trying Postpass...")
        data = fetch_postpass_as_osm(bbox)

    cache_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(f"[Cache] Saved raw OSM data to {cache_path}")
    return data


def simplify_geom(points: list[tuple[float, float]], max_pts: int = 12) -> list[list[float]]:
    if len(points) <= max_pts:
        chosen = points
    else:
        idxs = [round(i * (len(points) - 1) / (max_pts - 1)) for i in range(max_pts)]
        chosen = [points[i] for i in idxs]
    return [[round(lat, 5), round(lon, 5)] for lat, lon in chosen]


def build_simplified_graph(osm_data: dict) -> tuple[list[tuple[float, float, int]], list[dict]]:
    coords: dict[int, tuple[float, float]] = {}
    signal_nodes: set[int] = set()
    raw_ways: list[tuple[list[int], str, str]] = []

    for el in osm_data.get("elements", []):
        etype = el.get("type")
        if etype == "node":
            nid = el["id"]
            if "lat" in el and "lon" in el:
                coords[nid] = (float(el["lat"]), float(el["lon"]))
            if (el.get("tags") or {}).get("highway") == "traffic_signals":
                signal_nodes.add(nid)
        elif etype == "way":
            nds = el.get("nodes", [])
            tags = el.get("tags") or {}
            hw = tags.get("highway") or "unclassified"
            name = tags.get("name") or ""
            if len(nds) >= 2:
                raw_ways.append((nds, hw, name))

    if not raw_ways:
        raise RuntimeError("No walkable/cyclable ways found in OSM data.")

    ways: list[tuple[list[int], str, str]] = []
    node_count: dict[int, int] = {}
    for nds, hw, name in raw_ways:
        valid = [nid for nid in nds if nid in coords]
        if len(valid) >= 2:
            ways.append((valid, hw, name))
            for nid in valid:
                node_count[nid] = node_count.get(nid, 0) + 1

    kept: set[int] = {nid for nid, c in node_count.items() if c >= 2}
    for valid, _, _ in ways:
        kept.add(valid[0])
        kept.add(valid[-1])
    kept |= signal_nodes & set(node_count.keys())

    temp_edges: list[dict] = []
    adj: dict[int, list[int]] = {}
    for valid, hw, name in ways:
        chain = [valid[0]]
        for nid in valid[1:]:
            chain.append(nid)
            if nid in kept:
                u, v = chain[0], chain[-1]
                if u != v:
                    pts = [coords[p] for p in chain]
                    length = sum(
                        haversine_m(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
                        for i in range(len(pts) - 1)
                    )
                    if length >= 1.0:
                        brg = bearing_deg(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1])
                        temp_edges.append(
                            {
                                "u_osm": u,
                                "v_osm": v,
                                "len_m": round(length, 1),
                                "bearing_deg": round(brg, 1),
                                "highway": hw,
                                "name": name,
                                "geom": simplify_geom(pts),
                            }
                        )
                        adj.setdefault(u, []).append(v)
                        adj.setdefault(v, []).append(u)
                chain = [nid]

    if not temp_edges:
        raise RuntimeError("No edges created after simplification.")

    visited: set[int] = set()
    best_comp: set[int] = set()
    for start in adj:
        if start in visited:
            continue
        comp: set[int] = set()
        q = deque([start])
        visited.add(start)
        while q:
            cur = q.popleft()
            comp.add(cur)
            for nxt in adj.get(cur, []):
                if nxt not in visited:
                    visited.add(nxt)
                    q.append(nxt)
        if len(comp) > len(best_comp):
            best_comp = comp

    surviving_osm = sorted(best_comp)
    osm_to_idx = {nid: idx for idx, nid in enumerate(surviving_osm)}

    nodes = [
        (
            round(coords[nid][0], 5),
            round(coords[nid][1], 5),
            1 if nid in signal_nodes else 0,
        )
        for nid in surviving_osm
    ]
    edges: list[dict] = []
    for e in temp_edges:
        if e["u_osm"] in osm_to_idx and e["v_osm"] in osm_to_idx:
            edges.append(
                {
                    "id": len(edges),
                    "u": osm_to_idx[e["u_osm"]],
                    "v": osm_to_idx[e["v_osm"]],
                    "len_m": e["len_m"],
                    "bearing_deg": e["bearing_deg"],
                    "highway": e["highway"],
                    "name": e["name"],
                    "geom": e["geom"],
                }
            )

    sig_kept = sum(1 for _, _, s in nodes if s == 1)
    print(
        f"[Graph] Simplified to largest component: "
        f"{len(nodes)} nodes ({sig_kept} traffic signals), {len(edges)} edges."
    )
    return nodes, edges


def fetch_elevations_grid(
    nodes: list[tuple[float, float, int]],
    bbox: tuple[float, float, float, float],
    step_deg: float = 0.002,
) -> list[float]:
    s, w, n, e = bbox
    n_rows = max(2, math.ceil((n - s) / step_deg) + 1)
    n_cols = max(2, math.ceil((e - w) / step_deg) + 1)
    lat_vals = [round(s + r * step_deg, 5) for r in range(n_rows)]
    lon_vals = [round(w + c * step_deg, 5) for c in range(n_cols)]

    grid_pts = [(lat, lon) for lat in lat_vals for lon in lon_vals]
    batch_size = 100
    total_batches = math.ceil(len(grid_pts) / batch_size)
    raw_elevs: list[float | None] = []

    print(
        f"[Elevation] Sampling {n_rows}x{n_cols} DEM grid ({len(grid_pts)} points, "
        f"{total_batches} batches) — well under Open-Meteo's 600 calls/min free limit..."
    )

    for b_idx in range(total_batches):
        chunk = grid_pts[b_idx * batch_size : (b_idx + 1) * batch_size]
        lats = ",".join(f"{lat:.5f}" for lat, _ in chunk)
        lons = ",".join(f"{lon:.5f}" for _, lon in chunk)
        url = f"{OPEN_METEO_ELEVATION_URL}?latitude={lats}&longitude={lons}"

        success = False
        for attempt in range(3):
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                    batch_elev = payload.get("elevation")
                    if not isinstance(batch_elev, list) or len(batch_elev) != len(chunk):
                        raise RuntimeError(f"Unexpected elevation payload length on batch {b_idx + 1}")
                    raw_elevs.extend(
                        float(v) if isinstance(v, (int, float)) else None
                        for v in batch_elev
                    )
                    success = True
                    break
            except urllib.error.HTTPError as exc:
                wait_s = 65.0 if exc.code == 429 else 3.0 * (2 ** attempt)
                print(
                    f"[Elevation] Batch {b_idx + 1}/{total_batches} HTTP {exc.code} — "
                    f"retry {attempt + 1}/3 in {wait_s:.0f}s..."
                )
                time.sleep(wait_s)
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
                wait_s = 3.0 * (2 ** attempt)
                print(
                    f"[Elevation] Batch {b_idx + 1}/{total_batches} error ({exc}) — "
                    f"retry {attempt + 1}/3 in {wait_s:.0f}s..."
                )
                time.sleep(wait_s)

        if not success:
            raise RuntimeError(f"Failed fetching DEM grid on batch {b_idx + 1}/{total_batches}")

        print(f"[Elevation] Batch {b_idx + 1}/{total_batches} done.")
        if b_idx + 1 < total_batches:
            time.sleep(1.5)

    valid_vals = [v for v in raw_elevs if v is not None]
    if not valid_vals:
        raise RuntimeError("No valid elevation values returned by Open-Meteo.")
    median_elev = round(statistics.median(valid_vals), 1)
    cleaned_flat = [v if v is not None else median_elev for v in raw_elevs]
    grid = [cleaned_flat[r * n_cols : (r + 1) * n_cols] for r in range(n_rows)]

    # Bilinear interpolation from DEM grid onto every road node
    elevations: list[float] = []
    for lat, lon, _ in nodes:
        fr = max(0.0, min(n_rows - 1.0, (lat - s) / step_deg))
        fc = max(0.0, min(n_cols - 1.0, (lon - w) / step_deg))
        r0 = min(int(fr), n_rows - 2)
        c0 = min(int(fc), n_cols - 2)
        dr = fr - r0
        dc = fc - c0
        z00 = grid[r0][c0]
        z01 = grid[r0][c0 + 1]
        z10 = grid[r0 + 1][c0]
        z11 = grid[r0 + 1][c0 + 1]
        z = (
            (1.0 - dr) * (1.0 - dc) * z00
            + (1.0 - dr) * dc * z01
            + dr * (1.0 - dc) * z10
            + dr * dc * z11
        )
        elevations.append(round(z, 1))

    print(
        f"[Elevation] Bilinear interpolation complete for {len(nodes)} nodes. "
        f"Range: {min(elevations):.1f} m to {max(elevations):.1f} m "
        f"(grid median {median_elev:.1f} m)."
    )
    return elevations


def snap_landmarks(
    landmarks_cfg: list[dict], nodes: list[tuple[float, float, int]]
) -> list[dict]:
    snapped = []
    for lm in landmarks_cfg:
        best_idx = 0
        best_d = float("inf")
        for idx, (lat, lon, _) in enumerate(nodes):
            d = haversine_m(lm["lat"], lm["lon"], lat, lon)
            if d < best_d:
                best_d = d
                best_idx = idx
        n_lat, n_lon, _ = nodes[best_idx]
        snapped.append(
            {
                "id": lm["id"],
                "label": lm["label"],
                "node": best_idx,
                "lat": n_lat,
                "lon": n_lon,
                "snap_m": round(best_d, 1),
            }
        )
        print(f"[Landmark] {lm['label']} -> node {best_idx} ({best_d:.1f} m away)")
    return snapped


def bake(corridor_id: str, out_dir: Path, osm_file: Path | None = None) -> Path:
    if corridor_id not in CORRIDORS:
        raise ValueError(f"Unknown corridor '{corridor_id}'. Choices: {list(CORRIDORS)}")

    cfg = CORRIDORS[corridor_id]
    print(f"=== Baking corridor: {corridor_id} — {cfg['name']} ===")

    if osm_file is not None:
        print(f"[Input] Loading local OSM JSON from {osm_file}...")
        osm_data = json.loads(osm_file.read_text(encoding="utf-8"))
    else:
        osm_data = fetch_osm_data(corridor_id, cfg["bbox"])

    raw_nodes, edges = build_simplified_graph(osm_data)
    elevations = fetch_elevations_grid(raw_nodes, cfg["bbox"], step_deg=0.002)

    final_nodes = [
        [lat, lon, elev, is_sig]
        for (lat, lon, is_sig), elev in zip(raw_nodes, elevations)
    ]

    for e in edges:
        eu = elevations[e["u"]]
        ev = elevations[e["v"]]
        len_m = max(e["len_m"], 1.0)
        raw_grade = ((ev - eu) / len_m) * 100.0
        damp = min(1.0, len_m / 45.0)
        e["grade_pct"] = round(max(-10.0, min(10.0, raw_grade * damp)), 2)

    landmarks = snap_landmarks(cfg["landmarks"], raw_nodes)

    output = {
        "corridor_id": corridor_id,
        "name": cfg["name"],
        "bbox": list(cfg["bbox"]),
        "center": list(cfg["center"]),
        "baked_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sources": {
            "roads": "OpenStreetMap contributors (ODbL)",
            "elevation": "Copernicus DEM GLO-90 via Open-Meteo Elevation API (bilinearly interpolated from 0.002 deg grid)",
        },
        "landmarks": landmarks,
        "nodes": final_nodes,
        "edges": edges,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{corridor_id}.json.gz"
    raw_json = json.dumps(output, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    with gzip.open(out_path, "wb", compresslevel=9) as gz:
        gz.write(raw_json)

    gz_kb = out_path.stat().st_size / 1024
    raw_kb = len(raw_json) / 1024
    print(f"\n[Done] Wrote {out_path}")
    print(f"       Raw JSON: {raw_kb:.1f} KB | Gzipped: {gz_kb:.1f} KB")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Bake BreatheMap corridor graph.")
    parser.add_argument("--corridor", default="blr-central", choices=list(CORRIDORS))
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "corridors",
    )
    parser.add_argument(
        "--osm-file",
        type=Path,
        default=None,
        help="Optional pre-downloaded Overpass JSON file.",
    )
    args = parser.parse_args()
    bake(args.corridor, args.out_dir, args.osm_file)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\n[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(1)