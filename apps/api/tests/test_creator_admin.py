"""Creator administration against the full demo seed: manager invites, the manager visibility toggles,
the payout account change and its cooling-off, and manager access requests.

Every request uses a token from POST /api/v1/demo/session, like tests/test_demo_workspace.py.
"""
import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from db import seed_creator_admin
from db.seed import sid
from modules.rbac import keys as k
from modules.workspace.access import creator_grant
from tests.test_demo_workspace import demo, sql, step_up  # noqa: F401 - demo fixture and helpers

CARA = sid("creator:cara")
BASE = f"/creators/{CARA}"
ORG = f"/organizations/{sid('org')}"
SUMMER = str(sid("deal:summer"))
TERMS = {"party": "brand", "total_amount": "1000", "milestones": [{"title": "Delivery", "amount": "1000"}],
         "deliverables": [{"title": "Event story", "acceptance_criteria": "Show the product", "milestone": 1}]}


def by_id(team):
    return {m["id"]: m for m in team["managers"]}


def grant(demo, who, key):
    """The permission check the creator endpoints use: the manager id when granted, else None."""
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        found = creator_grant(conn, sid(f"user:{who}"), CARA, key)
    return found["manager_id"] if found else None


# ---------------------------------------------------------------- C1 manager invites
def test_manager_invite_is_owner_only_unique_and_keeps_the_token_secret(demo):
    path = BASE + "/managers"
    pending = next(m for m in demo("GET", BASE + "/team", "cara")["managers"]
                   if m["invited_email"] == "ops@talent.example")
    assert (pending["status"], pending["name"], pending["manager_user_id"]) == ("invited", None, None)
    assert pending["preset"] == "operator" and pending["agency_name"] == "Talent Desk"

    body = {"email": "lena@agency.example", "preset": "scheduler"}
    demo("POST", path, "max", 403, json=body)
    demo("POST", path, "dev", 404, json=body)
    for email in ("cara@creators.example", "Cara@Creators.example"):
        assert demo("POST", path, "cara", 409, json={**body, "email": email})["detail"] == "You cannot invite yourself."
    for email in ("ops@talent.example", "OPS@talent.example", "max@talent.example"):
        assert demo("POST", path, "cara", 409, json={**body, "email": email})["detail"] == (
            "This person is already your manager or has a pending invite.")
    for bad in ({"email": "not-an-email"}, {"preset": "custom"}, {"agency_name": ""}, {"token": "abc"}):
        demo("POST", path, "cara", 422, json={**body, **bad})

    team = demo("POST", path, "cara", 201, json={**body, "agency_name": "Lena Talent"})
    entry = next(m for m in team["managers"] if m["invited_email"] == "lena@agency.example")
    assert (entry["status"], entry["name"], entry["manager_user_id"], entry["preset"]) == (
        "invited", None, None, "scheduler")
    assert entry["agency_name"] == "Lena Talent" and entry["sees_amounts"] is False and "payout" in team
    assert "token" not in json.dumps(team)
    stored = sql(demo, """
        SELECT cm.invited_by_user_id, length(cm.invite_token_hash), r.system_key, cm.invite_expires_at - cm.invited_at
        FROM creator_managers cm JOIN creator_roles r ON r.id=cm.role_id WHERE cm.id=%s""", entry["id"])
    assert stored == [(sid("user:cara"), 32, "scheduler", timedelta(days=7))]
    assert sql(demo, """SELECT actor_user_id, actor_capacity::text, on_behalf_of_creator_id FROM audit_log
        WHERE action='manager.invited' AND entity_id=%s""", entry["id"]) == [(sid("user:cara"), "self", CARA)]
    assert [m["name"] for m in demo("GET", BASE + "/team", "max")["managers"]] == ["Max Manager"]
    demo("POST", path, "cara", 409, json=body)

    demo("POST", BASE + f"/managers/{entry['id']}/revoke", "cara")  # a revoked invite frees the address
    again = demo("POST", path, "cara", 201, json=body)
    assert [m["status"] for m in again["managers"] if m["invited_email"] == "lena@agency.example"] == [
        "revoked", "invited"]


# ---------------------------------------------------------------- C2 visibility toggles
def test_visibility_toggles_are_idempotent_overrides_that_the_permission_check_honours(demo):
    scheduler, negotiator = sid("manager:cara:scheduler"), sid("manager:cara:negotiator")
    seeded = by_id(demo("GET", BASE + "/team", "cara"))
    assert seeded[str(negotiator)]["sees_amounts"] is True and seeded[str(negotiator)]["sees_disputes"] is False
    assert grant(demo, "negotiator", k.CREATOR_MONEY_AMOUNTS_VIEW) == negotiator
    assert grant(demo, "scheduler", k.CREATOR_MONEY_AMOUNTS_VIEW) is None

    path = BASE + f"/managers/{scheduler}"
    demo("PATCH", path, "scheduler", 403, json={"sees_amounts": True})
    demo("PATCH", path, "dev", 404, json={"sees_amounts": True})
    demo("PATCH", path, "cara", 422, json={"sees_amounts": "maybe"})
    demo("PATCH", path, "cara", 422, json={"sees_amounts": True, "delegated_signing_enabled": True})  # no cap
    assert by_id(demo("GET", BASE + "/team", "cara"))[str(scheduler)]["sees_amounts"] is False

    for _ in range(2):
        entry = by_id(demo("PATCH", path, "cara", json={"sees_amounts": True, "sees_disputes": True}))[str(scheduler)]
    assert (entry["sees_amounts"], entry["sees_earnings"], entry["sees_disputes"]) == (True, False, True)
    overrides = sql(demo, """
        SELECT p.key, x.deal_id, x.item_key, x.cap_amount, x.valid_until FROM creator_manager_overrides x
        JOIN permissions p ON p.id=x.permission_id WHERE x.manager_id=%s AND x.effect='allow' ORDER BY p.key""",
                    scheduler)
    assert overrides == [("creator.disputes.view_details", None, None, None, None),
                         ("creator.payments.view_amounts", None, None, None, None)]
    assert grant(demo, "scheduler", k.CREATOR_MONEY_AMOUNTS_VIEW) == scheduler
    assert grant(demo, "scheduler", k.CREATOR_DISPUTES_DETAILS_VIEW) == scheduler
    effective = {row[0] for row in sql(
        demo, "SELECT permission_key FROM v_creator_manager_permissions WHERE manager_id=%s", scheduler)}
    assert {"creator.payments.view_amounts", "creator.disputes.view_details"} <= effective
    assert "creator.earnings.view" not in effective

    entry = by_id(demo("PATCH", path, "cara", json={"sees_amounts": False, "sees_earnings": True,
                                                     "sees_disputes": None}))[str(scheduler)]
    assert (entry["sees_amounts"], entry["sees_earnings"], entry["sees_disputes"]) == (False, True, True)
    assert grant(demo, "scheduler", k.CREATOR_MONEY_AMOUNTS_VIEW) is None
    assert grant(demo, "scheduler", k.CREATOR_MONEY_EARNINGS_VIEW) == scheduler
    assert grant(demo, "scheduler", k.CREATOR_MONEY_PAYOUT_VIEW) is None  # creator-only data is never delegable
    assert sql(demo, """SELECT metadata->>'sees_amounts' FROM audit_log WHERE action='manager.updated'
        AND entity_id=%s ORDER BY id DESC LIMIT 1""", scheduler) == [("False",)]
    assert by_id(demo("GET", BASE + "/team", "cara"))[str(negotiator)]["sees_amounts"] is True  # others untouched

    demo("POST", BASE + f"/managers/{scheduler}/revoke", "cara")
    assert demo("PATCH", path, "cara", 409, json={"sees_amounts": True})["detail"] == "This manager was revoked"
    assert grant(demo, "scheduler", k.CREATOR_MONEY_EARNINGS_VIEW) is None


# ---------------------------------------------------------------- C3 payout account change
def test_payout_change_is_creator_only_verified_and_starts_a_cooling_off(demo):
    path = BASE + "/payout-account"
    body = {"bank_name": "HDFC Bank", "account_last4": "4821"}
    # A deal still in negotiation, drafted while the current account is usable.
    invite = demo("POST", ORG + "/invitations", "riya", 201, json={
        "creator_id": str(CARA), "target": "event", "campaign_id": str(sid("event:dinner")),
        "message": "Join us for a tasting"})
    demo("POST", BASE + f"/invitations/{invite['id']}/respond", "cara", json={"decision": "accepted"})
    deal = demo("POST", ORG + "/deals", "riya", 201, json={"invitation_id": invite["id"]})
    contracts = f"/deals/{deal['id']}/contracts"
    assert demo("POST", contracts, "riya", 201, json=TERMS)["payee_payout_account_id"] == str(sid("payout:cara"))

    max_proof = step_up(demo, "max", "payout_change", "creator", CARA)
    assert demo("POST", path, "max", 403, json={**body, "step_up_event_id": max_proof})["detail"] == (
        "Only the creator can do this")
    demo("POST", path, "dev", 404, json={**body, "step_up_event_id": step_up(demo, "dev", "payout_change",
                                                                              "creator", CARA)})
    assert demo("POST", path, "cara", 403, json=body)["detail"] == "A fresh verification for this action is required"
    for purpose, entity in (("contract_signature", CARA), ("payout_change", sid("creator:dev"))):
        demo("POST", path, "cara", 403, json={**body, "step_up_event_id": step_up(demo, "cara", purpose, "creator",
                                                                                   entity)})
    demo("POST", path, "cara", 403, json={**body, "step_up_event_id": max_proof})  # someone else's proof
    proof = step_up(demo, "cara", "payout_change", "creator", CARA)
    for bad in ({"account_last4": "48a1"}, {"account_last4": "48210"}, {"bank_name": "B" * 61}, {"bank_name": " "}):
        demo("POST", path, "cara", 422, json={**body, **bad, "step_up_event_id": proof})

    payout = demo("POST", path, "cara", 201, json={**body, "step_up_event_id": proof})["payout"]
    assert (payout["provider"], payout["account_mask"], payout["status"], payout["currency"]) == (
        "HDFC Bank", "****4821", "cooling_off", "INR")
    ahead = datetime.fromisoformat(payout["usable_from"]) - datetime.now(timezone.utc)
    assert abs(ahead - timedelta(hours=48)) < timedelta(minutes=5)
    demo("POST", path, "cara", 403, json={**body, "step_up_event_id": proof})  # single use

    accounts = sql(demo, """
        SELECT id, is_primary, status::text, holder_name, provider_ref, country, currency, created_by_user_id,
               step_up_event_id, usable_from - created_at
        FROM creator_payout_accounts WHERE creator_id=%s ORDER BY created_at""", CARA)
    assert [a[:3] for a in accounts] == [(sid("payout:cara"), False, "active"), (UUID(payout["id"]), True,
                                                                                 "cooling_off")]
    new = accounts[1]
    assert new[3] == "Cara Sharma" and new[4].startswith("demo_") and new[5:8] == ("IN", "INR", sid("user:cara"))
    assert new[8] == UUID(proof) and new[9] == timedelta(hours=48)
    assert sql(demo, """SELECT status::text, details->>'payout_account_id', details->>'previous_payout_account_id'
        FROM risk_alerts WHERE creator_id=%s AND alert_type='payout_change'""", CARA) == [
        ("open", payout["id"], str(sid("payout:cara")))]
    assert sql(demo, """SELECT recipient_user_id, context_party::text, entity_id FROM notifications
        WHERE creator_id=%s AND type='payout.changed'""", CARA) == [(sid("user:cara"), "creator", new[0])]
    assert sql(demo, """SELECT actor_user_id, actor_capacity::text, entity_id FROM audit_log
        WHERE action='payout.changed' AND on_behalf_of_creator_id=%s""", CARA) == [(sid("user:cara"), "self", new[0])]
    assert all(e["action"] != "payout.changed" for e in demo("GET", ORG + "/audit", "olivia")["entries"])
    assert "payout" not in demo("GET", BASE + "/team", "max")

    # The signed deal keeps its payee; a new version waits out the cooling-off.
    assert sql(demo, "SELECT payee_payout_account_id FROM deals WHERE id=%s", SUMMER) == [(sid("payout:cara"),)]
    version = demo("POST", contracts, "riya", 201, json=TERMS)
    assert version["version_no"] == 2 and version["payee_payout_account_id"] is None
    assert demo("POST", contracts + f"/{version['id']}/send", "riya", 409)["detail"] == (
        "The creator needs a usable primary payout account before the contract can be sent")


# ---------------------------------------------------------------- C4 access requests
def test_managers_ask_for_locked_items_and_only_the_creator_sees_every_request(demo):
    path = BASE + "/access-requests"
    with psycopg.connect(demo.url) as conn:
        assert seed_creator_admin.seeded(conn)
    tanvi = demo("GET", path, "scheduler")["requests"]
    assert [(r["item"], r["deal_id"], r["deal_title"], r["status"], r["requested_by_name"]) for r in tanvi] == [
        ("Contract terms", SUMMER, "Summer Cooler Reel deal", "pending", "Tanvi Rao")]
    assert tanvi[0]["decided_at"] is None and tanvi[0]["valid_until"] is None
    assert datetime.now(timezone.utc) - datetime.fromisoformat(tanvi[0]["created_at"]) > timedelta(hours=23)

    assert demo("POST", path, "cara", 409, json={"item": "Chat"})["detail"] == "You already have full access."
    demo("POST", path, "dev", 404, json={"item": "Chat"})
    demo("GET", path, "dev", 404)
    for deal in (sid("deal:street"), uuid4()):  # another creator's deal, and no deal at all
        demo("POST", path, "max", 404, json={"item": "Chat", "deal_id": str(deal)})
    for bad in ({"item": ""}, {"item": "x" * 241}, {"item": "Chat", "reason": "please"}):
        demo("POST", path, "max", 422, json=bad)

    asked = [("Payments", SUMMER), ("Deliverables", SUMMER), ("Chat", None), ("Contract terms", None),
             ("Find Work", None)]
    made = [demo("POST", path, "max", 201, json={"item": item, "deal_id": deal}) for item, deal in asked]
    assert made[0]["deal_title"] == "Summer Cooler Reel deal" and made[0]["requested_by_name"] == "Max Manager"
    assert (made[4]["deal_id"], made[4]["deal_title"], made[4]["status"]) == (None, None, "pending")
    assert demo("POST", path, "max", 409, json={"item": "Payments", "deal_id": SUMMER})["detail"] == (
        "You already asked for access to this.")
    demo("POST", path, "scheduler", 201, json={"item": "Payments", "deal_id": SUMMER})  # per requester
    stored = sql(demo, """
        SELECT r.reason, p.key, r.resource_type, r.resource_id::text, r.party::text, r.org_id
        FROM access_requests r LEFT JOIN permissions p ON p.id=r.permission_id
        WHERE r.requested_by_user_id=%s ORDER BY r.created_at""", sid("user:max"))
    assert stored == [
        ("Payments", "creator.payments.view_status", "deal", SUMMER, "creator", None),
        ("Deliverables", "creator.payments.view_status", "deal", SUMMER, "creator", None),
        ("Chat", "creator.chat.read", "workspace", None, "creator", None),
        ("Contract terms", "creator.contracts.view_terms", "workspace", None, "creator", None),
        ("Find Work", None, "workspace", None, "creator", None)]

    everything = demo("GET", path, "cara")["requests"]  # newest first
    assert len(everything) == 7 and everything[-1]["id"] == tanvi[0]["id"]
    assert [r["id"] for r in everything[1:6]] == [r["id"] for r in reversed(made)]
    assert [r["id"] for r in demo("GET", path, "max")["requests"]] == [r["id"] for r in reversed(made)]
    assert len(demo("GET", path, "scheduler")["requests"]) == 2
    assert demo("GET", path, "negotiator")["requests"] == []

    logged = sql(demo, """SELECT actor_capacity::text, creator_manager_id, on_behalf_of_creator_id, deal_id,
        metadata->>'item', metadata->>'deal_id' FROM audit_log WHERE action='access.requested' AND actor_user_id=%s
        ORDER BY id""", sid("user:max"))
    assert len(logged) == 5 and logged[0] == ("manager_on_behalf", sid("manager:cara:max"), CARA, None, "Payments",
                                              SUMMER)
    assert any(e["action"] == "access.requested" for e in demo("GET", BASE + "/activity", "max")["entries"])
    assert all(e["action"] != "access.requested" for e in demo("GET", ORG + "/audit", "olivia")["entries"])

    demo("POST", BASE + f"/managers/{sid('manager:cara:negotiator')}/revoke", "cara")
    demo("POST", path, "negotiator", 404, json={"item": "Chat"})
    demo("GET", path, "negotiator", 404)
