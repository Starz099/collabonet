"""What agencies see (Phase 11): four switches the creator controls, all off at first, and separate agency endpoints for
shared invites and deals. Chat and payout are never returned, whatever the switches say.
"""
import json

import psycopg

from db.seed import sid
from tests.test_agency_basics import CARA, TD, TD_BASE, accept, execute, propose
from tests.test_demo_workspace import demo, sql  # noqa: F401 - demo fixture and helpers

CARA_BASE = f"/creators/{CARA}"
DEAL, VERSION = sid("deal:summer"), sid("contract:summer:v1")
SWITCHES = ("share_opportunities", "share_deal_status", "share_deal_terms", "share_amounts")
FORBIDDEN_KEYS = {"thread_id", "payee_payout_account_id", "payout", "provider_ref", "holder_name", "account_mask",
                  "message", "pitch", "body", "decline_reason", "file_id", "files", "email"}


def represented(demo):
    """Talent Desk proposes Max, Cara accepts: the agency now has Cara on its list, every switch off."""
    request = propose(demo, CARA)
    return accept(demo, CARA, request["id"], template_key="negotiator")


def keys_in(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from keys_in(child)
    elif isinstance(value, list):
        for child in value:
            yield from keys_in(child)


def test_every_switch_starts_off_and_the_creator_alone_changes_them(demo):
    empty = demo("GET", CARA_BASE + "/agency-visibility", "cara")
    assert empty["representation_id"] is None and not any(s["enabled"] for s in empty["switches"])
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", 409, json={"share_deal_status": True})  # no agency yet

    rep = represented(demo)
    state = demo("GET", CARA_BASE + "/agency-visibility", "cara")
    assert state["representation_id"] == rep["id"] and state["agency_name"] == "Talent Desk"
    assert [s["key"] for s in state["switches"]] == list(SWITCHES) and not any(s["enabled"] for s in state["switches"])
    assert state["switches"][0]["never_includes"] == "Message text"  # wording is read from the database
    assert sql(demo, "SELECT share_opportunities, share_deal_status, share_deal_terms, share_amounts "
                     "FROM agency_representations WHERE id=%s", rep["id"]) == [(False, False, False, False)]

    demo("PUT", CARA_BASE + "/agency-visibility", "max", 403, json={"share_deal_status": True})  # her manager
    demo("PUT", CARA_BASE + "/agency-visibility", "dev", 404, json={"share_deal_status": True})
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", 422, json={"share_amounts": True})  # needs terms and status
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", 422, json={"unknown": True})
    on = demo("PUT", CARA_BASE + "/agency-visibility", "cara",
              json={"share_deal_status": True, "share_deal_terms": True, "share_amounts": True})
    assert all(s["enabled"] for s in on["switches"][1:]) and not on["switches"][0]["enabled"]
    off = demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={"share_deal_status": False})
    assert not any(s["enabled"] for s in off["switches"])  # turning the parent off turns the children off
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='representation.visibility_changed'") == [(2,)]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='agency.visibility_changed' AND org_id=%s",
               TD)[0][0] >= 1


def test_agency_endpoints_show_nothing_until_the_creator_shares(demo):
    represented(demo)
    for path in ("opportunities", "deals"):
        body = demo("GET", f"{TD_BASE}/talent/{CARA}/{path}", "max")
        assert body["shared"] is False and not any(body.get(key) for key in ("invites", "applications", "deals"))
        assert body["switches"] == {name: False for name in SWITCHES}


def test_status_terms_and_amounts_follow_their_own_switches(demo):
    represented(demo)
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={"share_deal_status": True})
    deals = demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")["deals"]
    summer = next(d for d in deals if d["id"] == str(DEAL))
    assert {"title", "status", "brand_name", "next_due_at", "final_due_at"} <= set(summer)
    assert "terms" not in summer and "amounts" not in summer
    assert summer["hidden"] == {"terms": "not_shared", "amounts": "not_shared"}

    demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={"share_deal_terms": True})
    summer = next(d for d in demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")["deals"] if d["id"] == str(DEAL))
    assert summer["terms"]["deliverables"] and "amounts" not in summer and summer["hidden"] == {"amounts": "not_shared"}

    demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={"share_amounts": True})
    summer = next(d for d in demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")["deals"] if d["id"] == str(DEAL))
    assert summer["hidden"] == {} and summer["amounts"]["milestones"] and summer["amounts"]["currency"]


    # Turning a switch off takes effect on the very next read.
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={"share_amounts": False})
    summer = next(d for d in demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")["deals"] if d["id"] == str(DEAL))
    assert "amounts" not in summer and "terms" in summer


def test_a_staffer_without_the_key_sees_less_than_the_switch_allows(demo):
    represented(demo)
    demo("PUT", CARA_BASE + "/agency-visibility", "cara",
         json={"share_deal_status": True, "share_deal_terms": True, "share_amounts": True})
    execute(demo, """DELETE FROM org_role_permissions WHERE permission_id IN
                     (SELECT id FROM permissions WHERE key IN ('org.talent.deals.view_amounts'))
                     AND role_id IN (SELECT id FROM org_roles WHERE org_id=%s)""", TD)
    deals = demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "scheduler")["deals"]
    assert deals and all("amounts" not in d for d in deals)
    assert {d["hidden"].get("amounts") for d in deals} == {"no_access"}


def test_a_confidential_contract_stays_hidden_from_an_agency_that_did_not_source_it(demo):
    represented(demo)
    demo("PUT", CARA_BASE + "/agency-visibility", "cara",
         json={"share_deal_status": True, "share_deal_terms": True, "share_amounts": True})
    with psycopg.connect(demo.url) as conn:  # signed versions are immutable: write around the triggers, as the other tests do
        conn.execute("SET session_replication_role = replica")
        conn.execute("UPDATE contract_versions SET is_confidential=true WHERE id=%s", (VERSION,))
    summer = next(d for d in demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")["deals"] if d["id"] == str(DEAL))
    assert summer["confidential"] is True and "terms" not in summer and "amounts" not in summer
    assert summer["hidden"] == {"terms": "confidential", "amounts": "confidential"}
    told = demo("GET", CARA_BASE + "/agency-visibility", "cara")["confidential_deals"]
    assert [d["id"] for d in told] == [str(DEAL)]  # the creator is told why


def test_chat_and_payout_are_never_returned(demo):
    represented(demo)
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={name: True for name in SWITCHES})
    payout = sql(demo, "SELECT provider_ref, account_mask FROM creator_payout_accounts WHERE creator_id=%s",
                 CARA)[0]
    text = sql(demo, "SELECT body FROM chat_messages WHERE thread_id=%s AND body IS NOT NULL",
               sid("thread:cara")) + sql(demo, "SELECT message FROM invitations WHERE creator_id=%s AND message IS NOT NULL",
                                         CARA)
    assert text
    for path in ("opportunities", "deals"):
        body = demo("GET", f"{TD_BASE}/talent/{CARA}/{path}", "max")
        dump = json.dumps(body, default=str)
        assert not FORBIDDEN_KEYS & set(keys_in(body)), FORBIDDEN_KEYS & set(keys_in(body))
        for secret in (*payout, *(row[0] for row in text)):
            if secret:
                assert secret not in dump
    shared = demo("GET", f"{TD_BASE}/talent/{CARA}/opportunities", "max")
    assert shared["invites"] and all("message" not in invite for invite in shared["invites"])


def test_only_the_representing_agency_with_the_key_can_read(demo):
    demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max", 404)  # not represented yet
    represented(demo)
    demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")
    demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "cara", 404)
    demo("GET", f"/organizations/{sid('org')}/talent/{CARA}/deals", "olivia", 404)  # a brand
    demo("GET", f"{TD_BASE}/talent/{sid('creator:dev')}/deals", "max", 404)  # Dev has no agency
    other = demo("POST", "/demo/workspaces", None, 201, json={"key": "ivy", "kind": "agency", "name": "Ivy Agency"})
    demo("GET", f"/organizations/{other['workspace_id']}/talent/{CARA}/deals", "ivy", 404)


def test_ending_the_representation_switches_everything_off_at_once(demo):
    rep = represented(demo)
    demo("PUT", CARA_BASE + "/agency-visibility", "cara", json={name: True for name in SWITCHES})
    demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max")
    from tests.test_demo_workspace import step_up
    demo("POST", f"/representations/{rep['id']}/end", "cara",
         json={"step_up_event_id": step_up(demo, "cara", "role_change", "creator", CARA)})
    demo("GET", f"{TD_BASE}/talent/{CARA}/deals", "max", 404)
    demo("GET", f"{TD_BASE}/talent/{CARA}/opportunities", "max", 404)
    with psycopg.connect(demo.url) as conn:
        assert conn.execute("SELECT count(*) FROM agency_representations WHERE creator_id=%s AND status='active'",
                            (CARA,)).fetchone()[0] == 0



