"""Runs the design's own scenario script (docs/design/tests/rules_test.sql) through psycopg.

The script rolls back, so it needs a migrated database with no demo data, which is what migrated_url is.
"""
import psycopg

from db.connection import REPO_ROOT
from db.sqlfile import strip_psql_meta

SCRIPT = REPO_ROOT / "docs" / "design" / "tests" / "rules_test.sql"


def test_all_business_rules_hold(migrated_url):
    notices: list[str] = []
    with psycopg.connect(migrated_url, autocommit=True) as c:
        c.add_notice_handler(lambda d: notices.append(d.message_primary))
        c.execute(strip_psql_meta(SCRIPT.read_text()))  # raises on the first failed assertion
    passed = [n for n in notices if n.startswith("PASS")]
    assert len(passed) >= 75, f"only {len(passed)} assertions reported"
    assert not [n for n in notices if "FAILED" in n]


def test_rules_script_leaves_no_data(migrated_url):
    with psycopg.connect(migrated_url, autocommit=True) as c:
        c.execute(strip_psql_meta(SCRIPT.read_text()))
        assert c.execute("select count(*) from users").fetchone()[0] == 0
