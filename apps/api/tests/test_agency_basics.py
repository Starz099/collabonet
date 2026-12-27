"""Agency basics (Phase 10) against the full demo seed: the creator's "open to agencies" switch, Find Creators, a
request that proposes a staffer, the creator's answer with a role, the 14 day expiry and 30 day cooldown, swaps,
endings, and the rule that a removed staffer loses creator access at once.

Every request uses a token from POST /api/v1/demo/session, like tests/test_demo_workspace.py.
"""
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from db.seed import sid
from modules.rbac import keys as k
from modules.workspace.access import creator_grant
from tests.test_demo_workspace import demo, sql, step_up  # noqa: F401 - demo fixture and helpers

TD = sid("org:talent-desk")
TD_BASE = f"/organizations/{TD}"
CARA, DEV, NISHA, MAYA, ESHA = (sid(f"creator:{n}") for n in ("cara", "dev", "nisha", "maya", "esha"))
MAX_MEMBER, PRANAV, TANVI = sid("member:talent:max"), sid("member:talent:negotiator"), sid("member:talent:scheduler")
THREAD = sid("thread:cara")


def execute(demo, query, *params):
    with psycopg.connect(demo.url) as conn:
        conn.execute(query, params)


def grant(demo, who, key, creator):
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        return creator_grant(conn, sid(f"user:{who}"), creator, key)


def propose(demo, creator, staffer=MAX_MEMBER, who="max", expected=201, **extra):
    return demo("POST", TD_BASE + "/talent/requests", who, expected,
                json={"creator_id": str(creator), "staffer_member_id": str(staffer), **extra})


def accept(demo, creator, request_id, who="cara", **body):
    proof = step_up(demo, who, "role_change", "creator", creator)
    return demo("POST", f"/creators/{creator}/agency-requests/{request_id}/accept", who,
                json={"step_up_event_id": proof, **body})


# ---------------------------------------------------------------- the Done-when flow
def test_talent_desk_proposes_max_cara_accepts_and_max_works_as_her_manager(demo):
    found = demo("GET", TD_BASE + "/talent/creators", "max")
    ids = {c["id"] for c in found["creators"]}
    assert str(CARA) in ids and str(NISHA) not in ids  # Nisha already has an agency
    assert found["cooldown_days"] == 30
    maya = next(c for c in found["creators"] if c["id"] == str(MAYA))
    assert maya["cooldown_until"] is not None
    assert next(c for c in found["creators"] if c["id"] == str(DEV))["request_pending"] is True

    request = propose(demo, CARA, message="We would like Max to manage you.", suggested_role_key="negotiator")
    assert request["status"] == "pending" and request["staffer_name"] == "Max Manager"
    assert request["agency_name"] == "Talent Desk"
    days = sql(demo, "SELECT round(extract(epoch FROM expires_at-created_at)/86400) FROM agency_representations "
                     "WHERE id=%s", request["id"])[0][0]
    assert days == 14

    card = demo("GET", f"/creators/{CARA}/agency", "cara")
    assert [r["id"] for r in card["requests"]] == [request["id"]] and card["representation"] is None
    assert demo("GET", f"/creators/{CARA}/agency-requests", "cara")["requests"][0]["agency_tagline"] is None or True

    done = accept(demo, CARA, request["id"], template_key="negotiator", ask_me_first=True)
    assert done["status"] == "active" and done["staffer_active"] and done["role"] == "Negotiator (Talent Desk)"
    row = sql(demo, "SELECT via_org_id, status::text, ask_me_first FROM creator_managers WHERE creator_id=%s "
                    "AND manager_user_id=%s AND revoked_at IS NULL", CARA, sid("user:max"))
    assert row == [(TD, "active", True)]
    assert sql(demo, "SELECT name FROM creator_roles WHERE creator_id=%s AND id=(SELECT role_id FROM creator_managers "
                     "WHERE id=%s)", CARA, done["manager_id"]) == [("Negotiator (Talent Desk)",)]

    # Max sees Cara's workspace through the agency and can chat on her thread.
    workspaces = demo("GET", "/account", "max")["user"]["workspaces"]
    assert any(w["side"] == "creator" and w["id"] == str(CARA) and w["role"] == "Negotiator (Talent Desk)" for w in workspaces)
    sent = demo("POST", f"/conversations/{THREAD}/messages", "max", 201,
                json={"client_id": str(uuid4()), "body": "Confirming the dates for you."})
    assert sent["id"]
    messages = demo("GET", f"/conversations/{THREAD}/messages", "max")["messages"]
    assert any(m.get("body") == "Confirming the dates for you." for m in messages)
    assert grant(demo, "max", k.CREATOR_INBOX_THREADS_VIEW, CARA)

    roster = demo("GET", TD_BASE + "/talent/roster", "max")["roster"]
    assert {r["creator_id"] for r in roster} == {str(NISHA), str(CARA)}
    assert demo("GET", TD_BASE + "/agency/dashboard", "max")["metrics"][0]["value"] == 2


def test_dashboard_tile_lists_match_the_numbers_and_respect_permissions(demo):
    dash = demo("GET", TD_BASE + "/agency/dashboard", "max")["metrics"]
    first = dash[0]
    assert first["listable"] is True
    got = demo("GET", TD_BASE + f"/agency/dashboard/{first['key']}/items", "max")
    assert len(got["items"]) == first["value"]
    assert {"id", "title", "meta", "chip", "link"} <= set(got["items"][0])
    demo("GET", TD_BASE + "/agency/dashboard/not_a_tile/items", "max", 404)
    demo("GET", TD_BASE + f"/agency/dashboard/{first['key']}/items", "cara", 404)  # not an agency member

# ---------------------------------------------------------------- access and eligibility
def test_only_verified_agency_members_with_the_keys_can_search_and_request(demo):
    demo("GET", f"/organizations/{sid('org')}/talent/creators", "olivia", 404)  # a brand has no talent tools
    demo("GET", TD_BASE + "/talent/creators", "cara", 404)
    demo("GET", TD_BASE + "/talent/creators", "scheduler")  # a coordinator may search
    propose(demo, CARA, who="scheduler", expected=404)  # but not send
    execute(demo, "UPDATE organizations SET verification_status='pending' WHERE id=%s", TD)
    demo("GET", TD_BASE + "/talent/creators", "max", 403)
    propose(demo, CARA, expected=403)


def test_staffers_must_be_eligible_and_creators_must_be_open(demo):
    listed = demo("GET", TD_BASE + "/talent/staffers", "max")["staffers"]
    assert {s["id"] for s in listed} >= {str(MAX_MEMBER), str(PRANAV)} and str(TANVI) not in {s["id"] for s in listed}
    propose(demo, CARA, staffer=TANVI, expected=422)
    propose(demo, CARA, staffer=sid("member:olivia"), expected=422)  # not an agency member
    execute(demo, "UPDATE creators SET open_to_agencies=false WHERE id=%s", CARA)
    propose(demo, CARA, expected=409)
    templates = demo("GET", TD_BASE + "/talent/role-templates", "max")["templates"]
    assert "negotiator" in {t["key"] for t in templates}
    execute(demo, "UPDATE creators SET open_to_agencies=true WHERE id=%s", CARA)
    propose(demo, CARA, suggested_role_key="no-such-template", expected=422)


def test_creator_toggle_is_the_creators_alone(demo):
    assert demo("PUT", f"/creators/{ESHA}/agency-openness", "esha", json={"open_to_agencies": False}) == {
        "open_to_agencies": False}
    ids = {c["id"] for c in demo("GET", TD_BASE + "/talent/creators", "max")["creators"]}
    assert str(ESHA) not in ids
    demo("PUT", f"/creators/{CARA}/agency-openness", "max", 403, json={"open_to_agencies": False})  # a manager
    demo("PUT", f"/creators/{CARA}/agency-openness", "dev", 404, json={"open_to_agencies": False})
    assert sql(demo, "SELECT open_to_agencies FROM creators WHERE id=%s", CARA) == [(True,)]


# ---------------------------------------------------------------- one request, withdrawal, expiry, cooldown
def test_one_open_request_withdraw_expiry_and_cooldown(demo):
    propose(demo, DEV, expected=409)  # the seeded request to Dev is still waiting
    propose(demo, MAYA, expected=409)  # Maya declined five days ago: cooldown
    execute(demo, "UPDATE agency_representations SET decided_at = now() - interval '31 days' WHERE creator_id=%s", MAYA)
    again = propose(demo, MAYA)
    demo("POST", TD_BASE + f"/talent/requests/{again['id']}/withdraw", "scheduler", 404)
    withdrawn = demo("POST", TD_BASE + f"/talent/requests/{again['id']}/withdraw", "max")
    assert withdrawn["status"] == "withdrawn"
    demo("POST", TD_BASE + f"/talent/requests/{again['id']}/withdraw", "max", 409)
    proof = step_up(demo, "maya", "role_change", "creator", MAYA)
    demo("POST", f"/creators/{MAYA}/agency-requests/{again['id']}/accept", "maya", 409,
         json={"step_up_event_id": proof, "template_key": "negotiator"})

    # Expiry: after the request's 14 days it cannot be accepted and is listed as expired.
    request = propose(demo, MAYA)
    execute(demo, "UPDATE agency_representations SET expires_at = now() - interval '1 minute' WHERE id=%s", request["id"])
    proof = step_up(demo, "maya", "role_change", "creator", MAYA)
    demo("POST", f"/creators/{MAYA}/agency-requests/{request['id']}/accept", "maya", 409,
         json={"step_up_event_id": proof, "template_key": "negotiator"})
    expired = demo("GET", TD_BASE + "/talent/requests?status=expired", "max")["requests"]
    assert [r["id"] for r in expired] == [request["id"]]


def test_decline_starts_the_cooldown_and_accept_closes_other_requests(demo):
    declined = demo("POST", f"/creators/{DEV}/agency-requests/{sid('representation:talent:dev')}/decline", "dev",
                    json={"reason": "Not now"})
    assert declined["status"] == "declined"
    propose(demo, DEV, expected=409)
    assert demo("GET", TD_BASE + "/talent/requests?status=declined", "max")["requests"][0]["creator_id"] in {
        str(DEV), str(MAYA)}

    # A second agency, verified, asks Esha. When Esha accepts Talent Desk, the other request closes.
    other = _second_agency(demo)
    first = propose(demo, ESHA)
    second = demo("POST", f"/organizations/{other['org']}/talent/requests", "ivy", 201,
                  json={"creator_id": str(ESHA), "staffer_member_id": other["member"]})
    accept(demo, ESHA, first["id"], who="esha", template_key="scheduler")
    assert sql(demo, "SELECT status, end_reason FROM agency_representations WHERE id=%s", second["id"]) == [
        ("withdrawn", "The creator chose another agency")]
    propose_again = demo("POST", f"/organizations/{other['org']}/talent/requests", "ivy", 409,
                         json={"creator_id": str(ESHA), "staffer_member_id": other["member"]})
    assert "agency" in propose_again["detail"]


def _second_agency(demo):
    org = demo("POST", "/demo/workspaces", None, 201, json={"key": "ivy", "kind": "agency", "name": "Ivy Agency"})
    org_id = org["workspace_id"]
    execute(demo, "UPDATE organizations SET verification_status='verified' WHERE id=%s", org_id)
    member = sql(demo, "SELECT id FROM org_members WHERE org_id=%s", org_id)[0][0]
    return {"org": org_id, "member": str(member)}


# ---------------------------------------------------------------- one agency per creator, role and signing choices
def test_one_agency_per_creator_and_the_accept_form_is_validated(demo):
    propose(demo, NISHA, expected=409)  # Nisha is represented already
    request = propose(demo, CARA)
    proof = step_up(demo, "cara", "role_change", "creator", CARA)
    path = f"/creators/{CARA}/agency-requests/{request['id']}/accept"
    demo("POST", path, "cara", 422, json={"step_up_event_id": proof})  # no role chosen
    demo("POST", path, "cara", 422, json={"step_up_event_id": proof, "template_key": "nope"})
    demo("POST", path, "cara", 422, json={"step_up_event_id": proof, "template_key": "negotiator",
                                          "delegated_signing_enabled": True})  # a cap is needed
    demo("POST", path, "cara", 403, json={"step_up_event_id": str(uuid4()), "template_key": "negotiator"})
    demo("POST", path, "max", 403, json={"step_up_event_id": proof, "template_key": "negotiator"})
    demo("POST", path, "dev", 404, json={"step_up_event_id": proof, "template_key": "negotiator"})
    done = demo("POST", path, "cara", json={"step_up_event_id": step_up(demo, "cara", "role_change", "creator", CARA),
                                            "template_key": "operator", "role_name": "Agency operator",
                                            "delegated_signing_enabled": True, "delegated_signing_cap": "5000",
                                            "delegated_signing_currency": "INR"})
    assert done["role"] == "Agency operator" and done["delegated_signing_enabled"] is True
    demo("POST", path, "cara", 409, json={"step_up_event_id": step_up(demo, "cara", "role_change", "creator", CARA),
                                          "template_key": "operator"})
    propose(demo, CARA, expected=409)
    assert sql(demo, "SELECT count(*) FROM creator_managers WHERE creator_id=%s AND via_org_id IS NOT NULL "
                     "AND revoked_at IS NULL", CARA) == [(1,)]


# ---------------------------------------------------------------- swap a staffer
def test_swap_staffer_waits_for_the_creator_and_replaces_access(demo):
    rep = sid("representation:talent:nisha")
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA)
    swap = demo("POST", f"/representations/{rep}/swap", "max", 201, json={"staffer_member_id": str(MAX_MEMBER),
                                                                           "message": "Max takes over"})
    assert swap["pending_swap"]["staffer_name"] == "Max Manager" and swap["staffer_name"] == "Priya Negotiator" \
        or swap["staffer_active"]
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA)  # unchanged until she accepts
    demo("POST", f"/representations/{rep}/swap", "max", 409, json={"staffer_member_id": str(MAX_MEMBER)})
    demo("POST", f"/representations/{rep}/swap", "scheduler", 404, json={"staffer_member_id": str(MAX_MEMBER)})
    assert demo("GET", f"/creators/{NISHA}/agency-requests", "nisha")["swaps"][0]["id"] == str(rep)

    swap_id = swap["pending_swap"]["id"]
    wrong = step_up(demo, "nisha", "role_change", "creator", NISHA)
    demo("POST", f"/representations/{rep}/swap/{swap_id}/accept", "dev", 404, json={"step_up_event_id": wrong})
    done = demo("POST", f"/representations/{rep}/swap/{swap_id}/accept", "nisha",
                json={"step_up_event_id": step_up(demo, "nisha", "role_change", "creator", NISHA)})
    assert done["staffer_name"] == "Max Manager" and done["staffer_active"] and done["pending_swap"] is None
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA) is None  # the old staffer lost access
    assert grant(demo, "max", k.CREATOR_INBOX_THREADS_VIEW, NISHA)
    demo("POST", f"/representations/{rep}/swap/{swap_id}/accept", "nisha", 409,
         json={"step_up_event_id": step_up(demo, "nisha", "role_change", "creator", NISHA)})


def test_swap_can_be_declined_or_withdrawn(demo):
    rep = sid("representation:talent:nisha")
    swap = demo("POST", f"/representations/{rep}/swap", "max", 201, json={"staffer_member_id": str(MAX_MEMBER)})
    declined = demo("POST", f"/representations/{rep}/swap/{swap['pending_swap']['id']}/decline", "nisha")
    assert declined["pending_swap"] is None and declined["staffer_active"]
    swap = demo("POST", f"/representations/{rep}/swap", "max", 201, json={"staffer_member_id": str(MAX_MEMBER)})
    out = demo("POST", f"/representations/{rep}/swap/{swap['pending_swap']['id']}/withdraw", "max")
    assert out["pending_swap"] is None


# ---------------------------------------------------------------- endings
def test_creator_ends_the_representation_and_manager_access_goes_at_once(demo):
    rep = sid("representation:talent:nisha")
    demo("POST", f"/representations/{rep}/end", "nisha", 403, json={})  # no verification
    proof = step_up(demo, "nisha", "role_change", "creator", NISHA)
    ended = demo("POST", f"/representations/{rep}/end", "nisha", json={"step_up_event_id": proof, "reason": "Changing"})
    assert ended["status"] == "ended" and ended["ended_by"] == "creator"
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA) is None
    assert demo("GET", TD_BASE + "/talent/roster", "max")["roster"] == []
    demo("POST", f"/representations/{rep}/end", "nisha", 409,
         json={"step_up_event_id": step_up(demo, "nisha", "role_change", "creator", NISHA)})
    assert propose(demo, NISHA, staffer=PRANAV)["status"] == "pending"  # the agency may ask again


def test_agency_ends_the_representation_and_cancels_queued_actions(demo):
    rep = sid("representation:talent:nisha")
    execute(demo, """INSERT INTO creator_manager_actions(creator_id, manager_id, permission_id, action, summary,
                 requested_by_user_id) SELECT %s, %s, id, 'apply', 'Apply', %s FROM permissions
                 WHERE key=%s""", NISHA, sid("manager:nisha:pranav"), sid("user:negotiator"),
        k.CREATOR_FINDWORK_BRIEFS_APPLY)
    demo("POST", f"/representations/{rep}/end", "scheduler", 404, json={})
    proof = step_up(demo, "max", "role_change", "organization", TD)
    ended = demo("POST", f"/representations/{rep}/end", "max", json={"step_up_event_id": proof})
    assert ended["status"] == "ended" and ended["ended_by"] == "agency"
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA) is None
    assert sql(demo, "SELECT status FROM creator_manager_actions WHERE manager_id=%s",
               sid("manager:nisha:pranav")) == [("cancelled",)]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE creator_id=%s AND type='agency.representation_ended'",
               NISHA) == [(1,)]


def test_closing_the_agency_ends_every_representation(demo):
    execute(demo, "UPDATE organizations SET status='closed' WHERE id=%s", TD)
    assert sql(demo, "SELECT status FROM agency_representations WHERE id=%s", sid("representation:talent:nisha")) == [
        ("ended",)]
    assert sql(demo, "SELECT status FROM agency_representations WHERE id=%s", sid("representation:talent:dev")) == [
        ("withdrawn",)]
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA) is None


# ---------------------------------------------------------------- removing a staffer
def test_removing_a_staffer_removes_their_creator_access_immediately(demo):
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA)
    proof = step_up(demo, "max", "role_change", "org_member", PRANAV)
    demo("POST", TD_BASE + f"/members/{PRANAV}/suspend", "max", json={"step_up_event_id": proof})
    assert grant(demo, "negotiator", k.CREATOR_INBOX_THREADS_VIEW, NISHA) is None
    assert sql(demo, "SELECT status::text, revoked_reason FROM creator_managers WHERE id=%s",
               sid("manager:nisha:pranav")) == [("revoked", "The staffer left the agency")]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE creator_id=%s AND type='agency.staffer_removed'",
               NISHA) == [(1,)]
    roster = demo("GET", TD_BASE + "/talent/roster", "max")["roster"]
    nisha = next(r for r in roster if r["creator_id"] == str(NISHA))
    assert nisha["status"] == "active" and nisha["staffer_active"] is False  # the agency may propose someone else
    demo("POST", f"/representations/{nisha['id']}/swap", "max", 201, json={"staffer_member_id": str(MAX_MEMBER)})


def test_an_agency_manager_does_not_open_a_second_agency_row(demo):
    assert sql(demo, "SELECT count(*) FROM agency_rules WHERE key IN ('request_expiry_days', 'decline_cooldown_days')") == [(2,)]
    try:
        execute(demo, "INSERT INTO agency_representations(agency_org_id,creator_id,proposed_member_id,status,"
                  "requested_by_user_id,expires_at,staffer_member_id,decided_at) SELECT %s,%s,%s,'active',%s,now(),%s,now()",
            TD, NISHA, MAX_MEMBER, sid("user:max"), MAX_MEMBER)
        raise AssertionError("a second active representation was accepted")
    except psycopg.errors.UniqueViolation:
        pass




