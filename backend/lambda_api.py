"""AWS Lambda HTTP API v2 handler for BreatheMap (RouteEngine).

Endpoints:
  GET  /health
  GET  /corridors
  GET  /search
  POST /route
  POST /sweep
  GET  /watches
  POST /watches

Loads corridor graph from S3 (cached across warm invocations) and latest hourly
weather/AQ snapshot from DynamoDB (60s warm cache, S3 fallback if needed).
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import json
import os
import time
from typing import Any
from urllib.parse import parse_qs
import uuid

from router import CorridorGraph
from search_index import CorridorSearchIndex

_GRAPH_CACHE: dict[str, CorridorGraph] = {}
_SEARCH_CACHE: dict[str, CorridorSearchIndex] = {}
_SNAPSHOT_CACHE: dict[str, tuple[float, dict[str, Any], str]] = {}
SNAPSHOT_CACHE_TTL_S = 60.0

_S3_CLIENT = None
_DDB_RESOURCE = None

FALLBACK_ENV = {
    "time_iso": "2026-12-19T01:30Z",
    "pm2_5": 42.0,
    "pm10": 78.0,
    "nitrogen_dioxide": 28.0,
    "wind_speed_10m": 6.5,
    "wind_direction_10m": 95.0,
    "boundary_layer_height": 280.0,
    "temperature_2m": 16.0,
    "relative_humidity_2m": 78.0,
}


def _from_ddb(obj: Any) -> Any:
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: _from_ddb(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_ddb(v) for v in obj]
    return obj


def _get_s3() -> Any:
    global _S3_CLIENT
    if _S3_CLIENT is None:
        import boto3
        _S3_CLIENT = boto3.client("s3")
    return _S3_CLIENT


def _get_ddb() -> Any:
    global _DDB_RESOURCE
    if _DDB_RESOURCE is None:
        import boto3
        _DDB_RESOURCE = boto3.resource("dynamodb")
    return _DDB_RESOURCE


def _cors_headers() -> dict[str, str]:
    origin = os.environ.get("ALLOWED_ORIGIN", "*")
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type",
    }


def _resp(status: int, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": _cors_headers(),
        "body": json.dumps(payload, separators=(",", ":")),
    }


def _parse_body(event: dict[str, Any]) -> dict[str, Any]:
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object.")
        return parsed
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON body: {exc}") from exc


def _get_query_params(event: dict[str, Any]) -> dict[str, str]:
    qsp = event.get("queryStringParameters")
    if isinstance(qsp, dict) and qsp:
        return {str(k): "" if v is None else str(v) for k, v in qsp.items()}
    raw_qs = str(event.get("rawQueryString") or "")
    if not raw_qs:
        return {}
    return {k: v[0] for k, v in parse_qs(raw_qs, keep_blank_values=True).items() if v}


def _list_corridor_ids() -> list[str]:
    raw = os.environ.get("CORRIDOR_IDS", "blr-central")
    return [c.strip() for c in raw.split(",") if c.strip()]


def _load_corridor_assets(corridor_id: str) -> None:
    if corridor_id not in _list_corridor_ids():
        raise ValueError(f"Unknown corridor_id '{corridor_id}'.")
    if corridor_id in _GRAPH_CACHE and corridor_id in _SEARCH_CACHE:
        return
    bucket = os.environ["S3_BUCKET"]
    obj = _get_s3().get_object(Bucket=bucket, Key=f"graphs/{corridor_id}.json.gz")
    raw_gz = obj["Body"].read()
    if corridor_id not in _GRAPH_CACHE:
        _GRAPH_CACHE[corridor_id] = CorridorGraph.from_gzip_bytes(raw_gz)
    if corridor_id not in _SEARCH_CACHE:
        graph_data = json.loads(gzip.decompress(raw_gz).decode("utf-8"))
        _SEARCH_CACHE[corridor_id] = CorridorSearchIndex(graph_data)


def _get_graph(corridor_id: str) -> CorridorGraph:
    if corridor_id not in _list_corridor_ids():
        raise ValueError(f"Unknown corridor_id '{corridor_id}'.")
    if corridor_id not in _GRAPH_CACHE:
        _load_corridor_assets(corridor_id)
    return _GRAPH_CACHE[corridor_id]


def _get_search_index(corridor_id: str) -> CorridorSearchIndex:
    if corridor_id not in _list_corridor_ids():
        raise ValueError(f"Unknown corridor_id '{corridor_id}'.")
    if corridor_id not in _SEARCH_CACHE:
        _load_corridor_assets(corridor_id)
    return _SEARCH_CACHE[corridor_id]


def _get_snapshot(corridor_id: str) -> tuple[dict[str, Any], str]:
    now = time.time()
    cached = _SNAPSHOT_CACHE.get(corridor_id)
    if cached and (now - cached[0]) < SNAPSHOT_CACHE_TTL_S:
        return cached[1], cached[2]

    risk_table = os.environ.get("RISK_TABLE", "")
    if risk_table:
        try:
            table = _get_ddb().Table(risk_table)
            item = table.get_item(Key={"PK": f"CORRIDOR#{corridor_id}", "SK": "LATEST"}).get("Item")
            if item and "hourly" in item:
                snap = _from_ddb(item)
                _SNAPSHOT_CACHE[corridor_id] = (now, snap, "dynamodb_live")
                return snap, "dynamodb_live"
        except Exception as exc:
            print(f"[Snapshot] DynamoDB read error for {corridor_id}: {exc}")

    bucket = os.environ.get("S3_BUCKET", "")
    if bucket:
        try:
            obj = _get_s3().get_object(Bucket=bucket, Key=f"snapshots/{corridor_id}/latest.json")
            snap = json.loads(obj["Body"].read().decode("utf-8"))
            _SNAPSHOT_CACHE[corridor_id] = (now, snap, "s3_snapshot")
            return snap, "s3_snapshot"
        except Exception as exc:
            print(f"[Snapshot] S3 fallback error for {corridor_id}: {exc}")

    fallback = {
        "corridor_id": corridor_id,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fetched_epoch": int(now),
        "sources": {"air_quality": "fallback", "meteorology": "fallback"},
        "hourly": [dict(FALLBACK_ENV) for _ in range(12)],
    }
    return fallback, "fallback_static"


def _staleness_min(snap: dict[str, Any]) -> float:
    epoch = snap.get("fetched_epoch")
    if isinstance(epoch, (int, float)):
        return max(0.0, round((time.time() - float(epoch)) / 60.0, 1))
    return 0.0


def _mask_email(email: str) -> str:
    if "@" not in email:
        return ""
    local, domain = email.split("@", 1)
    prefix = local[:1] if local else "*"
    return f"{prefix}***@{domain}"


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    http_ctx = (event.get("requestContext") or {}).get("http") or {}
    method = str(http_ctx.get("method") or event.get("httpMethod") or "GET").upper()
    path = str(event.get("rawPath") or event.get("path") or "/").rstrip("/") or "/"

    if method == "OPTIONS":
        return {"statusCode": 204, "headers": _cors_headers(), "body": ""}

    try:
        if method == "GET" and path == "/health":
            corridors = _list_corridor_ids()
            primary = corridors[0]
            snap, src = _get_snapshot(primary)
            cur = (snap.get("hourly") or [{}])[0]
            return _resp(
                200,
                {
                    "status": "ok",
                    "service": "BreatheMap RouteEngine",
                    "corridors": corridors,
                    "data_source": src,
                    "fetched_at": snap.get("fetched_at", ""),
                    "staleness_min": _staleness_min(snap),
                    "current_pm2_5": cur.get("pm2_5"),
                    "current_boundary_layer_height": cur.get("boundary_layer_height"),
                    "sources": snap.get("sources", {}),
                },
            )

        if method == "GET" and path == "/corridors":
            out = []
            for cid in _list_corridor_ids():
                graph = _get_graph(cid)
                snap, src = _get_snapshot(cid)
                cur = (snap.get("hourly") or [{}])[0]
                meta = graph.metadata()
                meta["data_source"] = src
                meta["fetched_at"] = snap.get("fetched_at", "")
                meta["staleness_min"] = _staleness_min(snap)
                meta["current"] = cur
                out.append(meta)
            return _resp(200, {"corridors": out})

        if method == "GET" and path == "/search":
            qs = _get_query_params(event)
            corridors = _list_corridor_ids()
            cid = str(qs.get("corridor_id") or corridors[0])
            idx = _get_search_index(cid)
            q = qs.get("q", "")
            try:
                limit = max(1, min(15, int(qs.get("limit", "8"))))
            except ValueError:
                limit = 8
            use_ext = qs.get("external", "0").lower() in ("1", "true", "yes")
            local_hits = idx.search_local(q, limit=limit)
            note = ""
            ext_used = False
            results = list(local_hits)
            if use_ext and len(q.strip()) >= 2:
                ext_used = True
                osm_hits, note = idx.search_osm_bounded(q, limit=5)
                seen = {r["label"].lower() for r in results}
                for h in osm_hits:
                    if h["label"].lower() not in seen:
                        results.append(h)
                        seen.add(h["label"].lower())
            return _resp(
                200,
                {
                    "query": q,
                    "results": results[: limit + 4],
                    "external_used": ext_used,
                    "corridor_stats": {
                        "landmarks": idx.landmark_count,
                        "streets": idx.street_count,
                    },
                    "note": note,
                },
            )

        if method == "POST" and path == "/route":
            body = _parse_body(event)
            cid = str(body.get("corridor_id", "blr-central"))
            graph = _get_graph(cid)
            snap, src = _get_snapshot(cid)
            hourly = snap.get("hourly") or [dict(FALLBACK_ENV)]
            offset = max(0, min(len(hourly) - 1, int(body.get("hour_offset", 0))))
            env = dict(hourly[offset])
            env["staleness_min"] = _staleness_min(snap)

            res = graph.route(
                body["origin"],
                body["dest"],
                env,
                activity=str(body.get("activity", "walk")),
                max_detour_min=float(body.get("max_detour_min", 6.0)),
                cautious_mode=bool(body.get("cautious_mode", False)),
            )
            res["hour_offset"] = offset
            res["data_source"] = src
            res["fetched_at"] = snap.get("fetched_at", "")
            res["sources"] = snap.get("sources", {})
            return _resp(200, res)

        if method == "POST" and path == "/sweep":
            body = _parse_body(event)
            cid = str(body.get("corridor_id", "blr-central"))
            graph = _get_graph(cid)
            snap, src = _get_snapshot(cid)
            stale = _staleness_min(snap)
            hourly_envs = [{**h, "staleness_min": stale} for h in (snap.get("hourly") or [dict(FALLBACK_ENV)])]

            res = graph.sweep_hours(
                body["origin"],
                body["dest"],
                hourly_envs,
                activity=str(body.get("activity", "walk")),
                max_detour_min=float(body.get("max_detour_min", 6.0)),
                cautious_mode=bool(body.get("cautious_mode", False)),
            )
            res["data_source"] = src
            res["fetched_at"] = snap.get("fetched_at", "")
            res["staleness_min"] = stale
            return _resp(200, res)

        if method == "POST" and path == "/watches":
            body = _parse_body(event)
            cid = str(body.get("corridor_id", "blr-central"))
            graph = _get_graph(cid)
            origin_node = graph.resolve_node(body["origin"])
            dest_node = graph.resolve_node(body["dest"])
            if origin_node == dest_node:
                raise ValueError("Origin and destination must differ.")

            threshold_ug = float(body.get("threshold_ug", 40.0))
            if threshold_ug <= 0 or threshold_ug > 1000:
                raise ValueError("threshold_ug must be between 1 and 1000.")

            activity = str(body.get("activity", "walk"))
            if activity not in ("stroll", "walk", "jog", "cycle"):
                raise ValueError("Invalid activity.")

            watches_table = os.environ.get("WATCHES_TABLE", "")
            if not watches_table:
                return _resp(503, {"error": "WATCHES_TABLE is not configured."})

            watch_id = f"WATCH#{uuid.uuid4().hex[:10]}"
            item = {
                "PK": watch_id,
                "corridor_id": cid,
                "origin_node": str(body["origin"]) if isinstance(body["origin"], str) else origin_node,
                "dest_node": str(body["dest"]) if isinstance(body["dest"], str) else dest_node,
                "activity": activity,
                "cautious_mode": bool(body.get("cautious_mode", False)),
                "threshold_ug": Decimal(str(round(threshold_ug, 1))),
                "email_hint": _mask_email(str(body.get("email", ""))),
                "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "last_alert_at": 0,
            }
            _get_ddb().Table(watches_table).put_item(Item=item)
            return _resp(
                201,
                {
                    "watch_id": watch_id,
                    "status": "saved",
                    "threshold_ug": threshold_ug,
                    "note": (
                        "Saved in DynamoDB. Evaluated hourly by IngestJob; prototype "
                        "alerts publish to the verified BreatheMap SNS alert topic "
                        "(arbitrary unverified third-party emails are intentionally blocked)."
                    ),
                },
            )

        if method == "GET" and path == "/watches":
            watches_table = os.environ.get("WATCHES_TABLE", "")
            if not watches_table:
                return _resp(200, {"watches": []})
            items = _get_ddb().Table(watches_table).scan(Limit=25).get("Items") or []
            clean = [_from_ddb(it) for it in items]
            return _resp(200, {"watches": clean})

        return _resp(404, {"error": f"Route not found: {method} {path}"})

    except KeyError as exc:
        return _resp(400, {"error": f"Missing required field: {exc}"})
    except ValueError as exc:
        return _resp(400, {"error": str(exc)})
    except Exception as exc:
        print(f"[ERROR] {method} {path}: {exc}")
        return _resp(500, {"error": "Internal routing error."})