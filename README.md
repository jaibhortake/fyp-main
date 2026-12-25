# DroneVault Analytics

> Full-stack drone flight log analytics platform — FastAPI backend · Vue 3 frontend · Docker deployment.

A privacy-first, self-hosted dashboard for organizing and analysing DJI, Litchi and Parrot flight logs. Upload `.txt` (DJI decoded CSV) or `.csv` (Litchi/Parrot export, auto-detected from the header) files and instantly get telemetry charts, flight maps, battery health tracking, and anomaly detection.

---


[📹 Watch the demo](docs/media/demo.mp4) — the previous embedded player link above had gone
dead (a GitHub user-attachments asset link, not a committed file, so it breaks if re-uploaded
or removed). This one is a real file in the repo, so the link itself won't rot; GitHub renders
it as a clickable download rather than an inline player. To restore the nicer auto-playing
embed, open this file in the GitHub web editor, delete this line, and drag-and-drop
`docs/media/demo.mp4` into the editor at this spot — GitHub will generate a fresh
`user-attachments` link and embed it inline automatically.



## Features

| Feature | Details |
|---|---|
| **Multi-format import** | DJI decoded CSV `.txt`, Litchi `.csv` and Parrot (Anafi/Bebop FreeFlight) `.csv`, with auto unit detection and Litchi/Parrot auto-sniffing |
| **Interactive flight map** | SVG-projected GPS path with HUD overlay and replay |
| **Telemetry charts** | Altitude, speed, battery %, RC signal |
| **Battery health** | Per-serial cycle tracking with degradation model |
| **Anomaly detection** | Rule-based alerts for high altitude, low battery, weak signal, plus an opt-in (`?statistical=true`) hybrid layer: abrupt altitude-drop-rate detection and robust (median/MAD) statistical-outlier detection |
| **Export** | CSV and GPX download per flight |
| **JWT auth** | Per-user data isolation, register + login, with brute-force lockout (5 failed attempts / 5 min) on login |
| **Docker ready** | Single `docker compose up` for dev or prod |

## Tech Stack

**Backend** — Python 3.11 · FastAPI · SQLAlchemy · SQLite/PostgreSQL · JWT (python-jose)

**Frontend** — Vue 3 (Composition API) · Vuex 4 · Vue Router 4 · Canvas charts · SVG maps

**DevOps** — Docker · GitHub Actions CI/CD · GHCR image publishing

## Quick Start

### Option A — Docker (recommended)

```bash
git clone [https://github.com/jaibhortake/fyp-main.git]
cd fyp-main
cp .env.example .env          # edit SECRET_KEY at minimum
docker compose up -d
```

Open [http://localhost:5173](http://localhost:5173), register an account, and import a flight log.

### Option B — Local development

**Backend**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# API at http://localhost:8000 · Docs at http://localhost:8000/api/docs
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
# UI at http://localhost:5173
```

## Importing Flight Logs

| Log type | How to export |
|---|---|
| **DJI** | Use [AirData](https://airdata.com) or [CsvView](https://www.phantompilots.com/attachments/csvview-zip.99589/) to decode the binary `.txt` to CSV first |
| **Litchi** | Export from the Litchi app → `Flights` → `Export CSV` |
| **Parrot** | Export from the FreeFlight 6 app's flight log CSV export; the format is auto-detected from the header row, so it's uploaded the same way as a Litchi `.csv` |

Want to try it without your own logs? Upload any file from [`samples/`](samples/). You can select several files at once; re-uploading a log you already imported is kept but flagged as a likely duplicate.

## Project Structure

```
fyp-main/
├── backend/
│   └── app/
│       ├── main.py          # FastAPI app, CORS, router registration
│       ├── database.py      # SQLAlchemy engine + session + settings
│       ├── models.py        # ORM: User, Flight, Battery
│       ├── schemas.py       # Pydantic request/response models
│       ├── auth.py          # JWT creation + current_user dependency
│       ├── parsers/         # DJI + Litchi CSV parsers
│       ├── analytics/       # Stats, anomaly detection, battery health
│       └── routers/         # flights, auth, analytics, export
│   └── tests/               # pytest suite (parsers, analytics, API)
├── frontend/
│   └── src/
│       ├── views/           # Dashboard, FlightDetail, Analytics, BatteryHealth, Login
│       ├── components/      # dashboard/, maps/, charts/, common/
│       ├── store/           # Vuex modules: auth, flights, analytics
│       └── utils/           # api.js, helpers.js, constants.js
├── samples/                 # Demo flight logs for testing uploads
├── docker-compose.yml       # Dev stack
├── docker-compose.prod.yml  # Production stack
└── docs/                    # API, deployment, user guide, dev guide
```

## Running Tests

```bash
cd backend
pytest -q            # backend tests (uses a temporary SQLite DB)
ruff check app/ tests/

cd ../frontend
npm run lint         # lint:fix to auto-fix
npm run build
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
