import dataclasses

import psycopg
import pytest

from db import migrate
from db.sqlfile import DEFAULT_SCHEMA_DIR


def scalar(url, query):
    with psycopg.connect(url) as c:
        return c.execute(query).fetchone()[0]


def test_discover_orders_versions():
    versions = [m.version for m in migrate.discover()]
    assert versions[:2] == ["0001", "0002"] and versions == sorted(versions)


def test_up_installs_the_full_design(empty_db_url):
    assert migrate.up(empty_db_url) == ["0001", "0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009", "0010", "0020", "0021", "0030", "0040", "0050", "0060", "0070", "0071", "0080", "0081", "0090", "0100", "0101", "0110", "0111", "0120", "0121", "0122", "0130", "0131", "0132", "0133"]
    q = lambda s: scalar(empty_db_url, s)
    assert q("select count(*) from information_schema.tables where table_schema='public' and table_type='BASE TABLE'") == 201  # 10 Find Work tables (0130) + 13 agency tables (0120 to 0122) + discover_filter_options + discover_sorts + discover_presets + job_settings + audit_log_archive + storage_delete_queue + ai_settings + 111 + schema_migrations + 6 messaging + 3 catalog + 3 creator team tables
    assert q("select count(*) from information_schema.views where table_schema='public'") == 11
    assert q("select count(*) from pg_type where typtype='e' and typnamespace='public'::regnamespace") == 87  # + org_kind, - manager_preset
    assert q("select count(*) from pg_trigger where not tgisinternal") == 88  # + review outbox and audit archive guards + staff owner and staff company guards
    assert q("select count(*) from schema_migrations") == len(migrate.discover())


def test_up_is_idempotent(db_url):
    assert migrate.up(db_url) == []
    assert [s for *_, s in migrate.status(db_url)] == ["applied"] * len(migrate.discover())


def test_status_before_anything_is_pending(empty_db_url):
    assert [s for *_, s in migrate.status(empty_db_url)] == ["pending"] * len(migrate.discover())


def test_failed_migration_rolls_everything_back(empty_db_url):
    bad = migrate.Migration("0003", "bad", (("0003_bad.sql", "CREATE TABLE half_done(id int); SELECT 1/0;"),))
    with pytest.raises(migrate.MigrationError, match="0003"):
        migrate.up(empty_db_url, [bad])
    assert scalar(empty_db_url, "select to_regclass('public.half_done') is null")
    assert scalar(empty_db_url, "select to_regclass('public.schema_migrations') is null")


def test_edited_migration_is_rejected(db_url):
    changed = migrate.discover()
    changed[1] = dataclasses.replace(changed[1], parts=((changed[1].parts[0][0], "SELECT 1;"),))
    with pytest.raises(migrate.MigrationError, match="changed after it was applied"):
        migrate.up(db_url, changed)


def test_unknown_applied_version_is_rejected(db_url):
    with pytest.raises(migrate.MigrationError, match="does not know"):
        migrate.up(db_url, migrate.discover()[:1])


def test_new_migration_applies_after_existing_ones(db_url):
    extra = migrate.Migration("9999", "extra", (("9999_extra.sql", "CREATE TABLE extra_t(id int);"),))
    assert migrate.up(db_url, migrate.discover() + [extra]) == ["9999"]
    assert scalar(db_url, "select to_regclass('public.extra_t') is not null")


def test_hand_installed_schema_needs_baseline(empty_db_url):
    with psycopg.connect(empty_db_url, autocommit=True) as c:
        from db.sqlfile import schema_files
        for _, text in schema_files(DEFAULT_SCHEMA_DIR):
            c.execute(text)
    with pytest.raises(migrate.MigrationError, match="baseline"):
        migrate.up(empty_db_url)
    migrate.baseline(empty_db_url)
    assert migrate.up(empty_db_url) == ["0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009", "0010", "0020", "0021", "0030", "0040", "0050", "0060", "0070", "0071", "0080", "0081", "0090", "0100", "0101", "0110", "0111", "0120", "0121", "0122", "0130", "0131", "0132", "0133"]
    with pytest.raises(migrate.MigrationError):
        migrate.baseline(empty_db_url)  # already has rows


def test_baseline_refuses_empty_database(empty_db_url):
    with pytest.raises(migrate.MigrationError, match="not installed"):
        migrate.baseline(empty_db_url)
