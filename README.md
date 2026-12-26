# CollaboNet

Monorepo. Docs and database design are in `docs/`.

```
apps/api    FastAPI backend (Render)
apps/web    React + Vite frontend (Cloudflare Pages)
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

### Local demo with seeded personas

Demo mode signs you in as one of the personas from `python -m db.seed` (brand team members of Lumen Beverages,
creators and creator managers). Every page then loads that persona's data from Postgres through the API, with the
same permission checks as a real account. Put the local settings in `.env.local` (gitignored, read after `.env`):

```bash
DATABASE_URL=postgresql://postgres:<password>@localhost:5433/collabonet   # local Postgres container
DATABASE_URL_DIRECT=postgresql://postgres:<password>@localhost:5433/collabonet
DEMO_AUTH=true                       # API: sign tokens for seeded demo personas (ignored when APP_ENV=production)
DEMO_AUTH_SECRET=<32+ random characters>
VITE_DEMO_MODE=true                  # web: show the persona picker on /start (Vite dev server only)
```

Then `python -m db.migrate up` and `python -m db.seed` (from `apps/api`), start the API and the web app, and open
`/start`. The seed covers every company role (Olivia Owner, Bela Brandmanager, Meera Iyer as Branch Manager, Riya and
Aman in Marketing, Fiona Finance, Sana Khan as Viewer), creators with deals at every stage (Cara, Farhan, Isha, Zoya,
Tara, Rohan and others), Cara's three managers (Max, Tanvi, Pranav), a dispute waiting for evidence, completed deals
with reviews, a custom role, a pending team invite and an offboarded member's creator in the reassignment queue.
The write flows in `apps/web/tests/demo_flows_browser.py` change this data; to start again, recreate the database and
run the migrate and seed commands again.

## Local stack: MinIO and the file scanner

Uploads start as `pending` and download only once a scanner marks them `clean`. Locally, `infra/local/docker-compose.yml` runs MinIO (stands in for R2) and a scanner container (ClamAV plus the same `scan_worker` used in production) that scans every 5 seconds against the `collabonet-db` container on port 5433.

```bash
docker compose -f infra/local/docker-compose.yml up -d --build   # first start downloads signatures, allow a minute
```

Add to `.env.local` (the bucket `collabonet-local` is created automatically; console at http://localhost:9001, login `minioadmin`/`minioadmin`):

```bash
R2_ENDPOINT_URL=http://localhost:9000
R2_ACCESS_KEY_ID=minioadmin
R2_SECRET_ACCESS_KEY=minioadmin
R2_BUCKET=collabonet-local
R2_ALLOW_INSECURE_ENDPOINT=1   # lets the API use http:// for MinIO; never set in production
```

The local database must be migrated (`python -m db.migrate up`). To use another database, set `SCANNER_DATABASE_URL` (host `host.docker.internal`) before `up`. Stop with `docker compose -f infra/local/docker-compose.yml down`. The MinIO image is `bitnamilegacy/minio` because MinIO no longer publishes pullable images; it is for local use only.
## API endpoints

| Endpoint | Checks |
|---|---|
| `GET /health` | Service is awake (no database) |
| `GET /health/db` | Neon connection, Postgres version, whether the schema is installed (`public_tables`, `schema_installed`) |
| `POST /internal/jobs/ping` | Cron handshake, needs header `X-Cron-Secret` |

The authenticated workspace APIs are available under `/api/v1`. API requests and
workflow prerequisites are documented in [Workspace APIs](docs/workspace-api.md).

## Database: migrate, seed, test

Run from `apps/api`, with `DATABASE_URL_DIRECT` (Neon **direct** string) set in `.env`.

```bash
cd apps/api
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m db.migrate status     # applied / pending
.venv/bin/python -m db.migrate up         # all pending migrations in one transaction
.venv/bin/python -m db.seed               # demo data; safe to re-run, skips if already loaded
```

- Migration `0001` is the design schema (`docs/design/sql/install.sql`, files in order). `0002+` are `apps/api/db/migrations/NNNN_name.sql`. Applied migrations are checksummed; change the schema with a new file, never by editing an old one.
- **First migration (`0001`).** On an empty database `up` installs the whole design schema: 111 tables, 11 views, 87 enum types, 66 triggers, plus the permission catalog, system roles and state machines. On a database where you already ran `psql -f install.sql` (production and the test branch were set up this way), `up` stops with "Tables already exist". Run `python -m db.migrate baseline` once to record `0001` as applied without re-running it, then `up` applies the rest. `baseline` does not check the schema, so confirm the table count first. Do not seed production.
- The shell wins over `.env`: an already exported `DATABASE_URL_DIRECT` overrides the file. If the printed `database:` host is not the one you expect, run `env -u DATABASE_URL_DIRECT ...`.
- Reference data (permissions, roles, state machines, genres) comes with the migrations. `db.seed` adds demo data: Lumen Beverages (2 branches, all 6 company roles), Cara Sharma (creator, all 3 manager presets), other creators, briefs, events, accepted invitations, chat, and a signed, funded deal with an approved release. It refuses to run when `APP_ENV=production` unless given `--production-ok`. Seed identities have no password or Neon Auth login.

**Test branch.** Create a branch of your Neon project (for example `test`), copy its connection string into `.env` as `TEST_DATABASE_URL`, then:

```bash
cd apps/api
.venv/bin/python -m db.migrate --test up   # schema on the test branch
.venv/bin/python -m db.seed --test         # demo data on the test branch
.venv/bin/python -m pytest
```

The tests create and drop their own temporary databases on that branch, so the seeded data in its main database stays. Both the tests and `--test` refuse a `TEST_DATABASE_URL` on the same Neon endpoint as `DATABASE_URL`, so production is never touched. Without `TEST_DATABASE_URL` the database tests skip. A local Postgres also works: `docker run -d -e POSTGRES_PASSWORD=pw -p 55432:5432 postgres:18-alpine` and `TEST_DATABASE_URL=postgresql://postgres:pw@localhost:55432/postgres`.

The suite also runs the design's 75 rule assertions (`docs/design/tests/rules_test.sql`).

## Deploy

**Render (API).** New Blueprint from this repo (uses `render.yaml`), or a Web Service with root directory `apps/api`, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`. Set env vars `DATABASE_URL`, `CORS_ORIGINS` (your Pages URL, no trailing slash) and `CRON_SECRET`.

**Cloudflare (web).** Build with `npm install && npm run build:web` and publish `apps/web/dist`. Set `VITE_API_URL` to the Render API and `VITE_NEON_AUTH_URL` to the matching Neon Auth URL. Authentication uses Neon Managed Better Auth; `VITE_*` values are public, so never put secrets there. Email/password is available by default. Optional social providers must be enabled in Neon with your own production OAuth credentials, then listed in `VITE_AUTH_SOCIAL_PROVIDERS`.

**Then open the Pages URL.** The page runs the two checks in order. The first one can take about a minute while Render wakes, and the database check may add a few seconds while Neon wakes.

## Live workspaces

Signed-in accounts can open their inbox, search creators as a brand, or edit a
creator media kit from `/workspace`. The outreach, invitation, contract, and
deliverable workflows can also be called through the API. See [Messaging setup
and API](docs/messaging.md) for the inbox and [Workspace APIs](docs/workspace-api.md)
for the remaining endpoints.
