"""Permission engine (collabonet-flow-v3 sections 8.2 and 8.3): key constants, the company and creator checks,
GET /me/permissions, and per module: allowed, denied, other branch and other company.

Lumen Beverages comes from the full demo seed (Mumbai: Riya, Branch Manager; Delhi: Aman). The fixture adds a
second company (Rival Foods, owned by Rhea) and Lena, a Mumbai employee whose only role holds new keys:
inbox threads view, read, send text and send link, but not documents or media.
"""
import ast
import re
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from db import seed
from db.seed import sid
from main import app
from modules.rbac import engine
from modules.rbac import keys as k
from modules.rbac.legacy import LEGACY
from tests.conftest import _temp_db

SECRET = "test-demo-secret-0123456789abcdef-0123456789"
API = Path(__file__).resolve().parents[1]
ORG = sid("org")
LENA_KEYS = (k.ORG_INBOX_THREADS_VIEW, k.ORG_INBOX_MESSAGES_READ, k.ORG_INBOX_MESSAGES_SEND_TEXT,
             k.ORG_INBOX_MESSAGES_SEND_LINK)


# ---------------------------------------------------------------- fixtures
def _one(conn, query, *params):
    return conn.execute(query, params or None).fetchone()[0]


def _add_people(url):
    with psycopg.connect(url, autocommit=True) as conn:
        rival_user, lena_user = uuid.uuid4(), uuid.uuid4()
        for user_id, name, key in ((rival_user, "Rhea Rival", "rival"), (lena_user, "Lena Lal", "lena")):
            conn.execute("INSERT INTO users(id,email,full_name,neon_auth_subject,status) VALUES (%s,%s,%s,%s,'active')",
                         (user_id, f"{key}@example.com", name, f"demo:{key}"))
        rival = _one(conn, "INSERT INTO organizations(name,slug,created_by_user_id) VALUES ('Rival Foods','rival-foods',%s) "
                           "RETURNING id", rival_user)
        member = _one(conn, "INSERT INTO org_members(org_id,user_id,status,joined_at) VALUES (%s,%s,'active',now()) "
                            "RETURNING id", rival, rival_user)
        conn.execute("""INSERT INTO org_member_roles(org_id,member_id,role_id)
                        SELECT %s,%s,id FROM org_roles WHERE system_key='owner'""", (rival, member))
        lena = _one(conn, """INSERT INTO org_members(org_id,user_id,status,joined_at,home_branch_id)
                             VALUES (%s,%s,'active',now(),%s) RETURNING id""", ORG, lena_user, sid("branch:mum"))
        role = _one(conn, """INSERT INTO org_roles(org_id,name,scope_rule,rank) VALUES (%s,'Mumbai Chat Only','either',20)
                             RETURNING id""", ORG)
        conn.execute("""INSERT INTO org_role_permissions(role_id,permission_id,scope)
                        SELECT %s,id,'branch' FROM permissions WHERE key=ANY(%s)""", (role, list(LENA_KEYS)))
        conn.execute("INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id) VALUES (%s,%s,%s,%s)",
                     (ORG, lena, role, sid("branch:mum")))
        # Lena takes part in Cara's Mumbai thread and in Farhan's Delhi thread.
        for creator, branch in (("Cara Sharma", "branch:mum"), ("Farhan Ali", "branch:del")):
            thread = _one(conn, """SELECT t.id FROM chat_threads t JOIN creators c ON c.id=t.creator_id
                                   WHERE t.org_id=%s AND c.display_name=%s""", ORG, creator)
            conn.execute("""INSERT INTO chat_participants(thread_id,user_id,side,label,org_member_id,branch_id)
                            VALUES (%s,%s,'brand','Lena',%s,%s)""", (thread, lena_user, lena, sid(branch)))
        return {"rival": rival, "lena_member": lena, "lena_role": role}


@pytest.fixture(scope="module")
def world():
    with _temp_db("cn_rbac", migrated=True) as url:
        seed.run(url, extras=True)
        extra = _add_people(url)
        with psycopg.connect(url, row_factory=dict_row) as conn:
            def deal(creator):
                return str(conn.execute("""SELECT d.id FROM deals d JOIN creators c ON c.id=d.creator_id
                                           WHERE c.display_name=%s""", (creator,)).fetchone()["id"])

            def thread(creator):
                return str(conn.execute("""SELECT t.id FROM chat_threads t JOIN creators c ON c.id=t.creator_id
                                           WHERE c.display_name=%s""", (creator,)).fetchone()["id"])

            def ids(table, branch):
                return {str(r["id"]) for r in conn.execute(f"SELECT id FROM {table} WHERE branch_id=%s",
                                                           (sid(branch),)).fetchall()}
            data = {**extra, "url": url, "cara_deal": deal("Cara Sharma"), "tara_deal": deal("Tara Bose"),
                    "rohan_deal": deal("Rohan Das"), "cara_thread": thread("Cara Sharma"),
                    "farhan_thread": thread("Farhan Ali"), "cara": str(sid("creator:cara")),
                    "mum": {t: ids(t, "branch:mum") for t in ("briefs", "events", "deals")},
                    "del": {t: ids(t, "branch:del") for t in ("briefs", "events", "deals")}}
        yield data


@pytest.fixture
def call(world, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", world["url"])
    monkeypatch.setenv("DEMO_AUTH", "true")
    monkeypatch.setenv("DEMO_AUTH_SECRET", SECRET)
    monkeypatch.delenv("APP_ENV", raising=False)
    for name in ("NEON_AUTH_BASE_URL", "NEON_AUTH_ISSUER", "NEON_AUTH_AUDIENCE", "NEON_AUTH_JWKS_URL"):
        monkeypatch.delenv(name, raising=False)
    http, tokens = TestClient(app), {}

    def request(method, path, who, expected=200, **options):
        if who not in tokens:
            response = http.post("/api/v1/demo/session", json={"key": who})
            assert response.status_code == 200, response.text
            tokens[who] = response.json()["token"]
        response = http.request(method, "/api/v1" + path, headers={"Authorization": "Bearer " + tokens[who]},
                                **options)
        assert response.status_code == expected, f"{method} {path} as {who}: {response.status_code} {response.text}"
        return response.json()
    return request


def ids(rows):
    return {row["id"] for row in rows}


# ---------------------------------------------------------------- constants and code
def test_constants_match_the_catalog(conn):
    catalog = {r[0] for r in conn.execute("SELECT key FROM permissions WHERE module IS NOT NULL")}
    constants = {v for name, v in vars(k).items() if name.isupper() and isinstance(v, str)}
    assert constants == catalog
    assert all(name == v.replace(".", "_").upper() for name, v in vars(k).items() if name.isupper() and isinstance(v, str))
    creator_keys = {v for v in constants if v.startswith("creator.")}
    assert k.BINDING <= creator_keys


def test_legacy_map_points_at_real_keys(conn):
    old = {r[0] for r in conn.execute("SELECT key FROM permissions WHERE module IS NULL")}
    new = {r[0] for r in conn.execute("SELECT key FROM permissions WHERE module IS NOT NULL")}
    for key, sources in LEGACY.items():
        assert key in new, key
        for source, cap in sources:
            assert source in old and cap in (None, "own"), (key, source)
            assert source.split(".")[0] == {"org": "brand", "creator": "creator"}[key.split(".")[0]], (key, source)


KEY_LITERAL = re.compile(r"^(brand|creator|org)\.[a-z_]+\.[a-z_]+(\.[a-z_]+)?$")


def test_code_names_permissions_only_through_the_constants():
    """No module spells a key: a typo would deny silently, and old keys must not creep back in."""
    allowed = {API / "modules" / "rbac" / "keys.py", API / "modules" / "rbac" / "legacy.py"}
    offenders = []
    for path in (API / "modules").rglob("*.py"):
        if path in allowed:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and KEY_LITERAL.match(node.value):
                offenders.append(f"{path.name}: {node.value}")
    assert offenders == []


def test_role_names_are_not_permission_checks():
    for name in ("campaigns.py", "contracts.py", "approvals.py", "payments.py", "disputes.py", "creators.py"):
        source = (API / "modules" / "workspace" / name).read_text(encoding="utf-8")
        assert 'grant["system_key"]' not in source and "MANAGERS" not in source, name
        assert "required_role_keys)" not in source.replace("required_role_keys)\n", ""), name


def test_every_key_used_in_code_exists(conn):
    used = set()
    for path in (API / "modules").rglob("*.py"):
        used |= set(re.findall(r"\bk\.((?:ORG|CREATOR)_[A-Z0-9_]+)", path.read_text(encoding="utf-8")))
    assert used and all(hasattr(k, name) for name in used), sorted(n for n in used if not hasattr(k, n))


# ---------------------------------------------------------------- engine: company check
def grant(world, who, key, **options):
    with psycopg.connect(world["url"], row_factory=dict_row) as conn:
        user = conn.execute("SELECT id FROM users WHERE neon_auth_subject=%s", (f"demo:{who}",)).fetchone()["id"]
        return engine.org_grant(conn, user, options.pop("org", ORG), key, **options)


def test_owner_shortcut_step_up_and_owner_only(world):
    owner = grant(world, "olivia", k.ORG_OWNER_COMPANY_CLOSE)
    assert owner["owner"] and owner["scope"] == "organization" and owner["via"] == "owner"
    assert grant(world, "bela", k.ORG_OWNER_COMPANY_CLOSE) is None  # owner-only: never through a role
    assert grant(world, "olivia", k.ORG_TEAM_ROLES_CREATE) is None  # R3: the owner needs step-up too
    assert grant(world, "olivia", k.ORG_TEAM_ROLES_CREATE, step_up=True)["owner"]
    assert grant(world, "olivia", k.ORG_OWNER_COMPANY_CLOSE, org=world["rival"]) is None  # not her company


def test_company_kind(world):
    assert grant(world, "rival", k.ORG_TALENT_ROSTER_VIEW, org=world["rival"]) is None  # agency key, brand company
    with psycopg.connect(world["url"], autocommit=True) as conn:
        conn.execute("UPDATE organizations SET kind='agency' WHERE id=%s", (world["rival"],))
    try:
        assert grant(world, "rival", k.ORG_TALENT_ROSTER_VIEW, org=world["rival"])["owner"]
        assert grant(world, "rival", k.ORG_BRIEFS_LIST_VIEW, org=world["rival"]) is None  # brand-only key
        assert grant(world, "rival", k.ORG_INBOX_THREADS_VIEW, org=world["rival"])["owner"]  # both kinds
    finally:
        with psycopg.connect(world["url"], autocommit=True) as conn:
            conn.execute("UPDATE organizations SET kind='brand' WHERE id=%s", (world["rival"],))


def test_branch_scope_and_clamping_on_new_key_grants(world):
    mumbai, delhi = sid("branch:mum"), sid("branch:del")
    assert grant(world, "lena", k.ORG_INBOX_MESSAGES_SEND_TEXT, branch=mumbai)["via"] == "role"
    assert grant(world, "lena", k.ORG_INBOX_MESSAGES_SEND_TEXT, branch=delhi) is None
    assert grant(world, "lena", k.ORG_INBOX_MESSAGES_SEND_DOCUMENT, branch=mumbai) is None
    assert grant(world, "lena", k.ORG_INBOX_MESSAGES_SEND_TEXT, collection=True)["role_branch_id"] == mumbai
    with psycopg.connect(world["url"], autocommit=True) as conn:
        # claim.take allows only own scope: a company-wide grant is narrowed to the member's own items.
        conn.execute("""INSERT INTO org_role_permissions(role_id,permission_id,scope)
                        SELECT %s,id,'organization' FROM permissions WHERE key=%s""",
                     (world["lena_role"], k.ORG_OUTREACH_CLAIM_TAKE))
    try:
        assert grant(world, "lena", k.ORG_OUTREACH_CLAIM_TAKE, branch=mumbai) is None
        claim = grant(world, "lena", k.ORG_OUTREACH_CLAIM_TAKE, branch=mumbai, owners=(world["lena_member"],))
        assert claim["scope"] == "own"
    finally:
        with psycopg.connect(world["url"], autocommit=True) as conn:
            conn.execute("""DELETE FROM org_role_permissions WHERE role_id=%s
                            AND permission_id=(SELECT id FROM permissions WHERE key=%s)""",
                         (world["lena_role"], k.ORG_OUTREACH_CLAIM_TAKE))


def test_allow_and_deny_overrides(world):
    mumbai, delhi = sid("branch:mum"), sid("branch:del")
    key = k.ORG_INBOX_MESSAGES_SEND_DOCUMENT
    with psycopg.connect(world["url"], autocommit=True) as conn:
        allow = _one(conn, """INSERT INTO org_member_permission_overrides(org_id,member_id,permission_id,effect,branch_id,scope)
                              SELECT %s,%s,id,'allow',%s,'branch' FROM permissions WHERE key=%s RETURNING id""",
                     ORG, world["lena_member"], mumbai, key)
    try:
        assert grant(world, "lena", key, branch=mumbai)["via"] == "override"
        assert grant(world, "lena", key, branch=delhi) is None
        assert grant(world, "lena", key, branch=mumbai, allow_overrides=False) is None
        with psycopg.connect(world["url"], autocommit=True) as conn:
            conn.execute("""INSERT INTO org_member_permission_overrides(org_id,member_id,permission_id,effect)
                            SELECT %s,%s,id,'deny' FROM permissions WHERE key=%s""",
                         (ORG, world["lena_member"], k.ORG_INBOX_MESSAGES_SEND_TEXT))
        assert grant(world, "lena", k.ORG_INBOX_MESSAGES_SEND_TEXT, branch=mumbai) is None  # deny beats the role
        assert grant(world, "lena", k.ORG_INBOX_MESSAGES_READ, branch=mumbai) is not None
    finally:
        with psycopg.connect(world["url"], autocommit=True) as conn:
            conn.execute("DELETE FROM org_member_permission_overrides WHERE member_id=%s OR id=%s",
                         (world["lena_member"], allow))


def test_old_grants_count_with_their_conditions_flags_and_caps(world):
    mumbai = sid("branch:mum")
    # Marketing's old deal grant is own_deals: only with the condition accepted and the member among the owners.
    riya = grant(world, "riya", k.ORG_DEALS_OVERVIEW_VIEW, branch=mumbai, owners=(sid("member:riya"),),
                 conditions=("own_deals",))
    assert riya["via"] == "role" and riya["permission_key"] == "brand.deals.view"
    assert grant(world, "riya", k.ORG_DEALS_OVERVIEW_VIEW, branch=mumbai, owners=(sid("member:riya"),)) is None
    # draft.edit counts brand.briefs.draft only for the member's own briefs (cap), publish for any brief in scope.
    assert grant(world, "riya", k.ORG_BRIEFS_DRAFT_EDIT, branch=mumbai) is None
    assert grant(world, "riya", k.ORG_BRIEFS_DRAFT_EDIT, branch=mumbai, owners=(sid("member:riya"),))["scope"] == "own"
    assert grant(world, "branch-manager", k.ORG_BRIEFS_DRAFT_EDIT, branch=mumbai)["scope"] == "branch"
    # Signing needs the signatory flag on the member, not just a grant that names it.
    assert grant(world, "branch-manager", k.ORG_CONTRACTS_SIGNATURE_SIGN, branch=mumbai, step_up=True,
                 conditions=("within_signing_limit",), flag="authorized_signatory", limit="signing") is None
    assert grant(world, "bela", k.ORG_CONTRACTS_SIGNATURE_SIGN, branch=mumbai, step_up=True,
                 conditions=("within_signing_limit",), flag="authorized_signatory", limit="signing") is not None


def test_unknown_and_old_keys_are_programming_errors(world):
    with pytest.raises(ValueError):
        grant(world, "olivia", "brand.deals.view")
    with pytest.raises(ValueError):
        grant(world, "olivia", "org.deals.overview.viwe")
    with pytest.raises(ValueError):
        grant(world, "olivia", k.CREATOR_DEALS_LIST_VIEW)  # creator key in the company check


# ---------------------------------------------------------------- engine: creator check
def creator(world, who, key, **options):
    with psycopg.connect(world["url"], row_factory=dict_row) as conn:
        user = conn.execute("SELECT id FROM users WHERE neon_auth_subject=%s", (f"demo:{who}",)).fetchone()["id"]
        return engine.require_creator(conn, user, sid("creator:cara"), key, **options)


def test_creator_check(world):
    assert creator(world, "cara", k.CREATOR_MONEY_PAYOUT_CHANGE, step_up=True)["owner"]
    with pytest.raises(engine.HTTPException) as refused:
        creator(world, "cara", k.CREATOR_MONEY_PAYOUT_CHANGE)  # the creator needs step-up for this
    assert refused.value.status_code == 404
    with pytest.raises(engine.HTTPException) as refused:
        creator(world, "max", k.CREATOR_MONEY_PAYOUT_VIEW)  # creator-only: a manager learns it is not theirs
    assert refused.value.status_code == 403
    with pytest.raises(engine.HTTPException) as refused:
        creator(world, "dev", k.CREATOR_MONEY_PAYOUT_VIEW)  # a stranger learns nothing
    assert refused.value.status_code == 404
    assert creator(world, "scheduler", k.CREATOR_CALENDAR_ENTRIES_VIEW)["manager_id"] == sid("manager:cara:scheduler")
    with pytest.raises(engine.HTTPException):
        creator(world, "scheduler", k.CREATOR_INBOX_MESSAGES_READ)
    assert creator(world, "max", k.CREATOR_FINDWORK_BRIEFS_APPLY)["manager_id"]
    with psycopg.connect(world["url"], autocommit=True) as conn:
        conn.execute("UPDATE creator_managers SET ask_me_first=true WHERE id=%s", (sid("manager:cara:max"),))
    try:
        with pytest.raises(engine.HTTPException) as refused:
            creator(world, "max", k.CREATOR_FINDWORK_BRIEFS_APPLY)  # binding: waits for the creator
        assert refused.value.status_code == 403
        assert creator(world, "max", k.CREATOR_FINDWORK_BRIEFS_VIEW)["manager_id"]  # reading is not binding
    finally:
        with psycopg.connect(world["url"], autocommit=True) as conn:
            conn.execute("UPDATE creator_managers SET ask_me_first=false WHERE id=%s", (sid("manager:cara:max"),))


# ---------------------------------------------------------------- per module: allowed, denied, other branch, other company
def test_briefs(world, call):
    path = f"/organizations/{ORG}/briefs"
    assert ids(call("GET", path, "riya")["briefs"]) == world["mum"]["briefs"]       # allowed, own branch only
    assert ids(call("GET", path, "aman")["briefs"]) == world["del"]["briefs"]       # other branch hidden
    assert ids(call("GET", path, "bela")["briefs"]) == world["mum"]["briefs"] | world["del"]["briefs"]
    call("GET", path, "fiona", 404)                                                 # denied: Finance has no briefs
    call("GET", path, "rival", 404)                                                 # other company
    delhi_draft = next(iter(world["del"]["briefs"]))
    call("POST", f"{path}/{delhi_draft}/close", "branch-manager", 404)              # Mumbai manager, Delhi brief


def test_events(world, call):
    path = f"/organizations/{ORG}/events"
    assert ids(call("GET", path, "riya")["events"]) == world["mum"]["events"]
    assert ids(call("GET", path, "aman")["events"]) == world["del"]["events"]
    call("GET", path, "fiona", 404)
    call("GET", path, "rival", 404)
    delhi_event = next(iter(world["del"]["events"]))
    call("POST", f"{path}/{delhi_event}/cancel", "branch-manager", 404)


def test_outreach(world, call):
    status = f"/organizations/{ORG}/outreach/{world['cara']}"
    assert "chip" in call("GET", status, "riya")
    call("GET", status, "fiona", 404)
    call("GET", status, "rival", 404)
    call("POST", status + "/claim", "riya", 404, json={"branch_id": str(sid("branch:del"))})  # other branch
    call("GET", f"/organizations/{ORG}/invitations", "fiona", 404)


def test_deals(world, call):
    deal = f"/deals/{world['cara_deal']}"
    assert call("GET", deal, "riya")["id"] == world["cara_deal"]  # owner, Mumbai
    assert call("GET", deal, "viewer")["id"] == world["cara_deal"]  # read-only role, company-wide
    call("GET", deal, "aman", 404)                                 # other branch
    call("GET", deal, "dev", 404)                                  # denied: unrelated creator
    call("GET", deal, "rival", 404)                                # other company
    listed = ids(call("GET", f"/organizations/{ORG}/deals", "aman")["deals"])
    assert listed and listed <= world["del"]["deals"]


def test_contracts(world, call):
    path = f"/deals/{world['cara_deal']}/contracts"
    call("GET", path, "riya")
    call("GET", path, "negotiator")                                # creator side: terms toggle via role
    call("GET", path, "scheduler", 404)                            # denied: Scheduler cannot see terms
    call("GET", path, "aman", 404)
    call("GET", path, "rival", 404)


def test_deliverables(world, call):
    path = f"/deals/{world['cara_deal']}/deliverables"
    call("GET", path, "riya")
    call("GET", path, "scheduler")                                 # due dates are part of every manager role
    call("GET", path, "dev", 404)
    call("GET", path, "aman", 404)
    call("GET", path, "rival", 404)


def test_payments(world, call):
    path = f"/deals/{world['cara_deal']}/workspace"
    assert call("GET", path, "fiona")["party"] == "brand"          # Finance sees money company-wide
    call("GET", path, "riya")
    call("GET", path, "dev", 404)
    call("GET", path, "aman", 404)
    call("GET", path, "rival", 404)
    call("POST", f"/deals/{world['cara_deal']}/fund", "riya", 404,  # denied: Marketing cannot fund
         json={"step_up_event_id": str(uuid.uuid4())})


def test_disputes(world, call):
    path = f"/deals/{world['tara_deal']}/disputes"                 # Delhi deal with an open dispute
    body = {"statement": "The agreed terms were not met."}
    # Passing the permission check reaches the next rule (403 verification, 409 open dispute); a refusal is 404.
    assert call("POST", path, "olivia", 403, json=body)["detail"] == "A fresh verification for this action is required"
    call("POST", path, "aman", 409, json=body)                     # Marketing may request on their own deal
    call("POST", path, "viewer", 404, json=body)                   # denied: read-only
    call("POST", path, "riya", 404, json=body)                     # other branch
    call("POST", path, "rival", 404, json=body)                    # other company


def test_approvals(world, call):
    path = f"/organizations/{ORG}/approvals"
    everything = call("GET", path, "olivia")["approvals"]
    assert {a["type"] for a in everything} == {"brief_publish", "other"}
    mumbai = call("GET", path, "branch-manager")["approvals"]
    assert [a["type"] for a in mumbai] == ["brief_publish"]         # the Delhi request is out of scope
    assert mumbai[0]["can_decide"] is True
    assert {a["type"] for a in call("GET", path, "fiona")["approvals"]} == set()  # payment approvals only
    call("GET", path, "riya", 404)                                  # denied: Marketing has no approvals queue
    call("GET", path, "rival", 404)                                 # other company


def test_team(world, call):
    path = f"/organizations/{ORG}/team"
    company = {m["name"] for m in call("GET", path, "bela")["members"]}
    branch = {m["name"] for m in call("GET", path, "branch-manager")["members"]}
    assert "Aman Delhi" in company and branch and branch < company
    assert "Aman Delhi" not in branch                               # other branch hidden
    call("GET", path, "riya", 404)                                  # denied: Marketing has no team view
    call("GET", path, "rival", 404)


def test_messaging_splits_message_types(world, call):
    cara, farhan = world["cara_thread"], world["farhan_thread"]
    call("GET", f"/conversations/{cara}/messages", "lena")                         # read
    sent = call("POST", f"/conversations/{cara}/messages", "lena", 201,
                json={"client_id": str(uuid.uuid4()), "body": "Draft is ready: https://example.com/brief"})
    assert sent["id"]
    upload = f"/conversations/{cara}/attachments/upload-url"
    pdf = {"filename": "terms.pdf", "mime_type": "application/pdf", "size_bytes": 1000}
    image = {"filename": "shot.png", "mime_type": "image/png", "size_bytes": 1000}
    call("POST", upload, "lena", 404, json=pdf)                                    # no send_document
    call("POST", upload, "lena", 404, json=image)                                  # no send_media
    call("POST", upload, "riya", 503, json=pdf)   # allowed: reaches storage, which is not configured in tests
    with psycopg.connect(world["url"], autocommit=True) as conn:
        conn.execute("""INSERT INTO org_role_permissions(role_id,permission_id,scope)
                        SELECT %s,id,'branch' FROM permissions WHERE key=%s""",
                     (world["lena_role"], k.ORG_INBOX_MESSAGES_SEND_DOCUMENT))
    try:
        call("POST", upload, "lena", 503, json=pdf)                                # now allowed
        call("POST", upload, "lena", 404, json=image)                              # media still locked
    finally:
        with psycopg.connect(world["url"], autocommit=True) as conn:
            conn.execute("""DELETE FROM org_role_permissions WHERE role_id=%s
                            AND permission_id=(SELECT id FROM permissions WHERE key=%s)""",
                         (world["lena_role"], k.ORG_INBOX_MESSAGES_SEND_DOCUMENT))
    call("GET", f"/conversations/{farhan}/messages", "lena", 404)                  # other branch
    call("GET", f"/conversations/{cara}/messages", "scheduler", 404)               # denied: no chat in the role
    call("GET", f"/conversations/{cara}/messages", "rival", 404)                   # other company
    listed = call("GET", "/conversations", "lena")
    rows = listed if isinstance(listed, list) else listed["conversations"]
    assert {str(r["id"]): r["can_write"] for r in rows} == {cara: True}  # Delhi thread not listed


def test_creator_side(world, call):
    cara = f"/creators/{world['cara']}"
    call("GET", cara + "/deals", "cara")
    call("GET", cara + "/deals", "scheduler")                                      # allowed through the role
    call("GET", cara + "/network", "scheduler", 404)                               # denied: not in Scheduler
    assert call("PATCH", cara + "/settings", "max", 403, json={"routing_mode": "either"})["detail"] == "Only the creator can do this"
    call("GET", cara + "/deals", "dev", 404)                                       # another creator
    call("GET", cara + "/deals", "rival", 404)                                     # a company member


# ---------------------------------------------------------------- GET /me/permissions
def test_my_permissions(world, call):
    owner = call("GET", f"/me/permissions?workspace={ORG}", "olivia")
    keys = {p["key"] for p in owner["permissions"]}
    assert owner["owner"] is True and owner["side"] == "org" and owner["kind"] == "brand"
    assert k.ORG_OWNER_COMPANY_CLOSE in keys and k.ORG_TALENT_ROSTER_VIEW not in keys  # brand company

    riya = {(p["key"], p["scope"]) for p in call("GET", f"/me/permissions?workspace={ORG}", "riya")["permissions"]}
    assert (k.ORG_BRIEFS_DRAFT_CREATE, "branch") in riya and (k.ORG_BRIEFS_DRAFT_EDIT, "own") in riya
    assert not any(key == k.ORG_TEAM_MEMBERS_VIEW or key.startswith("org.owner.") for key, _ in riya)

    lena = call("GET", f"/me/permissions?workspace={ORG}", "lena")["permissions"]
    assert {p["key"] for p in lena} == set(LENA_KEYS)
    assert {(p["scope"], p["branch_id"], p["via"]) for p in lena} == {("branch", str(sid("branch:mum")), "role")}

    cara = call("GET", f"/me/permissions?workspace={world['cara']}", "cara")
    assert cara["owner"] is True and len(cara["permissions"]) == 99
    scheduler = {p["key"] for p in call("GET", f"/me/permissions?workspace={world['cara']}", "scheduler")["permissions"]}
    assert k.CREATOR_CALENDAR_ENTRIES_VIEW in scheduler and k.CREATOR_INBOX_MESSAGES_READ not in scheduler
    assert k.CREATOR_MONEY_PAYOUT_VIEW not in scheduler

    call("GET", f"/me/permissions?workspace={ORG}", "rival", 404)
    call("GET", f"/me/permissions?workspace={world['cara']}", "dev", 404)
    call("GET", f"/me/permissions?workspace={uuid.uuid4()}", "olivia", 404)
    call("GET", "/me/permissions?workspace=nope", "olivia", 422)
