# Development Guide

## Prerequisites

- Python 3.11+
- Node.js 20+
- Docker (optional, for full-stack dev)

## Local Setup

### Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Swagger UI: http://localhost:8000/api/docs

### Frontend

```bash
cd frontend
npm install
npm run dev
```

UI: http://localhost:5173

The Vite dev proxy forwards `/api` requests to `http://localhost:8000`.

---

## Architecture

```
HTTP Request
    │
    ▼
Vue Router        ← frontend/src/router.js
    │
    ▼
View component    ← frontend/src/views/*.vue
    │ dispatch
    ▼
Vuex store        ← frontend/src/store/modules/
    │ axios
    ▼
FastAPI router    ← backend/app/routers/
    │
    ▼
SQLAlchemy ORM    ← backend/app/models.py
    │
    ▼
SQLite / PostgreSQL
```

---

## Adding a New API Endpoint

1. Add the route in the appropriate `backend/app/routers/*.py` file.
2. Add/update Pydantic schemas in `backend/app/schemas.py`.
3. Write a pytest test in `backend/tests/`.
4. Call the endpoint from `frontend/src/utils/api.js`.
5. Update `docs/API.md`.

---

## Adding a New Vue View

1. Create `frontend/src/views/MyView.vue`.
2. Register the route in `frontend/src/router.js`.
3. Add a `NavBar` link if needed.

---

## Testing

### Backend

```bash
cd backend
pytest -v
```

Tests live in `backend/tests/` (not scaffolded in this repo yet — contributions welcome).

### Frontend

```bash
cd frontend
npm run lint        # ESLint
```

---

## Database Migrations

Schema changes are managed with Alembic (`backend/app/migrations`). The API runs
`app/migrate.py` on startup, which:

- creates every table on a fresh database,
- stamps a database created by older versions (via `create_all`, no `alembic_version`
  table) at the `0001_baseline` revision, then applies newer migrations — existing
  data is kept,
- applies any pending migrations on an already-migrated database.

To change the schema, edit `app/models.py`, then:

```bash
cd backend
alembic revision --autogenerate -m "describe the change"   # review the generated file!
alembic upgrade head      # or just restart the API
alembic check             # confirms models and migrations match
```

`tests/test_migrations.py` covers the fresh and legacy-database paths.

---

## Environment Variables

See `.env.example` for the full list. All backend settings are loaded via
`pydantic-settings` in `backend/app/database.py`.
