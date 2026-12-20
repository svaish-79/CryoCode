# LungLedger (CryoCode)

*(formerly "BreatheMap" in my pre-submission organizer inquiry)*

Inhaled air-exposure routing engine for central Bengaluru (Cubbon Park, Brigade Road, MG Road, and Indiranagar). Instead of optimizing solely for distance or travel time, LungLedger compares **Cleanest**, **Balanced**, and **Fastest** routes using modeled PM2.5 inhalation dose driven by live air quality, wind, planetary boundary layer (PBL) height, traffic-signal waits, road grade, and breathing rate.

## Features

* **Three-route comparison:** Cleanest, Balanced, and Fastest paths with detour budget slider (`+0` to `+15 min`) and dose savings readout.
* **Activity-aware dose proxy:** Stroll, Walk, Jog, and Cycle ventilation scaling with side-by-side anatomical lung deposition breakdown (Upper, Bronchial, Alveolar).
* **12-hour departure sweep:** Shows how evening/morning inversion (falling PBL height) shifts trip exposure across the next 12 hours.
* **Cautious P90 mode:** Adds an uncertainty buffer for sensitive lungs/asthma.
* **Corridor place search & map picking:** Instant search over 6 landmarks and 379 named streets inside `blr-central.json.gz`, optional on-demand OpenStreetMap lookup bounded to the corridor, Origin/Destination swap, and direct map pin selection.
* **Route replay & elevation profile:** Step-by-step segment cues and cumulative elevation/grade visualization.
* **Commute Watch alerts:** Local dev stores alert thresholds in memory; cloud deployment persists watches in DynamoDB and dispatches email alerts via SNS.

## Stack

* **Backend:** 100% Python standard library (`backend/dose_model.py`, `router.py`, `ingest_job.py`, `lambda_api.py`, `search_index.py`, `local_server.py`) for zero-dependency portability to AWS Lambda.
* **Frontend:** React, TypeScript, Leaflet, and Vite 6 (`frontend/`), using keyless OpenStreetMap tiles with a dark CSS filter.
* **Corridor Data:** `blr-central.json.gz` (7,710 nodes, 204 signals, 10,440 edges, 6 landmarks, 379 unique named streets; kept out of Git alongside live snapshots).

## Local Development

### 1. Start the local API mirror
```powershell
python backend\local_server.py
```
Listens on `http://127.0.0.1:8000` with `/health`, `/corridors`, `/search`, `/route`, `/sweep`, and `/watches`.

### 2. Start the frontend
```powershell
cd frontend
npm.cmd run dev
```
Opens on `http://localhost:5173/`.

### 3. Build frontend & run tests
```powershell
python -m unittest discover -s tests -v
cd frontend
npm.cmd run build
```

## AWS Cutover Checklist

Cloud deployment targets AWS Lambda + HTTP API v2 (API Gateway), private S3 (`graphs/blr-central.json.gz` and fallback `snapshots/blr-central/latest.json`), EventBridge scheduled `ingest_job.py`, DynamoDB (`RISK_TABLE`, `WATCHES_TABLE`), SNS alert topic, and static hosting for `frontend/dist/`.

1. Package already built at `backend.zip` (`dose_model.py`, `router.py`, `ingest_job.py`, `lambda_api.py`, `search_index.py`).
2. Add API Gateway routes: `GET /health`, `GET /corridors`, `GET /search`, `POST /route`, `POST /sweep`, `GET /watches`, `POST /watches`, plus `OPTIONS` CORS.
3. Copy `frontend/.env.example` to `frontend/.env.local`, set `VITE_API_BASE_URL` to your API Gateway URL, and run `npm.cmd run build`.

## Disclaimer

Modeled PM2.5/PM10 exposure and lung deposition figures are illustrative routing proxies built from public atmospheric and OpenStreetMap data, not clinical or medical measurements.