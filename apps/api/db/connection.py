"""Connection settings shared by the migration and seed commands."""
import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(REPO_ROOT / ".env")
load_dotenv(REPO_ROOT / ".env.local", override=True)  # machine-specific overrides, gitignored


def database_url() -> str:
    """Migrations and seeding want Neon's DIRECT url. Falls back to DATABASE_URL for local Postgres."""
    url = os.getenv("DATABASE_URL_DIRECT") or os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL_DIRECT (or DATABASE_URL) in .env or the environment.")
    return url


def endpoint(url: str) -> str:
    """Database server of a url. Pooled and direct urls of one Neon branch share it.

    Local servers are identified by host and port, so a local dev database container and the
    throwaway test server can run side by side.
    """
    from urllib.parse import urlparse

    parsed = urlparse(url)
    host = parsed.hostname or "localhost"
    if not host.endswith(".neon.tech"):
        return f"{host}:{parsed.port or 5432}"
    first, _, rest = host.partition(".")
    return first.removesuffix("-pooler") + ("." + rest if rest else "")


def direct(url: str) -> str:
    """Neon pooled url -> direct url (needed for CREATE DATABASE and DDL)."""
    from urllib.parse import urlparse

    host = urlparse(url).hostname or ""
    first, dot, rest = host.partition(".")
    return url.replace(host, first.removesuffix("-pooler") + dot + rest, 1) if "-pooler" in first else url


def test_database_url() -> str | None:
    """TEST_DATABASE_URL (a Neon test branch or a local server), or None when unset.

    Refuses any url on the same compute endpoint as DATABASE_URL / DATABASE_URL_DIRECT, so tests and
    demo data can never land on the production branch.
    """
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        return None
    prod = {endpoint(u) for u in (os.getenv("DATABASE_URL"), os.getenv("DATABASE_URL_DIRECT")) if u}
    if endpoint(url) in prod:
        raise SystemExit(
            "TEST_DATABASE_URL points at the same Neon endpoint as DATABASE_URL (production). "
            "Create a Neon branch and use that branch's connection string."
        )
    return direct(url)


def describe(url: str) -> str:
    """host/dbname only, so logs never contain credentials."""
    from psycopg.conninfo import conninfo_to_dict

    info = conninfo_to_dict(url)
    return f"{info.get('host', 'localhost')}/{info.get('dbname', '')}"
