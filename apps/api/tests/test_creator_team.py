"""Creator team (Phase 6) against the full demo seed: roles from templates, manager invites accepted by an
existing persona, overrides with expiry, access request decisions, the "acting as" context, the Ask me first
queue and activity on behalf of the creator.

Every request uses a token from POST /api/v1/demo/session, like tests/test_demo_workspace.py.
"""
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from db import seed_creator_team
from db.seed import sid
from modules.rbac import keys as k
from modules.workspace.access import creator_grant
from tests.test_demo_workspace import demo, sql  # noqa: F401 - demo fixture and helpers

CARA, FARHAN = sid("creator:cara"), sid("creator:farhan")
BASE, FARHAN_BASE = f"/creators/{CARA}", f"/creators/{FARHAN}"
SUMMER, WINTER = str(sid("deal:summer")), str(sid("brief:winter"))
MAX, SCHEDULER = sid("manager:cara:max"), sid("manager:cara:scheduler")


def soon(**delta):
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


def grant(demo, who, key, creator=CARA, deal=None):
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        found = creator_grant(conn, sid(f"user:{who}"), creator, key, deal_id=deal)
    return found["manager_id"] if found else None


def name_of(demo, creator):
    return sql(demo, "SELECT display_name FROM creators WHERE id=%s", creator)[0][0]


# ---------------------------------------------------------------- roles from templates and the builder catalog
def test_creator_builds_roles_from_templates_with_a_catalog_from_the_database(demo):
    catalog = demo("GET", BASE + "/roles/catalog", "cara")
    keys = [p["key"] for m in catalog["modules"] for p in m["permissions"]]
    delegable = {row[0] for row in sql(demo, """SELECT key FROM permissions WHERE side='creator' AND module IS NOT NULL
        AND is_delegable AND NOT owner_only""")}
    assert set(keys) == delegable and "creator.money.payout.change" not in keys
    apply = next(p for m in catalog["modules"] for p in m["permissions"] if p["key"] == k.CREATOR_FINDWORK_BRIEFS_APPLY)
    assert (apply["label"], apply["binding"], apply["risk"]) == ("Apply with pitch and quote", True, 2)
    assert {t["key"] for t in catalog["templates"]} >= {"scheduler", "negotiator", "operator"}
    demo("GET", BASE + "/roles/catalog", "max", 403)
    demo("GET", BASE + "/roles/catalog", "dev", 404)

    template = next(t for t in demo("GET", "/role-templates?kind=creator", "cara")["templates"]
                    if t["key"] == "negotiator")
    role = demo("POST", BASE + "/roles", "cara", 201, json={"name": "Deal helper", "template_key": "negotiator"})
    assert role["permissions"] == [p["key"] for p in template["permissions"]] or set(role["permissions"]) == {
        p["key"] for p in template["permissions"]}
    assert {"key", "label", "module"} <= set(role["permission_details"][0])
    for bad in ({"name": "X"}, {"name": "X", "template_key": "negotiator", "permissions": ["creator.calendar.entries.view"]},
                {"name": "X", "template_key": "nope"}):
        demo("POST", BASE + "/roles", "cara", 422, json=bad)
    demo("POST", BASE + "/roles", "max", 403, json={"name": "Mine", "template_key": "scheduler"})
    assert sql(demo, "SELECT metadata->>'template_key' FROM audit_log WHERE action='creator_role.created' AND entity_id=%s",
               role["id"]) == [("negotiator",)]
    assert "preset" not in json.dumps(demo("GET", BASE + "/team", "cara"))
    assert "preset" not in json.dumps(demo("GET", BASE + "/roles", "cara"))


# ---------------------------------------------------------------- the Done-when flow
def test_invited_persona_accepts_and_works_and_binding_actions_wait_for_the_creator(demo):
    cara_name = name_of(demo, CARA)
    role = demo("POST", BASE + "/roles", "cara", 201, json={"name": "Deal helper", "template_key": "negotiator"})
    assert demo("GET", "/account", "dev")["user"]["pending_manager_invites"] == 0
    team = demo("POST", BASE + "/managers", "cara", 201, json={
        "email": "dev@creators.example", "role_id": role["id"], "access_ends_at": soon(days=30)})
    entry = next(m for m in team["managers"] if m["invited_email"] == "dev@creators.example")
    assert entry["status"] == "invited" and entry["access_ends_at"] is not None
    demo("POST", BASE + "/managers", "cara", 422, json={"email": "x@y.example", "role_id": role["id"],
                                                        "access_ends_at": soon(days=-1)})
    demo("POST", BASE + "/managers", "cara", 422, json={"email": "x@y.example", "role_id": role["id"],
                                                        "delegated_signing_enabled": True})

    # The invited persona finds the invite from their own account; nobody else can see or take it.
    assert demo("GET", "/account", "dev")["user"]["pending_manager_invites"] == 1
    invites = demo("GET", "/me/manager-invites", "dev")["invites"]
    assert [(i["id"], i["creator_name"], i["role"]) for i in invites] == [(entry["id"], cara_name, "Deal helper")]
    assert any(p["label"] == "Apply with pitch and quote" for p in invites[0]["permissions"])
    assert all(i["id"] != entry["id"] for i in demo("GET", "/me/manager-invites", "esha")["invites"])
    demo("POST", f"/me/manager-invites/{entry['id']}/accept", "esha", 404)
    demo("POST", f"/me/manager-invites/{uuid4()}/accept", "dev", 404)
    accepted = demo("POST", f"/me/manager-invites/{entry['id']}/accept", "dev")
    assert (accepted["status"], accepted["creator_id"]) == ("active", str(CARA))
    demo("POST", f"/me/manager-invites/{entry['id']}/accept", "dev", 409)  # no longer an open invite
    manager = entry["id"]
    assert sql(demo, """SELECT manager_user_id, accepted_at IS NOT NULL, verified_at IS NOT NULL FROM creator_managers
        WHERE id=%s""", manager) == [(sid("user:dev"), True, True)]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='manager.accepted' AND recipient_user_id=%s",
               sid("user:cara")) == [(1,)]
    assert any(w["side"] == "creator" and w["id"] == str(CARA) and w["role"] == "Deal helper"
               for w in demo("GET", "/account", "dev")["user"]["workspaces"])

    # Inside the role: allowed actions work, a key outside the role is refused.
    task = demo("POST", BASE + "/calendar", "dev", 201, json={"title": "Call Lumen", "starts_at": soon(days=2)})
    assert task["title"] == "Call Lumen"
    demo("POST", BASE + f"/events/{sid('event:launch')}/join", "dev", 404)
    demo("POST", BASE + "/roles", "dev", 403, json={"name": "Mine", "template_key": "scheduler"})

    # Ask me first: the binding action is queued (202), not done.
    demo("PATCH", BASE + f"/managers/{manager}", "cara", json={"ask_me_first": True})
    body = {"brief_id": WINTER, "pitch": "Winter citrus, tasted honestly.", "proposed_rate": "15000"}
    queued = demo("POST", BASE + "/applications", "dev", 202, json=body)
    assert queued["queued"] is True and cara_name in queued["message"]
    assert demo("POST", BASE + "/applications", "dev", 202, json=body)["action_id"] == queued["action_id"]
    assert sql(demo, "SELECT count(*) FROM applications WHERE creator_id=%s AND brief_id=%s", CARA, WINTER) == [(0,)]
    mine = demo("GET", BASE + "/manager-actions", "dev")["actions"]
    assert [(a["id"], a["status"], a["permission_key"], a["label"]) for a in mine] == [
        (queued["action_id"], "pending", k.CREATOR_FINDWORK_BRIEFS_APPLY, "Apply with pitch and quote")]
    assert mine[0]["payload"]["body"] == body and mine[0]["summary"].startswith("Dev Patel wants to: ")
    # The creator sees what they approve: the brief, its brand and the terms typed, never raw ids.
    brief = sql(demo, "SELECT b.title, o.name FROM briefs b JOIN organizations o ON o.id=b.org_id WHERE b.id=%s",
                WINTER)[0]
    summary = mine[0]["summary"]
    assert f"{brief[1]}: {brief[0]}" in summary and "Proposed rate: 15000" in summary and WINTER not in summary
    assert queued["action_id"] in [a["id"] for a in demo("GET", BASE + "/manager-actions", "cara")["actions"]]
    assert all(a["id"] != queued["action_id"] for a in demo("GET", BASE + "/manager-actions", "max")["actions"])
    context = demo("GET", BASE + "/manager-context", "dev")
    assert (context["acting_as"], context["ask_me_first"], context["pending_actions"], context["role"]["name"]) == (
        cara_name, True, 1, "Deal helper")
    assert demo("POST", BASE + f"/manager-actions/{queued['action_id']}/approve", "dev", 403)["detail"] == (
        "Only the creator can do this")

    # The creator approves and the action really happens, as the manager.
    done = demo("POST", BASE + f"/manager-actions/{queued['action_id']}/approve", "cara")
    assert done["status"] == "approved" and done["decided_by_name"] == "Cara Sharma" and done["result"]["id"]
    assert sql(demo, """SELECT id::text, submitted_by_user_id, submitted_via_manager_id::text, pitch FROM applications
        WHERE creator_id=%s AND brief_id=%s""", CARA, WINTER) == [
        (done["result"]["id"], sid("user:dev"), manager, body["pitch"])]
    demo("POST", BASE + f"/manager-actions/{queued['action_id']}/approve", "cara", 409)
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='manager_action.approved' AND recipient_user_id=%s",
               sid("user:dev")) == [(1,)]

    # Activity: the creator sees it on behalf of herself, filterable by manager; the manager sees only their own.
    label = f"Dev Patel, on behalf of {cara_name}"
    entries = demo("GET", BASE + "/activity", "cara")["entries"]
    submitted = next(e for e in entries if e["action"] == "application.submitted" and e["manager_id"] == manager)
    assert submitted["label"] == label and submitted["by_manager"] is True
    assert any(e["manager_id"] == str(MAX) for e in entries)  # every manager's actions
    filtered = demo("GET", BASE + f"/activity?manager_id={manager}", "cara")["entries"]
    assert filtered and all(e["manager_id"] == manager for e in filtered)
    assert {"manager.accepted", "manager_action.queued", "application.submitted"} <= {e["action"] for e in filtered}
    own = demo("GET", BASE + f"/activity?manager_id={MAX}", "dev")["entries"]
    assert own and all(e["manager_id"] == manager and e["label"] == label for e in own)


def test_managers_with_activity_all_view_see_every_manager(demo):
    with psycopg.connect(demo.url) as conn:
        conn.execute("""INSERT INTO creator_role_permissions(role_id,permission_id)
            SELECT role_id,(SELECT id FROM permissions WHERE key='creator.activity.all.view')
            FROM creator_managers WHERE id=%s ON CONFLICT DO NOTHING""", (MAX,))
    entries = demo("GET", BASE + "/activity", "max")["entries"]
    assert {e["manager_id"] for e in entries if e["manager_id"]} > {str(MAX)}
    filtered = demo("GET", BASE + f"/activity?manager_id={SCHEDULER}", "max")["entries"]
    assert filtered and all(e["manager_id"] == str(SCHEDULER) for e in filtered)
    assert all(e["manager_id"] == str(SCHEDULER) for e in demo("GET", BASE + "/activity", "scheduler")["entries"])


def test_queue_cancel_reject_expiry_and_a_role_change_before_approval(demo):
    demo("PATCH", BASE + f"/managers/{MAX}", "cara", json={"ask_me_first": True})
    body = {"brief_id": WINTER, "pitch": "A winter tasting."}
    first = demo("POST", BASE + "/applications", "max", 202, json=body)["action_id"]
    demo("POST", BASE + f"/manager-actions/{first}/cancel", "cara", 404)  # only the manager who asked
    demo("POST", BASE + f"/manager-actions/{first}/cancel", "scheduler", 404)
    assert demo("POST", BASE + f"/manager-actions/{first}/cancel", "max")["status"] == "cancelled"
    demo("POST", BASE + f"/manager-actions/{first}/approve", "cara", 409)

    second = demo("POST", BASE + "/applications", "max", 202, json=body)["action_id"]
    assert second != first
    demo("POST", BASE + f"/manager-actions/{second}/reject", "max", 403, json={"note": "no"})
    rejected = demo("POST", BASE + f"/manager-actions/{second}/reject", "cara", json={"note": "Not this brief."})
    assert (rejected["status"], rejected["decision_note"]) == ("rejected", "Not this brief.")

    third = demo("POST", BASE + "/applications", "max", 202, json=body)["action_id"]
    sql_update = "UPDATE creator_manager_actions SET expires_at=now()-interval '1 second' WHERE id=%s"
    with psycopg.connect(demo.url) as conn:
        conn.execute(sql_update, (third,))
    assert next(a for a in demo("GET", BASE + "/manager-actions", "max")["actions"] if a["id"] == third)[
        "status"] == "expired"
    assert demo("POST", BASE + f"/manager-actions/{third}/approve", "cara", 409)["detail"] == "This request expired."

    # Changing the role applies at once: a queued action the manager can no longer take fails on approval.
    fourth = demo("POST", BASE + "/applications", "max", 202, json=body)["action_id"]
    demo("PATCH", BASE + f"/managers/{MAX}", "cara", json={"role_id": str(sid("creator-role:cara:scheduler"))})
    failed = demo("POST", BASE + f"/manager-actions/{fourth}/approve", "cara")
    assert (failed["status"], failed["result"]) == ("failed", {"detail": "The manager no longer has permission for this."})
    assert sql(demo, "SELECT count(*) FROM applications WHERE creator_id=%s AND brief_id=%s", CARA, WINTER) == [(0,)]
    statuses = {a["id"]: a["status"] for a in demo("GET", BASE + "/manager-actions", "cara")["actions"]}
    assert [statuses[a] for a in (first, second, third, fourth)] == ["cancelled", "rejected", "expired", "failed"]
    assert {row[0] for row in sql(demo, """SELECT action FROM audit_log WHERE entity_type='creator_manager_action'
        AND on_behalf_of_creator_id=%s""", CARA)} == {"manager_action.queued", "manager_action.cancelled",
                                                      "manager_action.rejected", "manager_action.failed"}


def test_a_failed_replay_rolls_back_and_is_recorded(demo):
    demo("PATCH", BASE + f"/managers/{MAX}", "cara", json={"ask_me_first": True})
    action = demo("POST", BASE + "/applications", "max", 202, json={"brief_id": WINTER, "pitch": "Hi"})["action_id"]
    mine = demo("POST", BASE + "/applications", "cara", 201, json={"brief_id": WINTER, "pitch": "My own pitch"})
    failed = demo("POST", BASE + f"/manager-actions/{action}/approve", "cara")
    assert (failed["status"], failed["result"]["detail"]) == ("failed", "You already applied to this brief")
    assert sql(demo, "SELECT id::text FROM applications WHERE creator_id=%s AND brief_id=%s", CARA, WINTER) == [
        (mine["id"],)]


def test_seeded_queue_action_replays_for_farhan(demo):
    with psycopg.connect(demo.url) as conn:
        assert seed_creator_team.seeded(conn)
    actions = demo("GET", FARHAN_BASE + "/manager-actions", "farhan")["actions"]
    assert [(a["manager_name"], a["status"]) for a in actions] == [("Nisha Kapoor", "pending")]
    assert demo("GET", FARHAN_BASE + "/manager-context", "nisha")["pending_actions"] == 1
    assert demo("GET", FARHAN_BASE + "/manager-actions", "arjun")["actions"] == []
    done = demo("POST", FARHAN_BASE + f"/manager-actions/{actions[0]['id']}/approve", "farhan")
    assert done["status"] == "approved"
    assert sql(demo, "SELECT submitted_by_user_id FROM applications WHERE creator_id=%s AND brief_id=%s",
               FARHAN, WINTER) == [(sid("user:nisha"),)]
    team = {m["name"] or m["invited_email"]: m for m in demo("GET", FARHAN_BASE + "/team", "farhan")["managers"]}
    assert {"Arjun Bose", "Nisha Kapoor", "esha@creators.example"} <= set(team)
    assert team["Nisha Kapoor"]["ask_me_first"] is True and team["Arjun Bose"]["role"] == "Deal Desk"
    requests = demo("GET", FARHAN_BASE + "/access-requests", "farhan")["requests"]
    assert [(r["permission_key"], r["requested_by_name"], r["status"]) for r in requests] == [
        ("creator.money.status.view", "Arjun Bose", "pending")]
    overrides = demo("GET", FARHAN_BASE + f"/managers/{sid('manager:farhan:arjun')}/overrides", "farhan")["overrides"]
    assert [(o["key"], o["deal_id"], o["active"]) for o in overrides] == [
        ("creator.deliverables.list.view", str(sid("deal:street")), True)]
    assert overrides[0]["valid_until"] is not None
    # Deal Desk lacks creator.team.list.view, yet a manager can always read their own entry, never others'.
    mine = demo("GET", FARHAN_BASE + "/team", "arjun")
    assert [m["name"] for m in mine["managers"]] == ["Arjun Bose"] and "payout" not in mine

# ---------------------------------------------------------------- invites: decline and the persona's account
def test_existing_persona_declines_a_seeded_invite(demo):
    assert demo("GET", "/account", "esha")["user"]["pending_manager_invites"] == 1
    invite = demo("GET", "/me/manager-invites", "esha")["invites"][0]
    assert (invite["creator_name"], invite["role"]) == (name_of(demo, FARHAN), "Deal Desk")
    declined = demo("POST", f"/me/manager-invites/{invite['id']}/decline", "esha")
    assert declined["status"] == "revoked"
    assert sql(demo, "SELECT revoked_reason FROM creator_managers WHERE id=%s", invite["id"]) == [("declined",)]
    assert demo("GET", "/me/manager-invites", "esha")["invites"] == []
    demo("POST", f"/me/manager-invites/{invite['id']}/accept", "esha", 409)

    # An expired invite is not offered and cannot be accepted.
    team = demo("POST", BASE + "/managers", "cara", 201, json={"email": "esha@creators.example",
                                                               "role_id": str(sid("creator-role:cara:scheduler"))})
    fresh = next(m for m in team["managers"] if m["invited_email"] == "esha@creators.example")
    assert [i["id"] for i in demo("GET", "/me/manager-invites", "esha")["invites"]] == [fresh["id"]]
    with psycopg.connect(demo.url) as conn:
        conn.execute("UPDATE creator_managers SET invite_expires_at=now()-interval '1 minute' WHERE id=%s",
                     (fresh["id"],))
    assert demo("GET", "/me/manager-invites", "esha")["invites"] == []
    assert demo("POST", f"/me/manager-invites/{fresh['id']}/accept", "esha", 409)["detail"] == (
        "This invite has expired. Ask the creator to send a new one.")


# ---------------------------------------------------------------- overrides and the access end date
def test_overrides_per_deal_with_expiry_and_history(demo):
    path = BASE + f"/managers/{SCHEDULER}/overrides"
    terms = k.CREATOR_CONTRACTS_TERMS_VIEW
    assert grant(demo, "scheduler", terms, deal=SUMMER) is None
    body = {"key": terms, "effect": "allow", "deal_id": SUMMER, "valid_until": soon(days=1)}
    demo("POST", path, "max", 403, json=body)
    demo("POST", path, "dev", 404, json=body)
    demo("GET", path, "max", 403)
    demo("POST", BASE + f"/managers/{uuid4()}/overrides", "cara", 404, json=body)
    demo("POST", path, "cara", 404, json={**body, "deal_id": str(sid("deal:street"))})
    for bad in ({"key": "creator.money.payout.change"}, {"key": "creator.payments.view_amounts"},
                {"valid_until": soon(days=-1)}, {"effect": "maybe"}, {"scope": "own"}):
        demo("POST", path, "cara", 422, json={**body, **bad})
    added = demo("POST", path, "cara", 201, json=body)
    assert (added["key"], added["label"], added["deal_title"], added["granted_by_name"], added["active"]) == (
        terms, "Clauses and dates", "Summer Cooler Reel deal", "Cara Sharma", True)
    demo("POST", path, "cara", 409, json=body)
    assert grant(demo, "scheduler", terms, deal=SUMMER) == SCHEDULER
    assert grant(demo, "scheduler", terms) is None  # only that deal
    with psycopg.connect(demo.url) as conn:
        conn.execute("UPDATE creator_manager_overrides SET valid_until=now()-interval '1 second' WHERE id=%s",
                     (added["id"],))
    assert grant(demo, "scheduler", terms, deal=SUMMER) is None
    assert demo("GET", path, "cara")["overrides"] == []

    # A deny override beats the role; removing it keeps the row with revoked_at.
    deny = demo("POST", BASE + f"/managers/{MAX}/overrides", "cara", 201,
                json={"key": k.CREATOR_CALENDAR_ENTRIES_CREATE, "effect": "deny"})
    demo("POST", BASE + "/calendar", "max", 404, json={"title": "Shoot", "starts_at": soon(days=1)})
    removed = demo("DELETE", BASE + f"/managers/{MAX}/overrides/{deny['id']}", "cara")
    assert removed["revoked_at"] is not None and removed["active"] is False
    demo("DELETE", BASE + f"/managers/{MAX}/overrides/{deny['id']}", "cara", 404)
    demo("POST", BASE + "/calendar", "max", 201, json={"title": "Shoot", "starts_at": soon(days=1)})
    history = demo("GET", BASE + f"/managers/{MAX}/overrides?include_ended=true", "cara")["overrides"]
    assert deny["id"] in [o["id"] for o in history]
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action IN ('manager.override_added','manager.override_removed')"
               " AND on_behalf_of_creator_id=%s", CARA) == [(3,)]


def test_toggles_keep_history_and_access_ends_on_the_end_date(demo):
    path = BASE + f"/managers/{SCHEDULER}"
    demo("PATCH", path, "cara", json={"sees_amounts": True})
    demo("PATCH", path, "cara", json={"sees_amounts": False})
    assert sql(demo, """SELECT count(*), count(revoked_at) FROM creator_manager_overrides x JOIN permissions p
        ON p.id=x.permission_id WHERE x.manager_id=%s AND p.key='creator.payments.view_amounts'""", SCHEDULER) == [(1, 1)]

    demo("PATCH", path, "cara", 422, json={"access_ends_at": soon(days=-1)})
    team = demo("PATCH", path, "cara", json={"access_ends_at": soon(days=3)})
    assert next(m for m in team["managers"] if m["id"] == str(SCHEDULER))["access_ends_at"] is not None
    assert demo("GET", BASE + "/manager-context", "scheduler")["access_ends_at"] is not None
    with psycopg.connect(demo.url) as conn:
        conn.execute("UPDATE creator_managers SET access_ends_at=now()-interval '1 second' WHERE id=%s", (SCHEDULER,))
    demo("GET", BASE + "/team", "scheduler", 404)
    demo("GET", BASE + "/manager-context", "scheduler", 404)
    demo("PATCH", path, "cara", json={"access_ends_at": None})
    demo("GET", BASE + "/team", "scheduler")


# ---------------------------------------------------------------- access request decisions
def test_creator_approves_and_denies_access_requests(demo):
    request = demo("GET", BASE + "/access-requests", "scheduler")["requests"][0]
    path = BASE + f"/access-requests/{request['id']}/decision"
    demo("POST", path, "max", 403, json={"decision": "approved", "valid_until": soon(days=7)})
    demo("POST", path, "dev", 404, json={"decision": "approved", "valid_until": soon(days=7)})
    demo("POST", BASE + f"/access-requests/{uuid4()}/decision", "cara", 404, json={"decision": "denied"})
    for bad in ({"decision": "approved"}, {"decision": "approved", "valid_until": soon(days=-1)},
                {"decision": "approved", "valid_until": soon(days=91)}, {"decision": "maybe"},
                {"decision": "denied", "valid_until": soon(days=1)}):
        demo("POST", path, "cara", 422, json=bad)
    approved = demo("POST", path, "cara", json={"decision": "approved", "valid_until": soon(days=7), "note": "Fine"})
    assert (approved["status"], approved["decided_by_name"]) == ("approved", "Cara Sharma")
    assert approved["valid_until"] is not None
    assert sql(demo, """SELECT p.key, x.effect::text, x.deal_id::text, x.granted_by_user_id, x.valid_until > now()
        FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id WHERE x.manager_id=%s
        AND x.revoked_at IS NULL AND p.module IS NOT NULL""", SCHEDULER) == [
        (k.CREATOR_CONTRACTS_TERMS_VIEW, "allow", SUMMER, sid("user:cara"), True)]
    assert grant(demo, "scheduler", k.CREATOR_CONTRACTS_TERMS_VIEW, deal=SUMMER) == SCHEDULER
    assert demo("POST", path, "cara", 409, json={"decision": "denied"})["detail"] == "This request was already answered."
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='access.approved' AND recipient_user_id=%s",
               sid("user:scheduler")) == [(1,)]

    asked = demo("POST", BASE + "/access-requests", "max", 201, json={"permission_key": k.CREATOR_MONEY_AMOUNTS_VIEW})
    denied = demo("POST", BASE + f"/access-requests/{asked['id']}/decision", "cara", json={"decision": "denied"})
    assert (denied["status"], denied["valid_until"]) == ("denied", None)
    assert grant(demo, "max", k.CREATOR_MONEY_AMOUNTS_VIEW) is None
    assert sql(demo, "SELECT metadata->>'note' FROM audit_log WHERE action='access.approved' AND entity_id=%s",
               request["id"]) == [("Fine",)]


# ---------------------------------------------------------------- "acting as" context and locked items
def test_manager_context_shows_the_role_and_locked_items(demo):
    owner = demo("GET", BASE + "/manager-context", "cara")
    assert (owner["owner"], owner["locked"], owner["manager_id"], owner["acting_as"]) == (
        True, [], None, name_of(demo, CARA))
    context = demo("GET", BASE + "/manager-context", "scheduler")
    assert (context["owner"], context["manager_id"], context["role"]["name"]) == (False, str(SCHEDULER), "Scheduler")
    locked = {item["key"]: item for item in context["locked"]}
    assert locked[k.CREATOR_CONTRACTS_TERMS_VIEW]["label"] == "Clauses and dates"
    assert locked[k.CREATOR_CONTRACTS_TERMS_VIEW]["requested"] is True  # the seeded request
    assert locked[k.CREATOR_MONEY_AMOUNTS_VIEW]["module"] == "money"
    assert k.CREATOR_MONEY_PAYOUT_CHANGE not in locked and not set(locked) & set(context["allowed"])
    assert k.CREATOR_CALENDAR_ENTRIES_VIEW in context["allowed"]
    demo("GET", BASE + "/manager-context", "dev", 404)


# ---------------------------------------------------------------- review fixes: invite takeover and activity leaks
def test_a_staff_contact_email_cannot_take_over_a_manager_invite(demo):
    # Esha's seeded invite to Farhan. A Lumen admin creates a staff account with Esha's email as contact.
    from tests.test_staff_branches import create_staff
    create_staff(demo, "olivia", username="fake.esha", contact_email="esha@creators.example")
    assert demo("GET", "/me/manager-invites", "fake.esha")["invites"] == []
    assert demo("GET", "/account", "fake.esha")["user"]["pending_manager_invites"] == 0
    invite = demo("GET", "/me/manager-invites", "esha")["invites"][0]
    demo("POST", f"/me/manager-invites/{invite['id']}/accept", "fake.esha", 404)
    assert demo("POST", f"/me/manager-invites/{invite['id']}/accept", "esha")["status"] == "active"


def test_creator_activity_never_returns_raw_audit_metadata(demo):
    demo("POST", BASE + "/calendar", "max", 201, json={"title": "Plan", "starts_at": soon(days=1)})
    entries = demo("GET", BASE + "/activity", "cara")["entries"]
    assert entries and all(set(e["metadata"]) <= {"label"} for e in entries)
    assert not any("account_mask" in json.dumps(e) or "to_member_id" in json.dumps(e) for e in entries)
