"""CollaboNet API entry point."""
import hmac
import os
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Local dev reads the repo-root .env. On Render the values come from real env vars.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

app = FastAPI(title="CollaboNet API")

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    """No database access: confirms the Render service is awake."""
    return {"status": "ok", "time": time.time()}


@app.get("/health/db")
def health_db():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise HTTPException(503, "DATABASE_URL is not set")
    started = time.perf_counter()
    try:
        with psycopg.connect(url, connect_timeout=15) as conn:
            version = conn.execute("select version()").fetchone()[0]
            # Present only after docs/design/sql/install.sql has been run
            tables = conn.execute(
                "select count(*) from information_schema.tables "
                "where table_schema = 'public' and table_type = 'BASE TABLE'"
            ).fetchone()[0]
    except Exception as exc:  # report the class only, never the connection string
        raise HTTPException(503, f"database unreachable: {type(exc).__name__}")
    return {
        "status": "ok",
        "postgres": version.split(",")[0],
        "public_tables": tables,
        "schema_installed": tables > 100,
        "ms": round((time.perf_counter() - started) * 1000),
    }


@app.post("/internal/jobs/ping")
def cron_ping(x_cron_secret: str = Header(default="")):
    """Target for the Cloudflare cron Worker. Proves the secret handshake works."""
    expected = os.getenv("CRON_SECRET", "")
    if not expected or not hmac.compare_digest(x_cron_secret, expected):
        raise HTTPException(401, "bad cron secret")
    return {"status": "ok", "ran_at": time.time()}


from modules.messaging.router import router as messaging_router
app.include_router(messaging_router)

from modules.accounts.router import router as account_router
app.include_router(account_router)

from modules.workspace import contracts, creators, deals, deliverables, handoffs, identity, outreach

for workspace_router in (identity.router, creators.router, outreach.router, handoffs.router, deals.router,
                         contracts.router, deliverables.router):
    app.include_router(workspace_router)
