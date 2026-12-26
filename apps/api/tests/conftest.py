"""Test database setup.

DB tests need a Postgres server they may create databases on. Preferred: a Neon test branch.
Put its connection string in .env as TEST_DATABASE_URL (never the production branch's string).
Local alternative:

    docker run -d --name cn-test-pg -e POSTGRES_PASSWORD=pw -p 55432:5432 postgres:18-alpine
    export TEST_DATABASE_URL=postgresql://postgres:pw@localhost:55432/postgres

Read-only tests share one migrated and one seeded throwaway database; tests that change data get their own. Nothing touches the
branch's own data, and nothing touches DATABASE_URL (production). Without TEST_DATABASE_URL the DB tests skip.
"""
import contextlib
import uuid

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from db import migrate
from db.connection import test_database_url

ADMIN_URL = test_database_url()  # also exits if it points at the production Neon endpoint


@pytest.fixture(autouse=True)
def _no_local_services(monkeypatch):
    """main.py loads .env.local, which may point at local MinIO or an AI service. Tests set these themselves."""
    for name in ("R2_ENDPOINT_URL", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET",
                 "R2_ALLOW_INSECURE_ENDPOINT", "AI_API_BASE_URL", "AI_API_KEY", "AI_MODEL"):
        monkeypatch.delenv(name, raising=False)


def _url(dbname: str) -> str:
    return make_conninfo(ADMIN_URL, dbname=dbname)


def _admin(*statements: sql.Composable) -> None:
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        for s in statements:
            conn.execute(s)


def _create(name: str) -> None:
    _admin(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def _drop(name: str) -> None:
    _admin(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def _unique(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


@contextlib.contextmanager
def _temp_db(prefix: str, *, migrated: bool):
    """Create a database, optionally run all migrations in it, drop it afterwards.

    Migrating directly (about 4 s) instead of cloning a template: Neon keeps hidden sessions on every
    database, and Postgres refuses to clone a database with any session.
    """
    if not ADMIN_URL:
        pytest.skip("TEST_DATABASE_URL is not set")
    name = _unique(prefix)
    _create(name)
    try:
        if migrated:
            migrate.up(_url(name))
        yield _url(name)
    finally:
        _drop(name)


@pytest.fixture(scope="session")
def migrated_url():
    """Shared migrated database, no demo data. For read-only tests (the rules script rolls back)."""
    with _temp_db("cn_mig", migrated=True) as url:
        yield url


@pytest.fixture(scope="session")
def seeded_url():
    """Shared migrated database with the demo data loaded once. For read-only tests."""
    from db import seed

    with _temp_db("cn_seed", migrated=True) as url:
        assert seed.run(url) == "seeded"
        yield url


@pytest.fixture
def db_url():
    """Private migrated database (no demo data) for tests that change data."""
    with _temp_db("cn_t", migrated=True) as url:
        yield url


@pytest.fixture
def empty_db_url():
    """A database with nothing installed."""
    with _temp_db("cn_e", migrated=False) as url:
        yield url


@pytest.fixture
def conn(migrated_url):
    with psycopg.connect(migrated_url, autocommit=True) as c:
        yield c
