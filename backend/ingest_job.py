"""Scheduled Open-Meteo ingestion Lambda (EventBridge -> Lambda -> S3/DynamoDB/SNS).

Open-Meteo endpoints (free, no API key, CC BY 4.0):
  - Air Quality (CAMS): https://air-quality-api.open-meteo.com/v1/air-quality
  - ECMWF IFS 9km (boundary_layer_height + wind): https://api.open-meteo.com/v1/ecmwf
    (falls back to /v1/forecast if ECMWF is unavailable or lacks BLH values)

Run locally with `--local` (no AWS creds or boto3 needed) to verify live API data.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from router import CorridorGraph

AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
ECMWF_URL = "https://api.open-meteo.com/v1/ecmwf"
FORECAST_FALLBACK_URL = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "BreatheMap-Ingest/1.0 (Winter Hacks 2026)"

DEFAULT_CORRIDORS: dict[str, tuple[float, float]] = {
    "blr-central": (12.9756, 77.6069),
}
CACHE_TTL_SECONDS = 48 * 3600
ALERT_COOLDOWN_SECONDS = 3 * 3600

_GRAPH_CACHE: dict[str, CorridorGraph] = {}


def _get_json(base_url: str, params: dict[str, Any], timeout_s: int = 20) -> dict[str, Any]:
    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _safe_num(arr: list[Any], idx: int, fallback: float) -> float:
    if 0 <= idx < len(arr) and isinstance(arr[idx], (int, float)):
        return float(arr[idx])
    for offset in (1, -1, 2, -2, 3, -3):
        j = idx + offset
        if 0 <= j < len(arr) and isinstance(arr[j], (int, float)):
            return float(arr[j])
    return fallback


def fetch_live_snapshot(corridor_id: str, lat: float, lon: float, hours: int = 12) -> dict[str, Any]:
    """Fetch and align the next `hours` hourly AQ + ECMWF boundary-layer records."""
    aq_params = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "hourly": "pm2_5,pm10,nitrogen_dioxide",
        "timezone": "UTC",
        "forecast_days": 2,
    }
    met_params = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,boundary_layer_height",
        "timezone": "UTC",
        "forecast_days": 2,
    }

    aq_data = _get_json(AQ_URL, aq_params)
    met_source = "open-meteo-ecmwf-ifs"
    try:
        met_data = _get_json(ECMWF_URL, met_params)
        blh_vals = (met_data.get("hourly") or {}).get("boundary_layer_height") or []
        if not any(isinstance(v, (int, float)) for v in blh_vals):
            raise RuntimeError("Missing or null boundary_layer_height in ECMWF payload")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, RuntimeError, json.JSONDecodeError):
        met_source = "open-meteo-forecast-fallback"
        met_data = _get_json(FORECAST_FALLBACK_URL, met_params)

    aq_h = aq_data.get("hourly") or {}
    met_h = met_data.get("hourly") or {}
    aq_times: list[str] = aq_h.get("time") or []
    met_times: list[str] = met_h.get("time") or []

    if not aq_times or not met_times:
        raise RuntimeError("Open-Meteo returned empty hourly arrays.")

    now_utc = datetime.now(timezone.utc)
    now_key = now_utc.strftime("%Y-%m-%dT%H:00")

    met_index = {t: i for i, t in enumerate(met_times)}
    start_idx = 0
    for i, t in enumerate(aq_times):
        if t >= now_key:
            start_idx = i
            break

    hourly_records: list[dict[str, Any]] = []
    for i in range(start_idx, min(len(aq_times), start_idx + hours)):
        t_str = aq_times[i]
        m_idx = met_index.get(t_str, min(i, len(met_times) - 1))
        pm25 = max(1.0, _safe_num(aq_h.get("pm2_5") or [], i, 30.0))
        pm10 = max(pm25, _safe_num(aq_h.get("pm10") or [], i, pm25 * 1.8))
        no2 = max(0.0, _safe_num(aq_h.get("nitrogen_dioxide") or [], i, 20.0))
        pbl = max(100.0, _safe_num(met_h.get("boundary_layer_height") or [], m_idx, 550.0))
        wspd = max(0.0, _safe_num(met_h.get("wind_speed_10m") or [], m_idx, 6.0))
        wdir = _safe_num(met_h.get("wind_direction_10m") or [], m_idx, 90.0) % 360.0
        temp = _safe_num(met_h.get("temperature_2m") or [], m_idx, 18.0)
        rh = _safe_num(met_h.get("relative_humidity_2m") or [], m_idx, 65.0)

        hourly_records.append(
            {
                "time_iso": t_str + "Z",
                "pm2_5": round(pm25, 1),
                "pm10": round(pm10, 1),
                "nitrogen_dioxide": round(no2, 1),
                "boundary_layer_height": round(pbl, 0),
                "wind_speed_10m": round(wspd, 1),
                "wind_direction_10m": round(wdir, 1),
                "temperature_2m": round(temp, 1),
                "relative_humidity_2m": round(rh, 0),
            }
        )

    if not hourly_records:
        raise RuntimeError("No aligned hourly records produced.")

    return {
        "corridor_id": corridor_id,
        "fetched_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fetched_epoch": int(now_utc.timestamp()),
        "lat": lat,
        "lon": lon,
        "sources": {
            "air_quality": "open-meteo-cams-global",
            "meteorology": met_source,
        },
        "hourly": hourly_records,
    }


def _to_ddb(obj: Any) -> Any:
    """Recursively convert Python floats to Decimal for DynamoDB put_item."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        return Decimal(str(round(obj, 4)))
    if isinstance(obj, dict):
        return {k: _to_ddb(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_ddb(v) for v in obj]
    return obj


def _load_graph_from_s3(s3_client: Any, bucket: str, corridor_id: str) -> CorridorGraph:
    if corridor_id not in _GRAPH_CACHE:
        obj = s3_client.get_object(Bucket=bucket, Key=f"graphs/{corridor_id}.json.gz")
        _GRAPH_CACHE[corridor_id] = CorridorGraph.from_gzip_bytes(obj["Body"].read())
    return _GRAPH_CACHE[corridor_id]


def _check_watches_and_alert(
    corridor_id: str,
    snapshot: dict[str, Any],
    s3_client: Any,
    ddb_resource: Any,
    sns_client: Any,
    bucket: str,
    watches_table_name: str,
    sns_topic_arn: str,
) -> int:
    if not watches_table_name or not sns_topic_arn:
        return 0

    table = ddb_resource.Table(watches_table_name)
    resp = table.scan(Limit=50)
    items = resp.get("Items") or []
    if not items:
        return 0

    graph = _load_graph_from_s3(s3_client, bucket, corridor_id)
    now_env = dict(snapshot["hourly"][0])
    now_env["staleness_min"] = 0.0
    now_epoch = int(time.time())
    alerts_sent = 0

    for item in items:
        if item.get("corridor_id") != corridor_id:
            continue
        threshold_ug = float(item.get("threshold_ug", 9999))
        last_alert_at = int(item.get("last_alert_at", 0))
        if now_epoch - last_alert_at < ALERT_COOLDOWN_SECONDS:
            continue

        try:
            route_res = graph.route(
                item["origin_node"],
                item["dest_node"],
                now_env,
                activity=str(item.get("activity", "walk")),
                cautious_mode=bool(item.get("cautious_mode", False)),
            )
            dose_ug = float(route_res["routes"]["cleanest"]["summary"]["dose_ug"])
            if dose_ug >= threshold_ug:
                msg = (
                    f"BreatheMap Winter Alert ({corridor_id})\n"
                    f"Watch: {item['PK']}\n"
                    f"Route: {item['origin_node']} -> {item['dest_node']} ({item.get('activity', 'walk')})\n"
                    f"Estimated cleanest-route PM2.5 dose: {dose_ug:.1f} ug "
                    f"(threshold: {threshold_ug:.1f} ug)\n"
                    f"Boundary layer height: {now_env['boundary_layer_height']:.0f} m | "
                    f"PM2.5: {now_env['pm2_5']:.1f} ug/m3 | "
                    f"Wind: {now_env['wind_speed_10m']:.1f} km/h\n"
                    f"Tip: Open BreatheMap to compare leaving later when the winter inversion lifts.\n"
                    f"Note: Modeled estimate, not a street-side sensor or medical advice."
                )
                sns_client.publish(
                    TopicArn=sns_topic_arn,
                    Subject=f"BreatheMap Alert: {dose_ug:.1f} ug PM2.5 estimate on {corridor_id}",
                    Message=msg,
                )
                table.update_item(
                    Key={"PK": item["PK"]},
                    UpdateExpression="SET last_alert_at = :ts, last_dose_ug = :d",
                    ExpressionAttributeValues={
                        ":ts": now_epoch,
                        ":d": Decimal(str(round(dose_ug, 2))),
                    },
                )
                alerts_sent += 1
        except Exception as exc:
            print(f"[Watch] Warning evaluating {item.get('PK')}: {exc}")

    return alerts_sent


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda entrypoint triggered hourly by EventBridge Scheduler (or manually)."""
    import boto3

    bucket = os.environ["S3_BUCKET"]
    risk_table_name = os.environ["RISK_TABLE"]
    watches_table_name = os.environ.get("WATCHES_TABLE", "")
    sns_topic_arn = os.environ.get("SNS_TOPIC_ARN", "")
    corridor_ids_raw = os.environ.get("CORRIDOR_IDS", "blr-central")
    corridor_ids = [c.strip() for c in corridor_ids_raw.split(",") if c.strip() in DEFAULT_CORRIDORS]

    s3 = boto3.client("s3")
    ddb = boto3.resource("dynamodb")
    sns = boto3.client("sns")
    risk_table = ddb.Table(risk_table_name)

    results = []
    for cid in corridor_ids:
        lat, lon = DEFAULT_CORRIDORS[cid]
        snapshot = fetch_live_snapshot(cid, lat, lon, hours=12)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
        body = json.dumps(snapshot, separators=(",", ":")).encode("utf-8")

        s3.put_object(
            Bucket=bucket,
            Key=f"snapshots/{cid}/latest.json",
            Body=body,
            ContentType="application/json",
        )
        s3.put_object(
            Bucket=bucket,
            Key=f"snapshots/{cid}/{stamp}.json",
            Body=body,
            ContentType="application/json",
        )

        expires_at = int(time.time()) + CACHE_TTL_SECONDS
        latest_item = _to_ddb(
            {
                "PK": f"CORRIDOR#{cid}",
                "SK": "LATEST",
                "expires_at": expires_at,
                **snapshot,
            }
        )
        history_item = _to_ddb(
            {
                "PK": f"CORRIDOR#{cid}",
                "SK": f"STAMP#{stamp}",
                "expires_at": expires_at,
                "s3_key": f"snapshots/{cid}/{stamp}.json",
                "fetched_at": snapshot["fetched_at"],
                "pm2_5": snapshot["hourly"][0]["pm2_5"],
                "boundary_layer_height": snapshot["hourly"][0]["boundary_layer_height"],
                "wind_speed_10m": snapshot["hourly"][0]["wind_speed_10m"],
            }
        )
        risk_table.put_item(Item=latest_item)
        risk_table.put_item(Item=history_item)

        alerts = 0
        try:
            alerts = _check_watches_and_alert(
                cid, snapshot, s3, ddb, sns, bucket, watches_table_name, sns_topic_arn
            )
        except Exception as exc:
            print(f"[Alert] Non-fatal alert error for {cid}: {exc}")

        results.append(
            {
                "corridor_id": cid,
                "fetched_at": snapshot["fetched_at"],
                "met_source": snapshot["sources"]["meteorology"],
                "current_pm2_5": snapshot["hourly"][0]["pm2_5"],
                "current_pbl_m": snapshot["hourly"][0]["boundary_layer_height"],
                "alerts_sent": alerts,
            }
        )

    return {"status": "ok", "results": results}


def main() -> int:
    parser = argparse.ArgumentParser(description="Test BreatheMap Open-Meteo ingestion locally.")
    parser.add_argument("--local", action="store_true", help="Fetch live data and save sample JSON locally.")
    parser.add_argument("--corridor", default="blr-central", choices=list(DEFAULT_CORRIDORS))
    args = parser.parse_args()

    if args.local:
        lat, lon = DEFAULT_CORRIDORS[args.corridor]
        snap = fetch_live_snapshot(args.corridor, lat, lon, hours=12)
        out_path = Path(__file__).resolve().parent.parent / "data" / f"live_{args.corridor}.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(snap, indent=2), encoding="utf-8")
        print(f"[OK] Saved live snapshot -> {out_path}")
        print(f"     Sources: {snap['sources']}")
        print(f"     Hour 0 : {snap['hourly'][0]}")
        print(f"     Hour 6 : {snap['hourly'][min(6, len(snap['hourly']) - 1)]}")
        print(f"     Hour 11: {snap['hourly'][-1]}")
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        raise SystemExit(1)