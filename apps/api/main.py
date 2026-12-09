"""CollaboNet API: connectivity smoke test only (no business logic yet)."""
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
    allow_methods=["GET", "POST"],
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


@app.get("/health/storage")
def health_storage():
    keys = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]
    if not all(os.getenv(k) for k in keys):
        return {"status": "skipped", "reason": "R2 variables not set"}
    import boto3

    s3 = boto3.client(
        "s3",
        endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )
    try:
        s3.head_bucket(Bucket=os.environ["R2_BUCKET"])
    except Exception as exc:
        raise HTTPException(503, f"bucket unreachable: {type(exc).__name__}")
    return {"status": "ok", "bucket": os.environ["R2_BUCKET"]}


@app.post("/internal/jobs/ping")
def cron_ping(x_cron_secret: str = Header(default="")):
    """Target for the Cloudflare cron Worker. Proves the secret handshake works."""
    expected = os.getenv("CRON_SECRET", "")
    if not expected or not hmac.compare_digest(x_cron_secret, expected):
        raise HTTPException(401, "bad cron secret")
    return {"status": "ok", "ran_at": time.time()}
