# Overview

CollaboNet: marketplace where brands (and agencies) work with creators: discover, outreach, invitations, chat, contracts, protected payments, deliverables, disputes, reviews. Pre-launch, no real data (D10).

## Stack and hosting (free tier plan)
| Part | Tech | Host |
|---|---|---|
| Web | React 19, Vite 8, Tailwind 4, react-router 7, JSX (no TypeScript), `@neon/auth` 0.9 | Cloudflare Pages (`wrangler.jsonc`) |
| API | FastAPI, psycopg (raw SQL, no ORM), Python 3.12 | Render free web service (`render.yaml`, sleeps when idle) |
| DB | PostgreSQL 16/17 (extensions: pgcrypto, citext, pg_trgm, btree_gist) | Neon free |
| Auth | Neon Managed Better Auth (JWT verified by API via JWKS) plus API-owned staff sign-in | Neon |
| Files | Private bucket, scan before download (ClamAV) | Cloudflare R2 (local: MinIO) |
| Cron | Worker POSTs `/internal/jobs/{frequent,hourly,daily}` with `X-Cron-Secret` at `*/5`, hourly, `0 3` | `apps/cron` (Cloudflare Worker) |

Monorepo: npm workspace `apps/web` only. `apps/api` is Python (own venv `apps/api/.venv`, ignore it and `__pycache__`, `node_modules` when searching).

## Run locally
```
cd apps/api; python -m uvicorn main:app --reload --port 8000     # or: npm run dev:api
npm install; npm run dev:web                                      # http://localhost:5173
cd apps/api; python -m db.migrate up; python -m db.seed           # schema + demo personas
docker compose -f infra/local/docker-compose.yml up -d --build    # MinIO + scanner (optional)
```
Env: `.env` then `.env.local` (override, gitignored). Do not print or commit them. Keys: `DATABASE_URL` (pooled), `DATABASE_URL_DIRECT`, `CORS_ORIGINS`, `CRON_SECRET`, `NEON_AUTH_BASE_URL` (+ `_ISSUER/_AUDIENCE/_JWKS_URL`), `DEMO_AUTH`, `DEMO_AUTH_SECRET` (32+ chars), `TEST_DATABASE_URL`, `AI_API_BASE_URL`/`AI_API_KEY`/`AI_MODEL` (OpenAI-compatible; OpenRouter works), `AI_SEARCH_ENABLED`, `AI_SEARCH_LOG_PROMPTS`; web: `VITE_API_URL`, `VITE_NEON_AUTH_URL`, `VITE_DEMO_MODE`. Local Postgres container is on port 5433.

## Demo mode
`DEMO_AUTH=true` plus `VITE_DEMO_MODE=true` shows a persona picker at `/start`. API signs a short-lived `demo:<key>` token. Same permission checks as real accounts. Disabled when `APP_ENV=production`. Step-up proofs come from `POST /api/v1/demo/step-up` (demo only).
Seeded personas: Lumen Beverages (Olivia Owner, Bela Brandmanager, Meera Iyer branch manager, Riya and Aman marketing, Fiona finance, Sana Khan viewer), creators Cara, Farhan, Isha, Zoya, Tara, Rohan, Nisha, Dev, Maya, Esha; managers Max, Tanvi, Pranav; agency Talent Desk (owner Max, verified) and Northwind Talent (pending).

## Conventions
- Users see three personas: `brand`, `agency` (both are `organizations`, `kind` brand or agency), `creator`.
- API HTTP codes: 404 no access (hides existence), 403 account/verification problem, 409 plain-sentence conflict, 422 invalid input, 202 "Ask me first" queue for manager actions.
- Rules live in the database where possible (triggers, `state_transitions`, config tables). Python does not hard-code day counts, labels, limits.
- Permission keys are constants in `apps/api/modules/rbac/keys.py`; never string literals.
- Copy and docs style in repo: plain sentences, no marketing tone.
