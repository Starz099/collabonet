"""Demo sign-in and the workspace APIs the web app reads, run against the full demo seed.

Every request uses a token from POST /api/v1/demo/session, so these tests also prove demo personas go
through the normal token verification and permission checks.
"""
from datetime import datetime, timedelta, timezone

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient

from core import security
from db import seed
from db.seed import sid
from main import app

SECRET = "test-demo-secret-0123456789abcdef-0123456789"
ORG = f"/organizations/{sid('org')}"


@pytest.fixture
def demo(db_url, monkeypatch):
    seed.run(db_url, extras=True)
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("DEMO_AUTH", "true")
    monkeypatch.setenv("DEMO_AUTH_SECRET", SECRET)
    monkeypatch.delenv("APP_ENV", raising=False)
    for name in ("NEON_AUTH_BASE_URL", "NEON_AUTH_ISSUER", "NEON_AUTH_AUDIENCE", "NEON_AUTH_JWKS_URL"):
        monkeypatch.delenv(name, raising=False)
    http = TestClient(app)
    tokens = {}

    def call(method, path, who, expected=200, **options):
        if who and who not in tokens:
            response = http.post("/api/v1/demo/session", json={"key": who})
            assert response.status_code == 200, response.text
            tokens[who] = response.json()["token"]
        headers = {"Authorization": "Bearer " + tokens[who]} if who else {}
        response = http.request(method, "/api/v1" + path, headers=headers, **options)
        assert response.status_code == expected, f"{method} {path} as {who}: {response.text}"
        return response.json()

    call.http, call.url = http, db_url
    return call


def step_up(demo, who, purpose, entity_type, entity_id):
    return demo("POST", "/demo/step-up", who, 201,
                json={"purpose": purpose, "entity_type": entity_type, "entity_id": str(entity_id)})["id"]


def sql(demo, query, *params):
    with psycopg.connect(demo.url) as conn:
        return conn.execute(query, params).fetchall()


# ---------------------------------------------------------------- demo auth
def test_demo_personas_and_sessions_use_normal_verification(demo):
    personas = {p["key"]: p for p in demo("GET", "/demo/personas", None)["personas"]}
    assert {"olivia", "riya", "aman", "fiona", "cara", "max", "branch-manager", "viewer", "scheduler"} <= set(personas)
    assert "staff" not in personas  # no workspace, nothing to demo
    assert personas["riya"]["workspaces"][0]["role"] == "Marketing Employee"
    assert any(w["side"] == "creator" for w in personas["max"]["workspaces"])
    assert any(w["side"] == "creator" for w in personas["max"]["workspaces"])
    assert personas["max"]["workspaces"][0]["side"] == "brand"  # Talent Desk, an agency company
    account = demo("GET", "/account", "riya")
    assert account["state"] == "ready" and account["subject"] == "demo:riya"
    assert account["user"]["workspaces"][0]["branch"] == "Mumbai"
    assert demo.http.post("/api/v1/demo/session", json={"key": "nobody"}).status_code == 404
    assert demo.http.post("/api/v1/demo/session", json={"key": "Bad Key!"}).status_code == 422


def test_demo_tokens_are_rejected_when_disabled_forged_or_in_production(demo, monkeypatch):
    token = demo.http.post("/api/v1/demo/session", json={"key": "riya"}).json()["token"]
    ok = {"Authorization": "Bearer " + token}
    assert demo.http.get("/api/v1/account", headers=ok).status_code == 200
    forged = jwt.encode({"sub": "demo:olivia", "iss": security.DEMO_ISSUER, "aud": security.DEMO_ISSUER,
                         "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, "x" * 40, algorithm="HS256")
    assert demo.http.get("/api/v1/account", headers={"Authorization": "Bearer " + forged}).status_code == 401
    expired = jwt.encode({"sub": "demo:riya", "iss": security.DEMO_ISSUER, "aud": security.DEMO_ISSUER,
                          "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}, SECRET, algorithm="HS256")
    assert demo.http.get("/api/v1/account", headers={"Authorization": "Bearer " + expired}).status_code == 401
    not_demo = jwt.encode({"sub": "riya", "iss": security.DEMO_ISSUER, "aud": security.DEMO_ISSUER,
                           "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, SECRET, algorithm="HS256")
    assert demo.http.get("/api/v1/account", headers={"Authorization": "Bearer " + not_demo}).status_code == 401
    monkeypatch.setenv("APP_ENV", "production")
    assert demo.http.get("/api/v1/demo/personas").status_code == 404
    assert demo.http.get("/api/v1/account", headers=ok).status_code in (401, 503)
    monkeypatch.delenv("APP_ENV")
    monkeypatch.setenv("DEMO_AUTH", "false")
    assert demo.http.post("/api/v1/demo/session", json={"key": "riya"}).status_code == 404
    assert demo.http.get("/api/v1/account", headers=ok).status_code in (401, 503)
    monkeypatch.setenv("DEMO_AUTH", "true")
    monkeypatch.setenv("DEMO_AUTH_SECRET", "short")
    assert demo.http.post("/api/v1/demo/session", json={"key": "riya"}).status_code == 503


def test_neon_tokens_cannot_claim_a_demo_subject(monkeypatch):
    from types import SimpleNamespace
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setenv("NEON_AUTH_ISSUER", "https://auth.example")
    monkeypatch.setenv("NEON_AUTH_AUDIENCE", "collabonet")
    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "https://auth.example/jwks")
    monkeypatch.setattr(security, "jwks", lambda _: SimpleNamespace(
        get_signing_key_from_jwt=lambda _: SimpleNamespace(key=key.public_key())))
    token = jwt.encode({"sub": "demo:olivia", "iss": "https://auth.example", "aud": "collabonet",
                        "exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, key, algorithm="RS256")
    with pytest.raises(Exception) as error:
        security.verify_token(token)
    assert error.value.status_code == 401


# ---------------------------------------------------------------- briefs and approvals
def test_brief_visibility_follows_branch_and_role(demo):
    titles = lambda who: {b["title"] for b in demo("GET", ORG + "/briefs", who)["briefs"]}
    assert titles("riya") == {"Summer Cooler Reel Campaign", "Winter Citrus Launch", "Diwali Gifting Series",
                              "Monsoon Getaway Reels", "Street Snack Pairings", "Morning Workout Hydration",
                              "Festive Sparkle Campaign"}
    assert titles("aman") == {"Delhi Street Food Series", "Monsoon Launch (draft)", "Old Delhi Food Walk"}
    assert len(titles("olivia")) == 10 and len(titles("viewer")) == 10  # incl. the agency story brief
    demo("GET", ORG + "/briefs", "fiona", 404)
    diwali = next(b for b in demo("GET", ORG + "/briefs", "riya")["briefs"] if b["title"].startswith("Diwali"))
    assert diwali["status"] == "pending_approval" and diwali["platforms"] == ["instagram"]
    demo("GET", ORG + "/briefs", "cara", 404)


def test_brief_draft_publish_cap_approval_and_close(demo):
    body = {"title": "Spring Mocktails", "description": "Three reels for spring.", "budget_amount": "20000",
            "platforms": ["instagram"], "genres": ["food"],
            "deliverables": [{"title": "Reel", "platform": "instagram", "acceptance_criteria": "Bottle visible"}]}
    brief = demo("POST", ORG + "/briefs", "riya", 201, json=body)
    assert brief["status"] == "draft" and brief["branch"] == "Mumbai" and float(brief["budget_cap"]) == 50000
    assert brief["deliverables"][0]["title"] == "Reel" and brief["genres"] == ["Food & Beverage"]
    demo("POST", ORG + f"/briefs/{brief['id']}/publish", "aman", 404)
    assert demo("POST", ORG + f"/briefs/{brief['id']}/publish", "riya")["status"] == "open"
    demo("POST", ORG + f"/briefs/{brief['id']}/publish", "riya", 409)
    demo("POST", ORG + "/briefs", "viewer", 404, json=body)
    demo("POST", ORG + "/briefs", "riya", 422, json={**body, "budget_amount": "-1"})

    big = demo("POST", ORG + "/briefs", "riya", 201, json={**body, "title": "Summer Mega", "budget_amount": "90000"})
    assert demo("POST", ORG + f"/briefs/{big['id']}/publish", "riya")["status"] == "pending_approval"
    demo("GET", ORG + "/approvals", "riya", 404)  # Marketing has no Approvals queue
    mine = next(a for a in demo("GET", ORG + "/approvals", "branch-manager")["approvals"] if a["subject_id"] == big["id"])
    assert mine["status"] == "pending" and mine["can_decide"] is True and mine["requested_by_name"] == "Riya Mumbai"
    demo("POST", ORG + f"/approvals/{mine['id']}/decision", "riya", 409, json={"decision": "approved"})
    decided = demo("POST", ORG + f"/approvals/{mine['id']}/decision", "branch-manager", json={"decision": "approved"})
    assert decided["status"] == "approved" and decided["decided_by_name"] == "Meera Iyer"
    assert next(b for b in demo("GET", ORG + "/briefs", "riya")["briefs"] if b["id"] == big["id"])["status"] == "open"
    demo("POST", ORG + f"/approvals/{mine['id']}/decision", "olivia", 409, json={"decision": "approved"})

    demo("POST", ORG + f"/briefs/{brief['id']}/close", "riya", 404)
    assert demo("POST", ORG + f"/briefs/{brief['id']}/close", "branch-manager")["status"] == "closed"


def test_finance_sees_only_payment_approvals_and_rejection_keeps_draft(demo):
    assert demo("GET", ORG + "/approvals", "fiona")["approvals"] == []
    demo("GET", ORG + "/approvals", "viewer", 404)
    pending = next(a for a in demo("GET", ORG + "/approvals", "olivia")["approvals"] if a["type"] == "brief_publish")
    assert pending["subject_title"] == "Diwali Gifting Series"
    demo("POST", ORG + f"/approvals/{pending['id']}/decision", "fiona", 404, json={"decision": "approved"})
    assert demo("POST", ORG + f"/approvals/{pending['id']}/decision", "olivia",
                json={"decision": "rejected", "note": "Trim the budget"})["status"] == "rejected"
    diwali = next(b for b in demo("GET", ORG + "/briefs", "riya")["briefs"] if b["id"] == str(sid("brief:diwali")))
    assert diwali["status"] == "draft"


# ---------------------------------------------------------------- applications
def test_applications_apply_withdraw_accept_and_fill(demo):
    maya, dev = sid("creator:maya"), sid("creator:dev")
    winter = str(sid("brief:winter"))
    briefs = demo("GET", f"/creators/{maya}/opportunities", "maya")["briefs"]
    assert {b["title"] for b in briefs} >= {"Winter Citrus Launch", "Delhi Street Food Series"}
    demo("POST", f"/creators/{maya}/applications", "maya", 409, json={"brief_id": winter, "pitch": "Again"})
    applied = demo("POST", f"/creators/{dev}/applications", "dev", 201,
                   json={"brief_id": winter, "pitch": "Road trip tasting", "proposed_rate": "30000"})
    assert applied["status"] == "applied" and applied["brief_title"] == "Winter Citrus Launch"
    demo("POST", f"/creators/{dev}/applications", "maya", 404, json={"brief_id": winter, "pitch": "Not mine"})
    assert demo("POST", f"/creators/{dev}/applications/{applied['id']}/withdraw", "dev")["status"] == "withdrawn"
    demo("POST", f"/creators/{dev}/applications/{applied['id']}/withdraw", "dev", 409)
    demo("POST", f"/creators/{dev}/applications", "dev", 409,
         json={"brief_id": str(sid("brief:diwali")), "pitch": "Draft brief"})

    listed = demo("GET", ORG + "/applications", "riya")["applications"]
    maya_app = next(a for a in listed if a["creator_name"] == "Maya Iyer")
    assert all(a["brief_title"] != "Delhi Street Food Series" for a in listed)
    demo("POST", ORG + f"/applications/{maya_app['id']}/decision", "aman", 404, json={"decision": "accepted"})
    accepted = demo("POST", ORG + f"/applications/{maya_app['id']}/decision", "riya", json={"decision": "accepted"})
    assert accepted["status"] == "accepted" and accepted["thread_id"]
    assert next(b for b in demo("GET", ORG + "/briefs", "riya")["briefs"] if b["id"] == winter)["status"] == "filled"
    conversations = demo("GET", "/conversations", "riya")["conversations"]
    assert any(c["id"] == accepted["thread_id"] for c in conversations)
    chip = sql(demo, "SELECT chip FROM v_outreach_chip WHERE org_id=%s AND creator_id=%s", sid("org"), maya)
    assert chip[0][0] == "engaged"
    deal = demo("POST", ORG + "/deals", "riya", 201, json={"application_id": accepted["id"]})
    assert deal["source"] == "brief" and deal["status"] == "draft"
    assert demo("POST", ORG + "/deals", "riya", 201, json={"application_id": accepted["id"]})["id"] == deal["id"]
    demo("POST", ORG + "/deals", "riya", 422, json={"application_id": accepted["id"], "invitation_id": accepted["id"]})


def test_manager_ask_me_first_blocks_binding_actions(demo):
    cara, max_id = sid("creator:cara"), sid("manager:cara:max")
    demo("PATCH", f"/creators/{cara}/managers/{max_id}", "max", 403, json={"ask_me_first": True})
    demo("PATCH", f"/creators/{cara}/managers/{max_id}", "cara", json={"ask_me_first": True})
    queued = demo("POST", f"/creators/{cara}/applications", "max", 202,
                  json={"brief_id": str(sid("brief:street")), "pitch": "On behalf of Cara"})
    assert queued["queued"] is True  # waits in the creator's queue (tests/test_creator_team.py)
    demo("PATCH", f"/creators/{cara}/managers/{max_id}", "cara", json={"ask_me_first": False})
    made = demo("POST", f"/creators/{cara}/applications", "max", 201,
                json={"brief_id": str(sid("brief:street")), "pitch": "On behalf of Cara"})
    assert made["submitted_via_manager_id"] == str(max_id)
    demo("GET", f"/creators/{cara}/opportunities", "scheduler", 404)


# ---------------------------------------------------------------- events
def test_events_walk_in_join_approval_and_cancel(demo):
    events = {e["title"]: e for e in demo("GET", ORG + "/events", "aman")["events"]}
    mixer = events["Creator Mixer Delhi"]
    assert set(events) == {"Creator Mixer Delhi"}
    pending = next(r for r in mixer["registrations"] if r["creator_name"] == "Nisha Kapoor")
    assert pending["status"] == "pending_approval"
    path = ORG + f"/events/{mixer['id']}/registrations/{pending['id']}/decision"
    demo("POST", path, "riya", 404, json={"decision": "confirmed"})
    decided = demo("POST", path, "aman", json={"decision": "confirmed"})
    assert next(r for r in decided["registrations"] if r["id"] == pending["id"])["status"] == "confirmed"
    demo("POST", path, "aman", 409, json={"decision": "rejected"})
    thread = sql(demo, "SELECT thread_id FROM chat_thread_origins WHERE registration_id=%s", pending["id"])
    assert thread and any(c["id"] == str(thread[0][0]) for c in demo("GET", "/conversations", "aman")["conversations"])

    cara, esha = sid("creator:cara"), sid("creator:esha")
    launch = sid("event:launch")
    joined = demo("POST", f"/creators/{cara}/events/{launch}/join", "cara", 201)
    assert joined["status"] == "confirmed"
    demo("POST", f"/creators/{cara}/events/{launch}/join", "cara", 409)
    demo("POST", f"/creators/{esha}/events/{launch}/join", "esha", 409)  # not verified
    demo("POST", f"/creators/{cara}/events/{sid('event:dinner')}/join", "cara", 404)  # invite-only
    regs = demo("GET", f"/creators/{cara}/registrations", "cara")["registrations"]
    assert any(r["event_title"] == "Lumen Launch Party" and r["status"] == "confirmed" for r in regs)

    body = {"title": "Rooftop Tasting", "mode": "invite_only", "starts_at": "2030-01-10T18:00:00Z",
            "ends_at": "2030-01-10T21:00:00Z", "capacity": 12, "platforms": ["instagram"]}
    demo("POST", ORG + "/events", "riya", 422, json={**body, "ends_at": "2030-01-10T17:00:00Z"})
    created = demo("POST", ORG + "/events", "riya", 201, json=body)
    assert demo("POST", ORG + f"/events/{created['id']}/publish", "riya")["status"] == "pending_approval"
    request = next(a for a in demo("GET", ORG + "/approvals", "branch-manager")["approvals"]
                   if a["subject_id"] == created["id"])
    demo("POST", ORG + f"/approvals/{request['id']}/decision", "branch-manager", json={"decision": "approved"})
    published = next(e for e in demo("GET", ORG + "/events", "riya")["events"] if e["id"] == created["id"])
    assert published["status"] == "published"
    demo("POST", ORG + f"/events/{created['id']}/cancel", "riya", 404)
    assert demo("POST", ORG + f"/events/{created['id']}/cancel", "olivia")["status"] == "cancelled"


# ---------------------------------------------------------------- deal room and payments
def test_deal_workspace_scopes_terms_and_payments(demo):
    summer = sid("deal:summer")
    room = demo("GET", f"/deals/{summer}/workspace", "cara")
    assert room["party"] == "creator" and room["creator_name"] == "Cara Sharma" and room["branch"] == "Mumbai"
    assert room["versions"][0]["status"] == "signed" and len(room["milestones"]) == 2
    assert room["deliverables"][0]["submissions"][0]["via_manager"] is True
    assert room["holds"][0]["status"] == "held" and room["releases"][0]["status"] == "approved"
    limited = demo("GET", f"/deals/{summer}/workspace", "scheduler")
    assert limited["can_view_terms"] is False and limited["versions"] == [] and limited["holds"] == []
    assert demo("GET", f"/deals/{summer}/workspace", "riya")["party"] == "brand"
    demo("GET", f"/deals/{summer}/workspace", "aman", 404)
    demo("GET", f"/deals/{summer}/workspace", "dev", 404)


def sign_street_deal(demo):
    """Farhan accepts and signs the sent version, Bela signs for the brand: the deal awaits funding."""
    deal = sid("deal:street")
    room = demo("GET", f"/deals/{deal}/workspace", "farhan")
    version = room["versions"][-1]
    assert room["status"] == "negotiating" and version["status"] == "sent"
    contract = f"/deals/{deal}/contracts/{version['id']}"
    proof = step_up(demo, "farhan", "contract_acceptance", "contract_version", version["id"])
    demo("POST", contract + "/accept", "farhan", json={"step_up_event_id": proof, "content_hash": version["content_hash"],
                                                       "party": "creator"})
    for who, party in (("farhan", "creator"), ("bela", "brand")):
        proof = step_up(demo, who, "contract_signature", "contract_version", version["id"])
        demo("POST", contract + "/sign", who, json={"step_up_event_id": proof,
                                                     "content_hash": version["content_hash"], "party": party})
    return deal


def test_full_deal_from_sent_contract_to_completion(demo):
    deal = sign_street_deal(demo)
    room = demo("GET", f"/deals/{deal}/workspace", "aman")
    assert room["status"] == "pending_funding" and len(room["milestones"]) == 1
    proof = step_up(demo, "riya", "fund_hold", "deal", deal)

    demo("POST", f"/deals/{deal}/fund", "riya", 404, json={"step_up_event_id": proof})
    demo("POST", f"/deals/{deal}/fund", "fiona", 403, json={"step_up_event_id": proof})
    funded = demo("POST", f"/deals/{deal}/fund", "fiona", 201,
                  json={"mode": "full", "step_up_event_id": step_up(demo, "fiona", "fund_hold", "deal", deal)})
    assert funded["deal"]["status"] == "active" and funded["deal"]["funding_status"] == "held"
    demo("POST", f"/deals/{deal}/fund", "fiona", 409,
         json={"step_up_event_id": step_up(demo, "fiona", "fund_hold", "deal", deal)})

    room = demo("GET", f"/deals/{deal}/workspace", "farhan")
    item, milestone = room["deliverables"][0], room["milestones"][0]
    release_path = f"/deals/{deal}/milestones/{milestone['id']}/release"
    demo("POST", release_path, "aman", 409, json={"step_up_event_id": step_up(demo, "aman", "release_funds", "deal", deal)})
    submission = demo("POST", f"/deals/{deal}/deliverables/{item['id']}/submissions", "farhan", 201,
                      json={"url": "https://instagram.example/reel/street"})
    demo("POST", f"/deals/{deal}/deliverables/{item['id']}/submissions/{submission['id']}/review", "aman", 201,
         json={"decision": "approved"})
    demo("POST", f"/deals/{deal}/complete", "aman", 409)
    released = demo("POST", release_path, "aman", 201,
                    json={"step_up_event_id": step_up(demo, "aman", "release_funds", "deal", deal)})
    assert released["status"] == "pending_second_approval"  # 30,000 is above Aman's 5,000 release limit
    queue = demo("GET", ORG + "/approvals", "fiona")["approvals"]
    request = next(a for a in queue if a["type"] == "release_second_approval")
    assert request["can_decide"] is True and request["deal_id"] == str(deal)
    demo("POST", ORG + f"/approvals/{request['id']}/decision", "aman", 409, json={"decision": "approved"})
    demo("POST", ORG + f"/approvals/{request['id']}/decision", "fiona", 403, json={"decision": "approved"})
    demo("POST", ORG + f"/approvals/{request['id']}/decision", "fiona",
         json={"decision": "approved", "step_up_event_id": step_up(demo, "fiona", "release_funds", "deal", deal)})
    room = demo("GET", f"/deals/{deal}/workspace", "aman")
    assert room["funding_status"] == "released" and room["milestones"][0]["status"] == "released"
    assert room["releases"][0]["status"] == "paid" and room["releases"][0]["second_approver_name"] == "Fiona Finance"
    assert demo("POST", f"/deals/{deal}/complete", "aman")["status"] == "completed"
    ledger = sql(demo, "SELECT entry_type::text FROM payment_ledger WHERE deal_id=%s ORDER BY id", deal)
    assert [row[0] for row in ledger] == ["hold_authorized", "release"]


def test_step_up_is_single_use_and_bound_to_the_entity(demo):
    deal = sign_street_deal(demo)
    proof = step_up(demo, "fiona", "fund_hold", "deal", sid("deal:summer"))
    demo("POST", f"/deals/{deal}/fund", "fiona", 403, json={"step_up_event_id": proof})  # wrong deal
    other = step_up(demo, "olivia", "fund_hold", "deal", deal)
    demo("POST", f"/deals/{deal}/fund", "fiona", 403, json={"step_up_event_id": other})  # someone else's proof
    wrong_purpose = step_up(demo, "fiona", "release_funds", "deal", deal)
    demo("POST", f"/deals/{deal}/fund", "fiona", 403, json={"step_up_event_id": wrong_purpose})
    good = step_up(demo, "fiona", "fund_hold", "deal", deal)
    demo("POST", f"/deals/{deal}/fund", "fiona", 201, json={"mode": "milestone", "step_up_event_id": good})
    reused = demo.http.post(f"/api/v1/deals/{deal}/fund", json={"step_up_event_id": good},
                            headers={"Authorization": "Bearer " + demo.http.post(
                                "/api/v1/demo/session", json={"key": "fiona"}).json()["token"]})
    assert reused.status_code in (403, 409)
    demo("POST", "/demo/step-up", "fiona", 422, json={"purpose": "password_reset", "entity_type": "deal",
                                                       "entity_id": str(deal)})


# ---------------------------------------------------------------- brand context
def test_membership_team_relationships_audit_and_calendar(demo):
    me = demo("GET", ORG + "/membership", "riya")
    assert me["role"] == "Marketing Employee" and me["branch"] == "Mumbai"
    assert me["flags"] == {"signatory": False, "funder": False} and float(me["limits"]["release"]) == 5000
    assert {"Olivia Owner", "Aman Delhi"} <= {p["name"] for p in me["directory"]}
    assert {b["name"] for b in me["organization"]["branches"]} == {"New York", "Delhi", "Mumbai", "Africa"}
    demo("GET", ORG + "/membership", "cara", 404)
    demo("GET", ORG + "/team", "riya", 404)
    members = demo("GET", ORG + "/team", "olivia")["members"]
    assert {m["role"] for m in members} >= {"Brand Manager", "Marketing Employee", "Finance", "Viewer", "Branch Manager"}
    assert next(m for m in members if m["name"] == "Olivia Owner")["is_owner"] is True
    assert next(m for m in members if m["name"] == "Bela Brandmanager")["authority"]["is_authorized_signatory"]

    rel = demo("GET", ORG + "/relationships", "riya")
    claims = {c["creator_id"]: c for c in rel["claims"]}
    assert claims[str(sid("creator:cara"))]["state"] == "engaged"
    assert claims[str(sid("creator:arjun"))]["state"] == "invited"
    assert claims[str(sid("creator:arjun"))]["owner_name"] == "Aman Delhi"
    assert any(c["creator_id"] == str(sid("creator:dev")) for c in rel["cooldowns"])
    demo("GET", ORG + "/relationships", "fiona", 404)

    assert demo("GET", ORG + "/audit", "olivia")["entries"]
    demo("GET", ORG + "/audit", "riya", 404)

    assert [e["title"] for e in demo("GET", ORG + "/calendar", "riya")["entries"]] == ["Shortlist winter creators"]
    assert demo("GET", ORG + "/calendar", "aman")["entries"] == []
    task = demo("POST", ORG + "/calendar", "aman", 201, json={"title": "Call venue", "starts_at": "2030-02-01T10:00:00Z"})
    demo("DELETE", ORG + f"/calendar/{task['id']}", "riya", 404)
    demo("DELETE", ORG + f"/calendar/{task['id']}", "aman")
    demo("POST", ORG + "/calendar", "aman", 422, json={"title": "", "starts_at": "2030-02-01T10:00:00Z"})


# ---------------------------------------------------------------- creator context
def test_creator_network_collab_requests_and_chat(demo):
    nia, maya = sid("creator:nia"), sid("creator:maya")
    network = demo("GET", f"/creators/{nia}/network", "nia")
    assert [c["display_name"] for c in network["connections"]] == ["Kabir Mehta"]
    assert any(c["display_name"] == "Maya Iyer" for c in network["directory"])
    sent = demo("POST", f"/creators/{nia}/collab-requests", "nia", 201,
                json={"to_creator_id": str(maya), "title": "Plant-based Pune guide"})
    demo("POST", f"/creators/{nia}/collab-requests", "nia", 409, json={"to_creator_id": str(maya), "title": "Again"})
    demo("POST", f"/creators/{maya}/collab-requests", "maya", 409, json={"to_creator_id": str(nia), "title": "Reverse"})
    demo("POST", f"/creators/{nia}/collab-requests/{sent['id']}/decision", "nia", 404, json={"decision": "accepted"})
    accepted = demo("POST", f"/creators/{maya}/collab-requests/{sent['id']}/decision", "maya",
                    json={"decision": "accepted"})
    assert accepted["status"] == "accepted" and accepted["thread_id"]
    assert "Maya Iyer" in [c["display_name"] for c in demo("GET", f"/creators/{nia}/network", "nia")["connections"]]
    assert any(c["id"] == accepted["thread_id"] for c in demo("GET", "/conversations", "maya")["conversations"])
    demo("POST", f"/creators/{sid('creator:cara')}/collab-requests", "max", 403,
         json={"to_creator_id": str(nia), "title": "Manager cannot send"})


def test_creator_team_settings_activity_and_calendar(demo):
    cara = sid("creator:cara")
    owner_view = demo("GET", f"/creators/{cara}/team", "cara")
    assert {m["role"] for m in owner_view["managers"]} == {"Scheduler", "Negotiator", "Operator"}
    assert owner_view["payout"]["account_mask"] == "****4242" and owner_view["routing_mode"] == "either"
    manager_view = demo("GET", f"/creators/{cara}/team", "max")
    assert [m["name"] for m in manager_view["managers"]] == ["Max Manager"] and "payout" not in manager_view
    negotiator = sid("manager:cara:negotiator")
    demo("PATCH", f"/creators/{cara}/managers/{negotiator}", "cara", 422, json={"delegated_signing_enabled": True})
    updated = demo("PATCH", f"/creators/{cara}/managers/{negotiator}", "cara",
                   json={"role_id": str(sid("creator-role:cara:operator")), "delegated_signing_enabled": True,
                         "delegated_signing_cap": "50000"})
    entry = next(m for m in updated["managers"] if m["id"] == str(negotiator))
    assert entry["role"] == "Operator" and entry["delegated_signing_enabled"]
    assert next(w for w in demo("GET", "/account", "negotiator")["user"]["workspaces"]
                if w["side"] == "creator")["role"] == "Operator"
    revoked = demo("POST", f"/creators/{cara}/managers/{negotiator}/revoke", "cara")
    assert next(m for m in revoked["managers"] if m["id"] == str(negotiator))["status"] == "revoked"
    account = demo("GET", "/account", "negotiator")["user"]
    assert all(w["side"] != "creator" for w in account["workspaces"])  # the agency workspace remains
    assert demo("PATCH", f"/creators/{cara}/settings", "cara", json={"routing_mode": "manager_first"})["routing_mode"] == "manager_first"
    demo("PATCH", f"/creators/{cara}/settings", "max", 403, json={"routing_mode": "either"})

    assert demo("GET", f"/creators/{cara}/activity", "cara")["entries"]
    assert all(e["by_manager"] for e in demo("GET", f"/creators/{cara}/activity", "max")["entries"])

    assert [e["title"] for e in demo("GET", f"/creators/{cara}/calendar", "cara")["entries"]] == ["Shoot story set"]
    task = demo("POST", f"/creators/{cara}/calendar", "scheduler", 201,
                json={"title": "Reminder for Cara", "starts_at": "2030-03-01T09:00:00Z"})
    assert len(demo("GET", f"/creators/{cara}/calendar", "max")["entries"]) == 2
    demo("DELETE", f"/creators/{cara}/calendar/{task['id']}", "cara")
    demo("GET", f"/creators/{cara}/calendar", "dev", 404)
