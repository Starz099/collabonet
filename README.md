# CollaboNet

Monorepo. Docs and database design are in `docs/`.

```
apps/api    FastAPI backend (Render)         smoke-test endpoints only
apps/web    React + Vite frontend (Cloudflare Pages)   one page that calls the API checks
docs/       source Notion doc, Postgres schema (docs/design/sql), hosting context
render.yaml Render blueprint for the API
.env        local secrets (gitignored). .env.example is the template
```

## Run locally

```bash
# 1. API
python3 -m venv apps/api/.venv
apps/api/.venv/bin/pip install -r apps/api/requirements.txt
cd apps/api && .venv/bin/python -m uvicorn main:app --reload --port 8000

# 2. Web (another terminal, from repo root)
npm install
npm run dev:web        # http://localhost:5173
```

Fill `DATABASE_URL` in `.env` with your Neon **pooled** connection string first.

## API endpoints

| Endpoint | Checks |
|---|---|
| `GET /health` | Service is awake (no database) |
| `GET /health/db` | Neon connection, Postgres version, whether the schema is installed (`public_tables`, `schema_installed`) |
| `GET /health/storage` | R2 bucket reachable (skipped when R2 vars are empty) |
| `POST /internal/jobs/ping` | Cron handshake, needs header `X-Cron-Secret` |

## Install the database schema on Neon

Use the **direct** (non-pooler) connection string:

```bash
cd docs/design/sql
psql "$DATABASE_URL_DIRECT" -v ON_ERROR_STOP=1 -f install.sql
psql "$DATABASE_URL_DIRECT" -v ON_ERROR_STOP=1 -f ../tests/rules_test.sql   # ends with ALL RULE TESTS PASSED
```

## Deploy

**Render (API).** New Blueprint from this repo (uses `render.yaml`), or a Web Service with root directory `apps/api`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Set env vars `DATABASE_URL`, `CORS_ORIGINS` (your Pages URL, no trailing slash), `CRON_SECRET`, and the R2 values.

**Cloudflare Pages (web).** Connect the repo. Root directory `/`, build command `npm install && npm run build:web`, output directory `apps/web/dist`. Add variable `VITE_API_URL` = your Render URL. `VITE_*` values are public, so never put secrets there.

**Then open the Pages URL.** The page runs the three checks in order. The first one can take about a minute while Render wakes, and the database check may add a few seconds while Neon wakes.

## Not included yet

Auth, migrations tooling, the cron Worker, and any business logic. The cron endpoint `/internal/jobs/ping` is there so the Worker can be tested later.
