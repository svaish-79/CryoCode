# BreatheMap (CryoCode)

Physics-based winter lung-dose and 4D clean-air routing built on AWS for **Winter Hacks 2026** (Bharat Builds Tour by WeMakeDevs & AWS Builder Center).

> **Note:** Active hackathon build (Dec 18-20, 2026). All exposure figures are modeled estimates, not street-side sensor readings or medical advice.

## Why BreatheMap Is Different
- **Lung-dose physics:** Factors in elevation slope and activity effort (stroll, walk, jog, cycle) plus red-light idling penalties at traffic signals.
- **4D space x time routing:** Sweeps the next 12 hours using atmospheric boundary layer height to compare detouring now vs. leaving later when morning winter inversions lift.
- **Wind-vector street-canyon model:** Adjusts edge risk based on wind speed, direction, road bearing, and road class rather than painting parallel streets the same color.
- **Confidence-aware routing:** Tracks estimate uncertainty and offers a Cautious (P90 upper-bound) mode that flags volatile corridors as dashed lines.
- **Side-by-side animated lung view:** Visualizes breathing pace and modeled particle deposition alongside plain-English context as you scrub along Fastest vs. Cleanest routes.

## Planned Architecture (AWS, ap-south-1)
- **Amazon S3:** Pre-baked OpenStreetMap + elevation corridor graph and hourly weather snapshots
- **Amazon EventBridge:** Hourly ingestion trigger
- **AWS Lambda (Python 3.14):** `IngestJob` and `RouteEngine`
- **Amazon DynamoDB:** TTL-cached risk grids and saved commute alert watches
- **Amazon API Gateway (HTTP API):** REST endpoints for the web app
- **Amazon SNS:** Email threshold alerts for saved commutes
- **AWS Amplify Hosting:** React + TypeScript + Vite + Tailwind + Leaflet frontend

## Pilot Corridor
- **MVP:** `blr-central` (Bengaluru Central - Cubbon Park, MG Road, Indiranagar)
- **Stretch:** `del-central` (Central Delhi - only if core MVP finishes ahead of schedule)

## Data Sources & Attribution
- Roads & traffic signals: OpenStreetMap contributors (ODbL)
- Terrain elevation: Copernicus DEM GLO-90 via Open-Meteo Elevation API
- Air quality & meteorology: Open-Meteo Air Quality and ECMWF APIs (CC BY 4.0)

## AI Tool Disclosure
Developed with assistance from Google Antigravity and Gemini during Winter Hacks 2026.

## Build Status
- [x] Repo initialized
- [ ] Corridor graph baked (`blr-central`)
- [ ] Local physics, A*, and 4D sweep engine tested
- [ ] AWS serverless backend deployed (`ap-south-1`)
- [ ] React frontend + animated dual-lung card integrated
- [ ] Deployed on AWS Amplify + final demo video
