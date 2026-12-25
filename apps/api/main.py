"""CollaboNet API entry point."""
import hmac
import os
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

# Local dev reads the repo-root .env, then .env.local (gitignored) for machine-specific overrides
# such as a local Postgres container and demo sign-in. On Render the values come from real env vars.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[2] / ".env.local", override=True)

app = FastAPI(title="CollaboNet API")

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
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


def check_cron_secret(x_cron_secret: str):
    expected = os.getenv("CRON_SECRET", "")
    if not expected or not hmac.compare_digest(x_cron_secret, expected):
        raise HTTPException(401, "bad cron secret")


@app.post("/internal/jobs/ping")
def cron_ping(x_cron_secret: str = Header(default="")):
    """Target for the Cloudflare cron Worker. Proves the secret handshake works."""
    check_cron_secret(x_cron_secret)
    return {"status": "ok", "ran_at": time.time()}


@app.post("/internal/jobs/expire-access")
def cron_expire_access(x_cron_secret: str = Header(default="")):
    """Ends role assignments, overrides and manager access whose end date has passed. Safe to run repeatedly."""
    check_cron_secret(x_cron_secret)
    from modules.messaging.repository import connection
    with connection() as conn:
        rows = conn.execute("SELECT kind, ended FROM fn_end_expired_access()").fetchall()
    return {"status": "ok", "ran_at": time.time(), "ended": {row["kind"]: row["ended"] for row in rows}}


from modules.messaging.router import router as messaging_router
app.include_router(messaging_router)

from modules.accounts.router import router as account_router
app.include_router(account_router)

from modules.demo.router import router as demo_router
app.include_router(demo_router)

from modules.rbac.router import router as rbac_router
app.include_router(rbac_router)

from modules.rbac.role_router import router as role_router
app.include_router(role_router)

from modules.rbac.creator_roles_router import router as creator_roles_router
app.include_router(creator_roles_router)

from modules.workspace import (approvals, branches, campaigns, contracts, creator_admin, creators, deals, deliverables,
                               disputes, handoffs, identity, network, outreach, payments, staff, team, team_admin)

for workspace_router in (identity.router, creators.router, outreach.router, handoffs.router, deals.router,
                         contracts.router, deliverables.router, campaigns.router, approvals.router,
                         payments.router, team.router, network.router, disputes.router, team_admin.router,
                         creator_admin.router, branches.router, staff.router):
    app.include_router(workspace_router)


# Creator team (Phase 6): overrides, manager context, invites addressed to the caller, the Ask me first queue.
from modules.rbac.engine import AskMeFirst
from modules.workspace import creator_team, manager_actions

for workspace_router in (creator_team.router, creator_team.me_router, manager_actions.router):
    app.include_router(workspace_router)
app.add_exception_handler(AskMeFirst, manager_actions.queue_ask_me_first)
