"""Migration runner.

    python -m db.migrate status     show applied and pending migrations
    python -m db.migrate up         apply pending migrations (all in one transaction)
    python -m db.migrate --test up  same, but on TEST_DATABASE_URL (the Neon test branch) instead of production
    python -m db.migrate baseline   record 0001 as applied on a database where install.sql was already run by hand

Migration 0001 is the design schema: the files listed in docs/design/sql/install.sql, run in order.
Later migrations are db/migrations/NNNN_name.sql. Applied migrations are never edited: a checksum
mismatch stops the run. Change the schema by adding a new migration file.
"""
import hashlib
import sys
from dataclasses import dataclass
from pathlib import Path

import psycopg

from .connection import database_url, describe, test_database_url
from .sqlfile import DEFAULT_SCHEMA_DIR, schema_files

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"
LOCK_KEY = 7_201_842_001  # arbitrary constant: serialises concurrent runners


class MigrationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    parts: tuple[tuple[str, str], ...]  # (label, sql); run in order

    @property
    def checksum(self) -> str:
        h = hashlib.sha256()
        for label, sql in self.parts:
            h.update(label.encode())
            h.update(sql.encode())
        return h.hexdigest()


def discover(schema_dir: Path = DEFAULT_SCHEMA_DIR, migrations_dir: Path = MIGRATIONS_DIR) -> list[Migration]:
    found = [Migration("0001", "design_schema", tuple(schema_files(schema_dir)))]
    for path in sorted(migrations_dir.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        version, _, name = path.stem.partition("_")
        found.append(Migration(version, name, ((path.name, path.read_text(encoding="utf-8")),)))
    versions = [m.version for m in found]
    if len(set(versions)) != len(versions):
        raise MigrationError(f"Duplicate migration version in {versions}")
    return found


_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migrations (
  version     text PRIMARY KEY,
  name        text NOT NULL,
  checksum    text NOT NULL,
  applied_at  timestamptz NOT NULL DEFAULT now()
)"""


def _applied(conn: psycopg.Connection) -> dict[str, str]:
    exists = conn.execute("SELECT to_regclass('public.schema_migrations') IS NOT NULL").fetchone()[0]
    if not exists:
        return {}
    return dict(conn.execute("SELECT version, checksum FROM schema_migrations").fetchall())


def _design_schema_present(conn: psycopg.Connection) -> bool:
    return conn.execute("SELECT to_regclass('public.users') IS NOT NULL").fetchone()[0]


def _check_drift(migrations: list[Migration], applied: dict[str, str]) -> None:
    known = {m.version: m for m in migrations}
    for version, checksum in applied.items():
        if version not in known:
            raise MigrationError(f"Database has migration {version} that this code does not know about.")
        if known[version].checksum != checksum:
            raise MigrationError(
                f"Migration {version} ({known[version].name}) was changed after it was applied. "
                "Revert the edit and add a new migration instead."
            )


def up(url: str, migrations: list[Migration] | None = None) -> list[str]:
    """Apply pending migrations atomically. Returns the versions applied."""
    migrations = migrations if migrations is not None else discover()
    with psycopg.connect(url, connect_timeout=15) as conn:
        # Transaction-level lock: released at commit and safe behind a pooler.
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        applied = _applied(conn)
        _check_drift(migrations, applied)
        pending = [m for m in migrations if m.version not in applied]
        if pending and not applied and _design_schema_present(conn):
            raise MigrationError(
                "Tables already exist but schema_migrations is empty (install.sql was run by hand). "
                "Run `python -m db.migrate baseline` first."
            )
        done = []
        for m in pending:
            for label, sql in m.parts:
                try:
                    conn.execute(sql)
                except psycopg.Error as exc:
                    raise MigrationError(f"Migration {m.version} failed in {label}: {exc}") from exc
            conn.execute(_CREATE_TABLE)
            conn.execute(
                "INSERT INTO schema_migrations(version, name, checksum) VALUES (%s, %s, %s)",
                (m.version, m.name, m.checksum),
            )
            done.append(m.version)
        return done


def baseline(url: str, migrations: list[Migration] | None = None) -> None:
    """Mark 0001 as applied without running it. Only for databases installed with psql before this runner existed."""
    migrations = migrations if migrations is not None else discover()
    first = migrations[0]
    with psycopg.connect(url, connect_timeout=15) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        if _applied(conn):
            raise MigrationError("schema_migrations already has rows; nothing to baseline.")
        if not _design_schema_present(conn):
            raise MigrationError("The design schema is not installed; run `up` instead.")
        conn.execute(_CREATE_TABLE)
        conn.execute(
            "INSERT INTO schema_migrations(version, name, checksum) VALUES (%s, %s, %s)",
            (first.version, first.name, first.checksum),
        )


def status(url: str, migrations: list[Migration] | None = None) -> list[tuple[str, str, str]]:
    """(version, name, 'applied' | 'pending') for every known migration."""
    migrations = migrations if migrations is not None else discover()
    with psycopg.connect(url, connect_timeout=15) as conn:
        applied = _applied(conn)
    _check_drift(migrations, applied)
    return [(m.version, m.name, "applied" if m.version in applied else "pending") for m in migrations]


def main(argv: list[str]) -> int:
    commands = {"up", "status", "baseline"}
    use_test = "--test" in argv
    argv = [a for a in argv if a != "--test"]
    if len(argv) != 1 or argv[0] not in commands:
        print(__doc__)
        return 2
    url = test_database_url() if use_test else database_url()
    if url is None:
        raise SystemExit("--test needs TEST_DATABASE_URL (your Neon test branch) in .env or the environment.")
    if "-pooler" in url:
        print("warning: this looks like a Neon pooled url. Prefer DATABASE_URL_DIRECT for migrations.", file=sys.stderr)
    print(f"database: {describe(url)}")
    try:
        if argv[0] == "up":
            done = up(url)
            print("applied: " + ", ".join(done) if done else "nothing to apply")
        elif argv[0] == "baseline":
            baseline(url)
            print("baselined 0001")
        else:
            for version, name, state in status(url):
                print(f"{version}  {name:<20} {state}")
    except MigrationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
