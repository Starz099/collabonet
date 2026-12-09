from db.sqlfile import DEFAULT_SCHEMA_DIR, schema_files, strip_psql_meta


def test_strip_removes_only_psql_meta_lines():
    src = "\\set ON_ERROR_STOP on\nSELECT '\\x01';\n\\o /dev/null\nSELECT 2;\n\\o\n"
    out = strip_psql_meta(src)
    assert "SELECT '\\x01';" in out and "SELECT 2;" in out
    assert "ON_ERROR_STOP" not in out and "/dev/null" not in out


def test_schema_files_follow_install_order():
    names = [n for n, _ in schema_files()]
    assert len(names) == 16
    assert names[0] == "01_extensions_types.sql" and names[-1] == "16_seed_roles_permissions.sql"
    assert names == sorted(names)


def test_no_psql_meta_left_in_schema_sql():
    for name, text in schema_files():
        assert not [l for l in text.splitlines() if l.startswith("\\")], name


def test_every_sql_file_is_included():
    on_disk = sorted(p.name for p in DEFAULT_SCHEMA_DIR.glob("[0-9][0-9]_*.sql"))
    assert on_disk == [n for n, _ in schema_files()]
