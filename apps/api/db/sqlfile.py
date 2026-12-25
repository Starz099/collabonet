"""Read the design SQL files so they can be run through psycopg instead of psql."""
import re
from pathlib import Path

from .connection import REPO_ROOT

DEFAULT_SCHEMA_DIR = REPO_ROOT / "docs" / "design" / "sql"

# psql meta-commands (\o, \set, \echo, \ir ...) start a line with a backslash. The server does not know them.
_META = re.compile(r"^\\[A-Za-z].*$", re.MULTILINE)
_INCLUDE = re.compile(r"^\\ir\s+(\S+)\s*$", re.MULTILINE)


def strip_psql_meta(sql: str) -> str:
    return _META.sub("", sql)


def schema_files(schema_dir: Path = DEFAULT_SCHEMA_DIR) -> list[tuple[str, str]]:
    """(file name, sql) in the order install.sql includes them. install.sql stays the single source of truth."""
    install = (schema_dir / "install.sql").read_text(encoding="utf-8")
    names = _INCLUDE.findall(install)
    if not names:
        raise RuntimeError(f"No \\ir lines found in {schema_dir / 'install.sql'}")
    return [(n, strip_psql_meta((schema_dir / n).read_text(encoding="utf-8"))) for n in names]
