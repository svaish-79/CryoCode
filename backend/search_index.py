"""In-memory place search over a baked BreatheMap corridor (100% stdlib).

Indexes curated landmarks and unique named street edges from the baked JSON.GZ
graph, with optional on-demand OpenStreetMap Nominatim fallback bounded to the
corridor box (never called on keystroke).
"""

from __future__ import annotations

from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _format_highway(raw: str) -> str:
    label = (raw or "road").replace("_", " ").strip()
    return label.capitalize() if label else "Road"


def _normalize_bbox(bbox: list[float]) -> tuple[float, float, float, float] | None:
    """Return (min_lon, min_lat, max_lon, max_lat) regardless of stored order."""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    a, b, c, d = (float(x) for x in bbox)
    # Bengaluru lat is ~12.9, lon is ~77.6
    if abs(a) < 40 and abs(c) < 40 and abs(b) > 50 and abs(d) > 50:
        min_lat, max_lat = min(a, c), max(a, c)
        min_lon, max_lon = min(b, d), max(b, d)
    else:
        min_lon, max_lon = min(a, c), max(a, c)
        min_lat, max_lat = min(b, d), max(b, d)
    return (min_lon, min_lat, max_lon, max_lat)


def _match_rank(name_lower: str, query_lower: str) -> int | None:
    if name_lower == query_lower:
        return 0
    if name_lower.startswith(query_lower):
        return 1
    words = name_lower.replace("-", " ").replace(",", " ").split()
    if any(w.startswith(query_lower) for w in words):
        return 2
    if query_lower in name_lower:
        return 3
    return None


class CorridorSearchIndex:
    def __init__(self, graph_data: dict[str, Any]) -> None:
        self.bbox = _normalize_bbox(graph_data.get("bbox") or [])
        self.items: list[dict[str, Any]] = []
        self.landmark_count = 0
        self.street_count = 0

        seen_landmark_labels: set[str] = set()
        for lm in graph_data.get("landmarks") or []:
            label = str(lm.get("label") or lm.get("id") or "").strip()
            if not label:
                continue
            lat = float(lm["lat"])
            lon = float(lm["lon"])
            self.items.append({
                "label": label,
                "name_lower": label.lower(),
                "kind": "landmark",
                "landmark_id": str(lm.get("id") or ""),
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "subtitle": "Corridor landmark",
                "score_len": 1e9,
            })
            seen_landmark_labels.add(label.lower())
            self.landmark_count += 1

        grouped: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"label": "", "len_m": 0.0, "highways": Counter(), "pts": []}
        )
        for edge in graph_data.get("edges") or []:
            raw_name = edge.get("name")
            if isinstance(raw_name, list):
                name = str(raw_name[0]).strip() if raw_name else ""
            else:
                name = str(raw_name or "").strip()
            if not name:
                continue
            key = name.lower()
            if key in seen_landmark_labels:
                continue
            bucket = grouped[key]
            if not bucket["label"]:
                bucket["label"] = name
            bucket["len_m"] += float(edge.get("len_m") or 0.0)
            bucket["highways"][str(edge.get("highway") or "road")] += 1
            for pt in edge.get("geom") or []:
                if isinstance(pt, (list, tuple)) and len(pt) >= 2:
                    bucket["pts"].append((float(pt[0]), float(pt[1])))

        for key, bucket in grouped.items():
            pts = bucket["pts"]
            if not pts:
                continue
            avg_lat = sum(p[0] for p in pts) / len(pts)
            avg_lon = sum(p[1] for p in pts) / len(pts)
            # Snap pin to an actual road vertex closest to the street centroid
            snap_lat, snap_lon = min(
                pts, key=lambda p: (p[0] - avg_lat) ** 2 + (p[1] - avg_lon) ** 2
            )
            top_hw = bucket["highways"].most_common(1)[0][0]
            len_m = bucket["len_m"]
            len_txt = f"{len_m / 1000.0:.1f} km" if len_m >= 1000 else f"{int(round(len_m))} m"
            self.items.append({
                "label": bucket["label"],
                "name_lower": key,
                "kind": "street",
                "lat": round(snap_lat, 6),
                "lon": round(snap_lon, 6),
                "subtitle": f"{_format_highway(top_hw)} · {len_txt}",
                "score_len": len_m,
            })
            self.street_count += 1

    @classmethod
    def from_gzip_path(cls, path: Path) -> "CorridorSearchIndex":
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return cls(json.load(fh))

    def _public(self, item: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {
            "label": item["label"],
            "kind": item["kind"],
            "lat": item["lat"],
            "lon": item["lon"],
            "subtitle": item["subtitle"],
        }
        if item.get("landmark_id"):
            out["landmark_id"] = item["landmark_id"]
        return out

    def search_local(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        q = (query or "").strip().lower()
        if not q:
            landmarks = [i for i in self.items if i["kind"] == "landmark"]
            return [self._public(i) for i in landmarks[:limit]]

        hits: list[tuple[int, int, float, str, dict[str, Any]]] = []
        for item in self.items:
            rank = _match_rank(item["name_lower"], q)
            if rank is None:
                continue
            kind_pri = 0 if item["kind"] == "landmark" else 1
            hits.append((rank, kind_pri, -item["score_len"], item["name_lower"], item))
        hits.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
        return [self._public(h[4]) for h in hits[:limit]]

    def search_osm_bounded(self, query: str, limit: int = 5) -> tuple[list[dict[str, Any]], str]:
        q = (query or "").strip()
        if len(q) < 2:
            return [], ""
        if not self.bbox:
            return [], "Corridor bounding box unavailable."
        min_lon, min_lat, max_lon, max_lat = self.bbox
        params = urlencode({
            "q": q,
            "format": "jsonv2",
            "limit": str(max(1, min(limit, 8))),
            "countrycodes": "in",
            "viewbox": f"{min_lon},{max_lat},{max_lon},{min_lat}",
            "bounded": "1",
        })
        url = f"https://nominatim.openstreetmap.org/search?{params}"
        req = Request(
            url,
            headers={"User-Agent": "BreatheMap-CryoCode/1.0 (Bengaluru student project)"},
        )
        try:
            with urlopen(req, timeout=4.5) as resp:
                rows = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return [], f"OSM lookup unavailable: {exc}"

        out: list[dict[str, Any]] = []
        for r in rows or []:
            display = str(r.get("display_name") or "").strip()
            name = str(r.get("name") or (display.split(",")[0] if display else q)).strip()
            sub_parts = [p.strip() for p in display.split(",")[1:3] if p.strip()]
            out.append({
                "label": name,
                "kind": "osm",
                "lat": round(float(r["lat"]), 6),
                "lon": round(float(r["lon"]), 6),
                "subtitle": ", ".join(sub_parts) or "OSM place in corridor",
            })
        return out, ""