"""Migration 0005: the module -> feature -> action catalog, its dependencies, conflicts and conditions."""
import psycopg
import pytest
from fastapi.testclient import TestClient

from main import app

SECRET = "test-demo-secret-0123456789abcdef-0123456789"


def rows(conn, query, *params):
    return conn.execute(query, params or None).fetchall()


def one(conn, query, *params):
    return conn.execute(query, params or None).fetchone()[0]


def test_counts(conn):
    assert one(conn, "SELECT count(*) FROM permissions WHERE side='org' AND module IS NOT NULL") == 242
    assert one(conn, "SELECT count(*) FROM permissions WHERE side='creator' AND module IS NOT NULL") == 99
    assert one(conn, "SELECT count(*) FROM permission_dependencies") == 275
    # The old keys stay next to the new ones.
    assert one(conn, "SELECT count(*) FROM permissions WHERE side='org' AND module IS NULL") == 33
    assert one(conn, "SELECT count(*) FROM permissions WHERE side='creator' AND module IS NULL") == 35


def test_keys_are_unique(conn):
    keys = [r[0] for r in rows(conn, "SELECT key FROM permissions")]
    assert len(keys) == len(set(keys))
    parts = rows(conn, """SELECT side, module, feature, action, count(*) FROM permissions WHERE module IS NOT NULL
                          GROUP BY 1, 2, 3, 4 HAVING count(*) > 1""")
    assert parts == []


def test_dependencies_have_no_loops(conn):
    edges: dict[str, list[str]] = {}
    for key, requires in rows(conn, """SELECT p.key, r.key FROM permission_dependencies d
                                       JOIN permissions p ON p.id = d.permission_id
                                       JOIN permissions r ON r.id = d.requires_id"""):
        edges.setdefault(key, []).append(requires)
    state: dict[str, str] = {}  # visiting | done

    def visit(key, path):
        if state.get(key) == "done":
            return
        assert state.get(key) != "visiting", "dependency loop: " + " -> ".join(path + [key])
        state[key] = "visiting"
        for nxt in edges.get(key, ()):
            visit(nxt, path + [key])
        state[key] = "done"

    for key in edges:
        visit(key, [])


def test_dependency_rules(conn):
    deps = """FROM permission_dependencies d JOIN permissions p ON p.id = d.permission_id
              JOIN permissions r ON r.id = d.requires_id"""
    # Same side, valid for every company kind of the dependant, never on an owner-only key.
    assert rows(conn, f"SELECT p.key, r.key {deps} WHERE p.side <> r.side") == []
    assert rows(conn, f"SELECT p.key, r.key {deps} WHERE NOT p.org_kinds <@ r.org_kinds") == []
    assert rows(conn, f"SELECT p.key, r.key {deps} WHERE r.owner_only AND NOT p.owner_only") == []
    assert rows(conn, f"SELECT p.key, r.key {deps} WHERE p.module IS NULL OR r.module IS NULL") == []


def test_self_and_cross_side_dependencies_are_refused(conn):
    with pytest.raises(psycopg.errors.CheckViolation), conn.transaction():
        conn.execute("""INSERT INTO permission_dependencies(permission_id, requires_id, side)
                        SELECT id, id, side FROM permissions WHERE key = 'org.briefs.list.view'""")
    with pytest.raises(psycopg.errors.ForeignKeyViolation), conn.transaction():
        conn.execute("""INSERT INTO permission_dependencies(permission_id, requires_id, side)
                        SELECT o.id, c.id, 'org' FROM permissions o, permissions c
                        WHERE o.key = 'org.inbox.threads.view' AND c.key = 'creator.inbox.threads.view'""")


def test_passwords_are_skipped(conn):
    assert one(conn, "SELECT count(*) FROM permissions WHERE key LIKE 'org.passwords.%'") == 0
    needs = [r[0] for r in rows(conn, """SELECT r.key FROM permission_dependencies d
        JOIN permissions p ON p.id = d.permission_id JOIN permissions r ON r.id = d.requires_id
        WHERE p.key = 'org.team.staff.create'""")]
    assert needs == ["org.team.members.view"]


def test_columns_follow_the_spec(conn):
    row = conn.execute("""SELECT module, feature, action, risk, allowed_scopes::text[], org_kinds, owner_only,
                                 requires_step_up, is_delegable
                          FROM permissions WHERE key = 'org.inbox.messages.send_document'""").fetchone()
    assert row == ("inbox", "messages", "send_document", 2, ["own", "branch", "organization"], ["brand", "agency"],
                   False, False, True)
    assert conn.execute("""SELECT risk, owner_only, allowed_scopes::text[], requires_step_up FROM permissions
                           WHERE key = 'org.owner.ownership.transfer'""").fetchone() == (4, True, [], True)
    assert conn.execute("""SELECT org_kinds, allowed_scopes::text[] FROM permissions
                           WHERE key = 'org.talent.roster.view'""").fetchone() == (["agency"], ["branch", "organization"])
    # Creator-only keys are owner-only and never delegable; every R3 key needs step-up.
    assert conn.execute("""SELECT risk, owner_only, is_delegable, requires_step_up FROM permissions
                           WHERE key = 'creator.money.payout.change'""").fetchone() == (4, True, False, True)
    assert one(conn, "SELECT count(*) FROM permissions WHERE risk = 3 AND NOT requires_step_up") == 0
    assert one(conn, "SELECT count(*) FROM permissions WHERE side = 'creator' AND owner_only = is_delegable") == 0


def test_side_is_renamed(conn):
    assert [r[0] for r in rows(conn, "SELECT unnest(enum_range(NULL::perm_side))::text")] == ["org", "creator"]
    assert one(conn, "SELECT side::text FROM permissions WHERE key = 'brand.contracts.sign'") == "org"
    # party_side (chat, outreach) still says brand.
    assert "brand" in [r[0] for r in rows(conn, "SELECT unnest(enum_range(NULL::party_side))::text")]


def test_conflicts_and_conditions(seeded_url):
    with psycopg.connect(seeded_url) as conn:
        pairs = rows(conn, """SELECT c.rule, a.key, b.key, c.level FROM permission_conflicts c
                              JOIN permissions a ON a.id = c.permission_a JOIN permissions b ON b.id = c.permission_b
                              ORDER BY c.rule, a.key""")
        assert ("SD1", "org.contracts.version.send", "org.contracts.signature.sign", "warn") in pairs
        assert {r[0] for r in pairs} == {"SD1", "SD2", "SD6", "SD8"}
        # Every condition on an existing grant is in the table, and a misspelled one is refused.
        assert one(conn, """SELECT count(*) FROM org_role_permissions rp
                            WHERE rp.condition_key IS NOT NULL
                            AND NOT EXISTS (SELECT 1 FROM permission_conditions c WHERE c.key = rp.condition_key)""") == 0
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute("""UPDATE org_role_permissions SET condition_key = 'own_deal'
                            WHERE role_id = (SELECT role_id FROM org_role_permissions LIMIT 1)""")


@pytest.fixture
def api(seeded_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", seeded_url)
    monkeypatch.setenv("DEMO_AUTH", "true")
    monkeypatch.setenv("DEMO_AUTH_SECRET", SECRET)
    monkeypatch.delenv("APP_ENV", raising=False)
    for name in ("NEON_AUTH_BASE_URL", "NEON_AUTH_ISSUER", "NEON_AUTH_AUDIENCE", "NEON_AUTH_JWKS_URL"):
        monkeypatch.delenv(name, raising=False)
    http = TestClient(app)
    response = http.post("/api/v1/demo/session", json={"key": "viewer"})  # read-only role: signed in is enough
    assert response.status_code == 200, response.text
    headers = {"Authorization": "Bearer " + response.json()["token"]}
    return lambda query, expected=200: _get(http, headers, query, expected)


def _get(http, headers, query, expected):
    response = http.get("/api/v1/permissions" + query, headers=headers)
    assert response.status_code == expected, response.text
    return response.json()


def flat(tree):
    return [a for m in tree["modules"] for f in m["features"] for a in f["actions"]]


def test_api_returns_the_module_tree(api):
    tree = api("?side=org&kind=brand")
    assert [m["key"] for m in tree["modules"]][:3] == ["dashboard", "discover", "outreach"]
    inbox = next(m for m in tree["modules"] if m["key"] == "inbox")
    messages = next(f for f in inbox["features"] if f["key"] == "messages")
    send_link = next(a for a in messages["actions"] if a["action"] == "send_link")
    assert send_link == {"key": "org.inbox.messages.send_link", "action": "send_link", "description": "Send links",
                         "risk": 2, "owner_only": False, "requires_step_up": False,
                         "scopes": ["own", "branch", "organization"], "kinds": ["brand", "agency"],
                         "requires": ["org.inbox.messages.send_text"], "conflicts": []}
    keys = [a["key"] for a in flat(tree)]
    assert all(k.startswith("org.") for k in keys) and len(keys) == len(set(keys))
    assert "brand.contracts.sign" not in keys and "org.talent.roster.view" not in keys


def test_api_filters_by_kind_and_side(api):
    brand, agency, everything = (flat(api(q)) for q in ("?side=org&kind=brand", "?side=org&kind=agency", "?side=org"))
    assert all("agency" in a["kinds"] for a in agency) and all("brand" in a["kinds"] for a in brand)
    assert len(everything) == 242 and len(brand) < 242 and len(agency) < 242
    creator = flat(api("?side=creator"))
    assert len(creator) == 99 and all(a["key"].startswith("creator.") for a in creator)
    assert next(a for a in creator if a["key"] == "creator.money.payout.change")["owner_only"] is True


def test_api_validates_input(api):
    api("?side=creator&kind=brand", 422)
    api("?side=brand", 422)
    api("", 422)
    assert TestClient(app).get("/api/v1/permissions?side=org").status_code == 401
