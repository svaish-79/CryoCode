"""Local dev mirror of backend/lambda_api.py (100% Python stdlib).

Serves the exact same JSON contracts on http://127.0.0.1:8000 using the real
baked corridor graph and live Open-Meteo snapshot so frontend development never
waits on AWS account activation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import time
from urllib.parse import parse_qs, urlparse
import uuid

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from lambda_api import FALLBACK_ENV, _mask_email
from router import CorridorGraph
from search_index import CorridorSearchIndex

GRAPH_PATH = ROOT / "data" / "corridors" / "blr-central.json.gz"
SNAP_PATH = ROOT / "data" / "live_blr-central.json"

GRAPH = CorridorGraph.from_gzip_path(GRAPH_PATH)
SEARCH_INDEX = CorridorSearchIndex.from_gzip_path(GRAPH_PATH)
WATCHES: list[dict] = []


def _load_snapshot() -> tuple[dict, str]:
    if SNAP_PATH.exists():
        return json.loads(SNAP_PATH.read_text(encoding="utf-8")), "local_live_open_meteo"
    now = int(time.time())
    return {
        "corridor_id": GRAPH.corridor_id,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fetched_epoch": now,
        "sources": {"air_quality": "fallback", "meteorology": "fallback"},
        "hourly": [dict(FALLBACK_ENV) for _ in range(12)],
    }, "fallback_static"


def _staleness_min(snap: dict) -> float:
    epoch = snap.get("fetched_epoch")
    if isinstance(epoch, (int, float)):
        return max(0.0, round((time.time() - float(epoch)) / 60.0, 1))
    return 0.0


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        qs = parse_qs(parsed.query)
        snap, src = _load_snapshot()
        cur = (snap.get("hourly") or [{}])[0]

        if path == "/health":
            self._send_json(200, {
                "status": "ok",
                "service": "BreatheMap Local Dev API",
                "corridors": [GRAPH.corridor_id],
                "data_source": src,
                "fetched_at": snap.get("fetched_at", ""),
                "staleness_min": _staleness_min(snap),
                "current_pm2_5": cur.get("pm2_5"),
                "current_boundary_layer_height": cur.get("boundary_layer_height"),
                "search_stats": {
                    "landmarks": SEARCH_INDEX.landmark_count,
                    "streets": SEARCH_INDEX.street_count,
                },
                "sources": snap.get("sources", {}),
            })
            return

        if path == "/corridors":
            meta = GRAPH.metadata()
            meta.update({
                "data_source": src,
                "fetched_at": snap.get("fetched_at", ""),
                "staleness_min": _staleness_min(snap),
                "current": cur,
            })
            self._send_json(200, {"corridors": [meta]})
            return

        if path == "/search":
            q = (qs.get("q") or [""])[0]
            try:
                limit = max(1, min(15, int((qs.get("limit") or ["8"])[0])))
            except ValueError:
                limit = 8
            use_ext = (qs.get("external") or ["0"])[0] in ("1", "true", "yes")
            local_hits = SEARCH_INDEX.search_local(q, limit=limit)
            note = ""
            ext_used = False
            results = list(local_hits)
            if use_ext and len(q.strip()) >= 2:
                ext_used = True
                osm_hits, note = SEARCH_INDEX.search_osm_bounded(q, limit=5)
                seen = {r["label"].lower() for r in results}
                for h in osm_hits:
                    if h["label"].lower() not in seen:
                        results.append(h)
                        seen.add(h["label"].lower())
            self._send_json(200, {
                "query": q,
                "results": results[: limit + 4],
                "external_used": ext_used,
                "corridor_stats": {
                    "landmarks": SEARCH_INDEX.landmark_count,
                    "streets": SEARCH_INDEX.street_count,
                },
                "note": note,
            })
            return

        if path == "/watches":
            self._send_json(200, {"watches": WATCHES})
            return

        self._send_json(404, {"error": f"Not found: GET {path}"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            body = self._read_json()
            snap, src = _load_snapshot()
            stale = _staleness_min(snap)

            if path == "/route":
                hourly = snap.get("hourly") or [dict(FALLBACK_ENV)]
                offset = max(0, min(len(hourly) - 1, int(body.get("hour_offset", 0))))
                env = dict(hourly[offset])
                env["staleness_min"] = stale
                res = GRAPH.route(
                    body["origin"],
                    body["dest"],
                    env,
                    activity=str(body.get("activity", "walk")),
                    max_detour_min=float(body.get("max_detour_min", 6.0)),
                    cautious_mode=bool(body.get("cautious_mode", False)),
                )
                res.update({
                    "hour_offset": offset,
                    "data_source": src,
                    "fetched_at": snap.get("fetched_at", ""),
                    "sources": snap.get("sources", {}),
                })
                self._send_json(200, res)
                return

            if path == "/sweep":
                hourly_envs = [
                    {**h, "staleness_min": stale}
                    for h in (snap.get("hourly") or [dict(FALLBACK_ENV)])
                ]
                res = GRAPH.sweep_hours(
                    body["origin"],
                    body["dest"],
                    hourly_envs,
                    activity=str(body.get("activity", "walk")),
                    max_detour_min=float(body.get("max_detour_min", 6.0)),
                    cautious_mode=bool(body.get("cautious_mode", False)),
                )
                res.update({
                    "data_source": src,
                    "fetched_at": snap.get("fetched_at", ""),
                    "staleness_min": stale,
                })
                self._send_json(200, res)
                return

            if path == "/watches":
                orig = GRAPH.resolve_node(body["origin"])
                dest = GRAPH.resolve_node(body["dest"])
                if orig == dest:
                    raise ValueError("Origin and destination must differ.")
                threshold_ug = float(body.get("threshold_ug", 40.0))
                if threshold_ug <= 0 or threshold_ug > 1000:
                    raise ValueError("threshold_ug must be between 1 and 1000.")
                activity = str(body.get("activity", "walk"))
                if activity not in ("stroll", "walk", "jog", "cycle"):
                    raise ValueError("Invalid activity.")
                watch_id = f"WATCH#{uuid.uuid4().hex[:10]}"
                item = {
                    "PK": watch_id,
                    "corridor_id": GRAPH.corridor_id,
                    "origin_node": body["origin"],
                    "dest_node": body["dest"],
                    "activity": activity,
                    "cautious_mode": bool(body.get("cautious_mode", False)),
                    "threshold_ug": threshold_ug,
                    "email_hint": _mask_email(str(body.get("email", ""))),
                    "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "last_alert_at": 0,
                }
                WATCHES.append(item)
                self._send_json(201, {
                    "watch_id": watch_id,
                    "status": "saved_local",
                    "threshold_ug": threshold_ug,
                    "note": "Stored in local dev memory; on AWS this persists in DynamoDB and evaluates hourly via SNS.",
                })
                return

            self._send_json(404, {"error": f"Not found: POST {path}"})
        except KeyError as exc:
            self._send_json(400, {"error": f"Missing field: {exc}"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    def log_message(self, fmt: str, *args) -> None:
        print(f"[local_api] {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}")


if __name__ == "__main__":
    print(
        f"BreatheMap local API listening on http://127.0.0.1:8000  "
        f"(graph: {GRAPH.n_nodes} nodes, search: {SEARCH_INDEX.landmark_count} landmarks + {SEARCH_INDEX.street_count} streets)"
    )
    ThreadingHTTPServer(("127.0.0.1", 8000), Handler).serve_forever()