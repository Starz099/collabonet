"""Data every environment needs, loaded by the migrations (design files 15 and 16 plus 0002)."""


def one(conn, query):
    return conn.execute(query).fetchone()[0]


def test_permission_catalog(conn):
    assert one(conn, "select count(*) from permissions where side='org' and module is null") == 33
    assert one(conn, "select count(*) from permissions where side='creator' and module is null") == 35
    assert one(conn, "select requires_step_up from permissions where key='brand.contracts.sign'") is True


def test_system_roles_are_gone(conn):
    # 0006 removes global roles and presets; a fresh database has no roles at all.
    assert one(conn, "select count(*) from org_roles") == 0
    assert one(conn, "select count(*) from creator_roles") == 0
    assert one(conn, """select count(*) from information_schema.columns
                        where table_name in ('org_roles','creator_roles')
                          and column_name in ('system_key','is_system','rank','preset')""") == 0


def test_creator_only_permissions_are_never_delegated(conn):
    n = one(conn, """select count(*) from creator_role_permissions crp
                     join permissions p on p.id = crp.permission_id where not p.is_delegable""")
    assert n == 0
    assert one(conn, "select count(*) from permissions where side='creator' and not is_delegable") > 0


def test_state_machines_are_loaded(conn):
    machines = {r[0] for r in conn.execute("select distinct machine from state_transitions")}
    assert {"brief", "event", "invitation", "application", "claim", "deal", "funding", "contract_version"} <= machines
    assert one(conn, "select count(*) from state_transitions") == 90


def test_genres(conn):
    assert one(conn, "select count(*) from genres") == 16
    assert one(conn, "select count(*) from genres where slug in ('food','travel','fitness')") == 3
