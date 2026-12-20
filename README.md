# LungLedger (CryoCode)

**Inhaled PM₂.₅ dose & winter-inversion routing for central Bengaluru**

*(formerly "BreatheMap" in my pre-submission organizer inquiry)*

Inhaled air-exposure routing engine for central Bengaluru (Cubbon Park, Brigade Road, MG Road, and Indiranagar). Instead of optimizing solely for distance or travel time, **LungLedger** compares **Cleanest**, **Balanced**, and **Fastest** routes using modeled PM₂.₅ inhalation dose driven by live air quality, wind, planetary boundary layer (PBL) height, traffic-signal waits, road grade, and breathing rate.

## Screenshots

![LungLedger Cleanest vs. Balanced vs. Fastest route comparison with side-by-side lung dose proxy](docs/route-comparison.png)
![LungLedger animated traveler replay, 12-hour departure sweep with PBL height, and DEM terrain elevation](docs/departure-sweep.png)

## Features

- **Three-route comparison:** Cleanest, Balanced, and Fastest paths with a max detour budget slider (`+0 to +15 min`), dashed high-uncertainty corridor markers, and dose savings readout.
- **Activity-aware dose proxy:** `Walk`, `Run / Jog`, and `Cycle` ventilation scaling with side-by-side anatomical lung deposition breakdown (`Upper`, `Bronchial`, `Alveolar`).
- **12-hour departure sweep:** Pairs hourly modeled dose bars with PBL height to show how evening/morning inversion (falling PBL height) shifts trip exposure across the next 12 hours.
- **Extra-safe mode (P90):** Adds an uncertainty buffer for sensitive lungs/asthma.
- **Corridor place search & map picking:** Instant search over 6 landmarks and 379 named streets inside `blr-central.json.gz`, optional on-demand OpenStreetMap lookup bounded to the corridor, Origin/Destination swap, and direct map pin selection.
- **Route replay & elevation profile:** Step-by-step segment cues with play/pause traveler replay and cumulative terrain elevation (DEM)/grade visualization.
- **Commute Watch alerts (`Alert Me If Dose Spikes`):** Local dev stores alert thresholds in memory; cloud deployment persists watches in DynamoDB and dispatches email alerts via SNS.

## Stack

- **Backend:** 100% Python standard library (`backend/dose_model.py`, `router.py`, `ingest_job.py`, `lambda_api.py`, `search_index.py`, `local_server.py`) for zero-dependency portability to AWS Lambda.
- **Frontend:** React, TypeScript, Leaflet, and Vite 6 (`frontend/`), using keyless OpenStreetMap tiles with a dark CSS filter.
- **Corridor Data:** `blr-central.json.gz` (7,710 nodes, 204 signals, 10,440 edges, 6 landmarks, 379 unique named streets; kept out of Git alongside live snapshots).

## Local Development

1. **Start the local API mirror**

   ```powershell
   python backend\local_server.py
   ```

   Listens on `http://127.0.0.1:8000` with `/health`, `/corridors`, `/search`, `/route`, `/sweep`, and `/watches`.

2. **Start the frontend**

   ```powershell
   cd frontend
   npm.cmd run dev
   ```

   Opens on `http://localhost:5173/`.

3. **Build frontend & run tests**

   ```powershell
   python -m unittest discover -s tests -v
   cd frontend
   npm.cmd run build
   ```

## Local AWS Validation & CI Status

My new AWS Free Plan account is currently pending post-verification activation (`"Complete your account setup"`, under active AWS Support review), so live cloud deployment has not been executed yet. In the meantime, the app runs locally against the exact handler logic, and `infra/template.yaml` passes both standard and linted validation using the official open-source **AWS SAM CLI (`v1.175.0`)**:

```powershell
sam validate --template-file infra/template.yaml --region ap-south-1
sam validate --template-file infra/template.yaml --region ap-south-1 --lint
# Output: infra/template.yaml is a valid SAM Template
```

Both **`backend`** and **`frontend`** GitHub Actions CI workflows pass on `https://github.com/svaish-79/CryoCode`.

## AWS Cutover Checklist

Cloud deployment targets AWS Lambda + HTTP API v2 (API Gateway), private S3 (`graphs/blr-central.json.gz` and fallback `snapshots/blr-central/latest.json`), EventBridge scheduled `ingest_job.py`, DynamoDB (`RISK_TABLE`, `WATCHES_TABLE`), SNS alert topic, and static hosting for `frontend/dist/`.

1. Package already built at `backend.zip` (`dose_model.py`, `router.py`, `ingest_job.py`, `lambda_api.py`, `search_index.py`).
2. Add API Gateway routes: `GET /health`, `GET /corridors`, `GET /search`, `POST /route`, `POST /sweep`, `GET /watches`, `POST /watches`, plus `OPTIONS` CORS.
3. Copy `frontend/.env.example` to `frontend/.env.local`, set `VITE_API_BASE_URL` to your API Gateway URL, and run `npm.cmd run build`.

## Disclaimer

Modeled PM₂.₅/PM₁₀ exposure and lung deposition figures are illustrative routing proxies built from public atmospheric and OpenStreetMap data—not clinical or medical measurements. Forecasts come from regional grid-level models rather than street-level IoT sensors, so hyper-local roadside spikes are not directly sensed.

## Data Sources, Credits & Licenses

- **Air Quality & Weather Data:** Weather and air-quality data by [Open-Meteo.com](https://open-meteo.com/), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) (Open-Meteo source code is licensed under AGPLv3).
- **Road Corridor Graph & Map Data:** © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/).

## AI Tool Disclosure

The following AI tools were used during development:
- **Gemini** — architecture review, debugging assistance, documentation drafting, and submission planning
- **Antigravity** — AI-assisted coding and repository editing workflows