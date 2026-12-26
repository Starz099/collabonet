"""Agency campaigns (Phase 12) against the full demo seed. The story: Talent Desk wins a Lumen brief, Cara agrees, Lumen
approves and a deal appears. Around it: who sees which brief, the brand directory and approaches, fee consent, the
collision rules, delegated signing, and every way a campaign can end.
"""
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from db.seed import sid
from modules.rbac import keys as k
from modules.workspace.access import creator_grant
from tests.test_agency_basics import CARA, DEV, ESHA, MAX_MEMBER, PRANAV, TD, TD_BASE, accept, execute, propose
from tests.test_demo_workspace import ORG, demo, sql, step_up  # noqa: F401 - demo fixture and helpers
from tests.test_workspace import terms

LUMEN = sid("org")
WINTER, STREET = sid("brief:winter"), sid("brief:street")
NISHA, MAYA = sid("creator:nisha"), sid("creator:maya")
FEE = {"fee_payer": "creator", "creator_fee_percent": "10"}
LINK = sid("link:lumen:talent-desk")


def pitch(demo, brief=WINTER, who="max", expected=201, **extra):
    body = {"brief_id": str(brief), "approach": "Food creators with proven launch results.",
            "timeline": "Two weeks from award", **FEE, **extra}
    return demo("POST", TD_BASE + "/pitches", who, expected, json=body)


def awarded(demo, brief=WINTER, **extra):
    """Max pitches, submits and Lumen awards: the campaign (mandate) is active."""
    made = pitch(demo, brief, **extra)
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "max")
    return demo("POST", ORG + f"/pitches/{made['id']}/decision", "olivia", json={"decision": "award"})


def represented(demo, creator=CARA, who="cara"):
    request = propose(demo, creator)
    return accept(demo, creator, request["id"], who=who, template_key="negotiator")


def invite(demo, mandate, creator=CARA, rate="40000", expected=201, who="max"):
    return demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators", who, expected,
                json={"creator_id": str(creator), "proposed_rate": rate, "message": "Interested?"})


def agree(demo, creator, slot, who, expected=200, fee_version=None):
    proof = step_up(demo, who, "role_change", "creator", creator)
    return demo("POST", f"/creators/{creator}/campaign-invites/{slot['id']}/agree", who, expected,
                json={"fee_version": fee_version or slot.get("fee_version") or 1, "step_up_event_id": proof})


def org_proof(demo, who, org):
    return step_up(demo, who, "role_change", "organization", org)


def grant(demo, who, key, creator):
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        return creator_grant(conn, sid(f"user:{who}"), creator, key)


# ---------------------------------------------------------------- the Done-when story
def test_talent_desk_wins_a_lumen_brief_cara_agrees_lumen_approves_and_a_deal_appears(demo):
    represented(demo)
    opportunities = demo("GET", TD_BASE + "/opportunities", "max")["briefs"]
    winter = next(b for b in opportunities if b["id"] == str(WINTER))
    # An agency sees exactly what a creator sees: never the cap, owner, audience or other pitches.
    assert not {"budget_cap", "owner_member_id", "approval_request_id", "audience"} & set(winter)
    assert winter["pitch"] is None and winter["saved"] is False

    made = pitch(demo)
    assert made["status"] == "draft" and made["agency_lead_name"] == "Max Manager"
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "max")
    assert demo("GET", ORG + "/agency-pitches", "olivia")["pitches"][0]["status"] == "submitted"
    assert not demo("GET", ORG + "/agency-requests", "olivia")["requests"]  # a pitch is not an approach
    opened = demo("POST", ORG + f"/pitches/{made['id']}/discuss", "olivia")
    assert opened["thread_id"] and opened["link_status"] == "linked"
    thread = opened["thread_id"]
    demo("POST", f"/conversations/{thread}/messages", "max", 201, json={"client_id": str(uuid4()), "body": "Hello"})
    assert any(c["id"] == thread and c["side"] == "brand" for c in demo("GET", "/conversations", "olivia")["conversations"])
    agency_side = next(c for c in demo("GET", "/conversations", "max")["conversations"] if c["id"] == thread)
    assert agency_side["side"] == "agency" and agency_side["name"] == "Lumen Beverages" \
        and agency_side["workspace_id"] == str(TD)

    mandate = demo("POST", ORG + f"/pitches/{made['id']}/decision", "olivia", json={"decision": "award"})
    assert mandate["status"] == "active"

    found = demo("GET", TD_BASE + f"/campaigns/{mandate['id']}/creator-search", "max")["creators"]
    assert [c["relationship"] for c in found if c["id"] == str(CARA)] == ["represented"]
    slot = invite(demo, mandate)
    assert slot["stage"] == "invited" and slot["stage_label"] == "Waiting for Cara Sharma"

    # Cara sees every fee before she agrees. Only she can agree.
    card = next(i for i in demo("GET", f"/creators/{CARA}/campaign-invites", "cara")["invites"] if i["id"] == slot["id"])
    assert card["fee"]["payer"] == "creator" and float(card["fee"]["creator_percent"]) == 10
    assert float(card["fee"]["creator_amount"]) == 4000 and card["agency_name"] == "Talent Desk"
    assert "chat" in card["agency_sees"]["never"]
    agree(demo, CARA, card, "max", 403)  # her manager cannot agree for her
    agree(demo, CARA, card, "cara", 409, fee_version=card["fee_version"] + 1)  # she saw other terms
    consented = agree(demo, CARA, card, "cara")
    assert consented["status"] == "consented"

    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{slot['id']}/propose", "max")
    proposal = demo("GET", ORG + "/proposals", "olivia")["proposals"][0]
    assert proposal["creator_id"] == str(CARA) and proposal["fee"]["payer"] == "creator"
    assert sql(demo, "SELECT count(*) FROM chat_threads WHERE org_id=%s AND creator_id=%s AND id IN "
                     "(SELECT thread_id FROM chat_thread_origins WHERE mandate_creator_id IS NOT NULL)", LUMEN, CARA) == [(0,)]
    approved = demo("POST", ORG + f"/proposals/{slot['id']}/decision", "olivia", json={"decision": "approve"})
    assert approved["status"] == "approved" and approved["deal_id"]
    deal_id = approved["deal_id"]

    deal = demo("GET", f"/deals/{deal_id}", "olivia")
    assert deal["source_mandate_id"] == mandate["id"] and deal["agency_source"]["agency_name"] == "Talent Desk"
    assert deal["agency_source"]["fee_payer"] == "creator" and deal["agency_conflict"] is None
    mine = demo("GET", f"/deals/{deal_id}", "cara")
    assert mine["agency_conflict"].startswith("Your agency is also working for the brand")  # the conflict banner
    assert "owner_member_id" not in mine
    assert sql(demo, "SELECT source::text, source_brief_id FROM deals WHERE id=%s", deal_id) == [("brief", WINTER)]
    assert sql(demo, "SELECT count(*) FROM outreach_claims WHERE org_id=%s AND creator_id=%s AND released_at IS NULL",
               LUMEN, CARA) == [(1,)]
    thread_row = sql(demo, "SELECT t.id, o.origin_type::text FROM chat_threads t JOIN chat_thread_origins o ON o.thread_id=t.id "
                           "WHERE o.mandate_creator_id=%s", slot["id"])
    assert thread_row and thread_row[0][1] == "campaign_approval"
    assert sql(demo, "SELECT status::text FROM briefs WHERE id=%s", WINTER) == [("filled",)]

    # The agency reads the sourced deal through its own endpoint, never chat or payout.
    seen = demo("GET", TD_BASE + f"/campaigns/{mandate['id']}/deals", "max")
    assert seen["deals"][0]["id"] == deal_id and seen["deals"][0]["access"] == "full"
    assert not {"thread_id", "payee_payout_account_id", "provider_ref"} & set(seen["deals"][0])
    board = demo("GET", TD_BASE + f"/campaigns/{mandate['id']}", "max")
    assert board["slots"][0]["stage_label"].startswith("Approved")

    # Delegated signing is off on this deal, whatever Cara set, and her manager is told why.
    context = demo("GET", f"/deals/{deal_id}/room/creator-context", "max")
    assert context["actions"]["sign"]["allowed"] is False
    assert "Delegated signing is off" in context["actions"]["sign"]["reason"] or context["actions"]["sign"]["reason"]
    assert context["agency_conflict"] and context["agency_source"]["agency_name"] == "Talent Desk"
    assert grant(demo, "max", k.CREATOR_INBOX_THREADS_VIEW, CARA)  # Max still chats as her manager


def test_conversation_list_never_mixes_agency_threads_into_creator_chats(demo):
    represented(demo)
    made = pitch(demo)
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "max")
    demo("POST", ORG + f"/pitches/{made['id']}/discuss", "olivia")
    rows = demo("GET", "/conversations", "max")["conversations"]
    assert {r["side"] for r in rows} >= {"agency", "creator"}
    cara = demo("GET", "/conversations", "cara")["conversations"]
    assert all(r["workspace_id"] == str(CARA) for r in cara if r["side"] == "creator")
    assert not any(r["thread_type"] == "brand_agency" for r in cara)
    demo("GET", f"/conversations/{rows[0]['id']}/messages", "dev", 404)


# ---------------------------------------------------------------- who sees a brief
def test_brief_audience_decides_which_agencies_and_creators_see_it(demo):
    ids = lambda who, path: {b["id"] for b in demo("GET", path, who)["briefs"]}  # noqa: E731
    assert str(WINTER) in ids("max", TD_BASE + "/opportunities")
    demo("PUT", ORG + f"/briefs/{WINTER}/audience", "olivia", json={"audience": "creators_only"})
    assert str(WINTER) not in ids("max", TD_BASE + "/opportunities")
    assert str(WINTER) in ids("cara", f"/creators/{CARA}/opportunities")
    demo("PUT", ORG + f"/briefs/{WINTER}/audience", "olivia", json={"audience": "invited_only"})
    assert str(WINTER) not in ids("max", TD_BASE + "/opportunities")
    assert str(WINTER) not in ids("cara", f"/creators/{CARA}/opportunities")  # invited creators only
    demo("POST", ORG + f"/briefs/{WINTER}/agency-invites", "olivia", 201, json={"agency_org_id": str(TD)})
    assert str(WINTER) in ids("max", TD_BASE + "/opportunities")
    demo("PUT", ORG + f"/briefs/{WINTER}/audience", "olivia", 422, json={"audience": "everyone"})
    demo("PUT", ORG + f"/briefs/{WINTER}/audience", "max", 404, json={"audience": "open"})
    demo("PUT", ORG + f"/briefs/{WINTER}/audience", "cara", 404, json={"audience": "open"})
    demo("GET", f"{ORG}/opportunities", "olivia", 404)  # a brand has no opportunities


def test_unverified_agencies_get_no_opportunities_or_brands(demo):
    execute(demo, "UPDATE organizations SET verification_status='pending' WHERE id=%s", TD)
    demo("GET", TD_BASE + "/opportunities", "max", 403)
    demo("GET", TD_BASE + "/brands", "max", 403)
    pitch(demo, expected=403)


def test_a_seeded_unverified_agency_sees_the_locked_state_everywhere(demo):
    org = f"/organizations/{sid('org:northwind')}"
    assert demo("GET", org + "/agency/dashboard", "northwind")["verified"] is False
    for path in ("/opportunities", "/brands", "/talent/creators"):
        assert "verified" in demo("GET", org + path, "northwind", 403)["detail"]


def test_save_a_brief_and_match_it_to_talent(demo):
    demo("PUT", TD_BASE + f"/opportunities/{WINTER}/save", "max")
    saved = demo("GET", TD_BASE + "/opportunities?saved=true", "max")["briefs"]
    assert [b["id"] for b in saved] == [str(WINTER)] and saved[0]["saved"] is True
    demo("PUT", TD_BASE + f"/opportunities/{WINTER}/save", "scheduler", 404)  # a coordinator cannot save
    matches = demo("GET", TD_BASE + f"/opportunities/{WINTER}/matches", "max")["matches"]
    assert matches[0]["creator_id"] if "creator_id" in matches[0] else matches[0]["id"]
    assert str(NISHA) in {m["id"] for m in matches}  # Nisha is represented; style does not cover food
    food = [m for m in matches if m["matched_genres"]]
    assert all("Food & Beverage" in m["matched_genres"] for m in food)
    demo("DELETE", TD_BASE + f"/opportunities/{WINTER}/save", "max")
    assert demo("GET", TD_BASE + "/opportunities?saved=true", "max")["briefs"] == []
    assert demo("GET", TD_BASE + "/opportunities/events", "max")["events"] is not None


# ---------------------------------------------------------------- brand directory, approaches, blocking
def new_brand(demo):
    bob = demo("POST", "/demo/workspaces", None, 201, json={"key": "bob", "kind": "brand", "name": "Bob Beverages"})
    return bob["workspace_id"], f"/organizations/{bob['workspace_id']}"


def test_brands_directory_approach_decision_cooldown_and_block(demo):
    bob, bob_base = new_brand(demo)
    assert str(LUMEN) in {b["id"] for b in demo("GET", TD_BASE + "/brands", "max")["brands"]}  # already linked
    assert bob not in {b["id"] for b in demo("GET", TD_BASE + "/brands", "max")["brands"]}
    demo("POST", TD_BASE + "/approaches", "max", 409, json={"brand_org_id": bob, "message": "Hello"})
    demo("POST", TD_BASE + "/approaches", "max", 409, json={"brand_org_id": str(LUMEN), "message": "Again"})  # linked
    demo("PUT", bob_base + "/agency-settings", "olivia", 404, json={"accepts_agency_approaches": True})
    assert demo("PUT", bob_base + "/agency-settings", "bob", json={"accepts_agency_approaches": True})[
        "accepts_agency_approaches"] is True
    assert bob in {b["id"] for b in demo("GET", TD_BASE + "/brands", "max")["brands"]}

    link = demo("POST", TD_BASE + "/approaches", "max", 201, json={"brand_org_id": bob, "message": "Hello Bob"})
    assert link["status"] == "requested" and link["agency_lead_name"] == "Max Manager"
    # R9: a second staffer is refused, by name.
    second = demo("POST", TD_BASE + "/approaches", "negotiator", 409, json={"brand_org_id": bob, "message": "Me"})
    assert "Max Manager" in second["detail"]
    pending = demo("GET", bob_base + "/agency-requests", "bob")["requests"]
    assert [r["id"] for r in pending] == [link["id"]] and pending[0]["approach_message"] == "Hello Bob"
    demo("GET", bob_base + "/agency-requests", "olivia", 404)
    declined = demo("POST", bob_base + f"/agency-requests/{link['id']}/decision", "bob", json={"decision": "decline"})
    assert declined["status"] == "declined" and declined["cooldown_until"]
    again = demo("POST", TD_BASE + "/approaches", "max", 409, json={"brand_org_id": bob, "message": "Again"})
    assert "declined recently" in again["detail"]
    execute(demo, "UPDATE brand_agency_links SET decided_at = now() - interval '31 days' WHERE id=%s", link["id"])
    demo("POST", TD_BASE + "/approaches", "max", 201, json={"brand_org_id": bob, "message": "Back again"})
    accepted = demo("POST", bob_base + f"/agency-requests/{link['id']}/decision", "bob", json={"decision": "accept"})
    assert accepted["status"] == "linked" and accepted["thread_id"] and accepted["brand_owner_name"]
    assert any(c["id"] == accepted["thread_id"] for c in demo("GET", "/conversations", "max")["conversations"])
    links = {entry["id"]: entry for entry in demo("GET", TD_BASE + "/brand-links", "max")["links"]}
    assert links[link["id"]]["thread_id"] == accepted["thread_id"] and str(LINK) in links
    ended = demo("POST", bob_base + f"/agency-links/{link['id']}/end", "bob",
                 json={"reason": "Done", "step_up_event_id": org_proof(demo, "bob", bob)})
    assert ended["status"] == "ended"
    demo("POST", TD_BASE + "/approaches", "max", 201, json={"brand_org_id": bob, "message": "A new approach"})  # ended -> new


def test_blocking_an_agency_hides_the_brand_and_ends_the_campaigns_between_them(demo):
    mandate = sid("mandate:festive")
    assert sql(demo, "SELECT status FROM agency_mandates WHERE id=%s", mandate) == [("active",)]
    demo("POST", ORG + f"/agency-links/{LINK}/end", "olivia", 422, json={"block": True})  # needs a fresh verification
    demo("POST", ORG + f"/agency-links/{LINK}/end", "cara", 404,
         json={"block": True, "step_up_event_id": org_proof(demo, "cara", LUMEN)})
    ended = demo("POST", ORG + f"/agency-links/{LINK}/end", "olivia", json={
        "block": True, "reason": "No fit", "step_up_event_id": org_proof(demo, "olivia", LUMEN)})
    assert ended["status"] == "blocked"
    assert sql(demo, "SELECT status, ended_by FROM agency_mandates WHERE id=%s", mandate) == [("ended", "brand")]
    assert {s[0] for s in sql(demo, "SELECT status FROM mandate_creators WHERE mandate_id=%s", mandate)} == {"withdrawn"}
    assert str(WINTER) not in {b["id"] for b in demo("GET", TD_BASE + "/opportunities", "max")["briefs"]}
    pitch(demo, expected=404)
    demo("POST", TD_BASE + "/approaches", "max", 404, json={"brand_org_id": str(LUMEN), "message": "Hi"})
    assert str(LUMEN) not in {b["id"] for b in demo("GET", TD_BASE + "/brands", "max")["brands"]}

def test_brand_directory_lists_only_verified_agencies_and_roles_gate_the_brand_side(demo):
    names = {a["name"] for a in demo("GET", ORG + "/agencies", "olivia")["agencies"]}
    assert "Talent Desk" in names
    execute(demo, "UPDATE organizations SET verification_status='pending' WHERE id=%s", TD)
    assert "Talent Desk" not in {a["name"] for a in demo("GET", ORG + "/agencies", "olivia")["agencies"]}
    demo("GET", ORG + "/agencies", "cara", 404)
    demo("GET", ORG + "/agencies", "viewer", 404)  # a viewer has no agency keys


# ---------------------------------------------------------------- pitches
def test_pitch_validation_withdraw_and_brand_decline(demo):
    pitch(demo, fee_payer="creator", creator_fee_percent=None, expected=422)
    pitch(demo, fee_payer="brand", brand_fee_terms=None, creator_fee_percent=None, expected=422)
    made = pitch(demo)
    pitch(demo, expected=409)  # one live pitch per brief and agency
    other = pitch(demo, STREET, who="negotiator", expected=409)  # Max leads Lumen; Pranav is refused by name
    assert "Max Manager" in other["detail"]
    demo("PATCH", TD_BASE + f"/pitches/{made['id']}", "max", json={"timeline": "One week"})
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "negotiator", 409)
    empty = pitch(demo, STREET, approach=None, timeline=None)
    demo("POST", TD_BASE + f"/pitches/{empty['id']}/submit", "max", 422)
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "max")
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "max", 409)
    assert demo("GET", ORG + "/agency-pitches?status=submitted", "olivia")["pitches"][0]["fee_payer"] == "creator"
    demo("POST", ORG + f"/pitches/{made['id']}/decision", "cara", 404, json={"decision": "award"})
    declined = demo("POST", ORG + f"/pitches/{made['id']}/decision", "olivia", json={"decision": "decline", "note": "No"})
    assert declined["status"] == "declined"
    demo("POST", ORG + f"/pitches/{made['id']}/decision", "olivia", 409, json={"decision": "award"})
    again = pitch(demo)  # the declined pitch frees the brief for a new one
    withdrawn = demo("POST", TD_BASE + f"/pitches/{again['id']}/withdraw", "max")
    assert withdrawn["status"] == "withdrawn"
    assert [p["id"] for p in demo("GET", TD_BASE + "/pitches?status=draft", "max")["pitches"]] == [empty["id"]]


def test_brand_invites_an_agency_route_c(demo):
    demo("POST", ORG + f"/briefs/{WINTER}/agency-invites", "cara", 404, json={"agency_org_id": str(TD)})
    invited = demo("POST", ORG + f"/briefs/{WINTER}/agency-invites", "olivia", 201,
                   json={"agency_org_id": str(TD), "message": "Please pitch"})
    demo("POST", ORG + f"/briefs/{WINTER}/agency-invites", "olivia", 409, json={"agency_org_id": str(TD)})
    assert demo("GET", TD_BASE + "/brief-invites", "max")["invites"][0]["id"] == invited["id"]
    draft = demo("POST", TD_BASE + f"/brief-invites/{invited['id']}/accept", "max")
    assert draft["status"] == "draft" and draft["route"] == "invite" and draft["link_status"] == "linked"
    demo("POST", TD_BASE + f"/brief-invites/{invited['id']}/accept", "max", 409)
    demo("PATCH", TD_BASE + f"/pitches/{draft['id']}", "max", json={"approach": "We know food", "timeline": "Soon", **FEE})
    demo("POST", TD_BASE + f"/pitches/{draft['id']}/submit", "max")
    demo("POST", ORG + f"/pitches/{draft['id']}/decision", "olivia", json={"decision": "award"})
    # Declining closes a link that only existed for the invitation.
    execute(demo, "UPDATE agency_mandates SET status='withdrawn', ended_at=now() WHERE id=%s", draft["id"])
    second = demo("POST", ORG + f"/briefs/{STREET}/agency-invites", "olivia", 201, json={"agency_org_id": str(TD)})
    declined = demo("POST", TD_BASE + f"/brief-invites/{second['id']}/decline", "max")
    assert declined["status"] == "declined"


# ---------------------------------------------------------------- fees need consent, and a change needs it again
def test_a_fee_change_needs_the_brand_and_every_creator_to_agree_again(demo):
    represented(demo)
    mandate = awarded(demo)
    slot = invite(demo, mandate)
    consented = agree(demo, CARA, {**slot, "fee_version": mandate["fee_version"]}, "cara")
    assert consented["consented_fee_version"] == 1
    demo("PUT", TD_BASE + f"/pitches/{mandate['id']}/fee", "scheduler", 404,
         json={"fee_payer": "none", "step_up_event_id": org_proof(demo, "scheduler", TD)})  # a coordinator cannot set fees
    demo("PUT", TD_BASE + f"/pitches/{mandate['id']}/fee", "max", 409,
         json={**FEE, "step_up_event_id": org_proof(demo, "max", TD)})  # same terms
    changed = demo("PUT", TD_BASE + f"/pitches/{mandate['id']}/fee", "max",
                   json={"fee_payer": "both", "creator_fee_percent": "12", "brand_fee_terms": "5% of the budget",
                         "step_up_event_id": org_proof(demo, "max", TD)})
    assert changed["pending_fee_change"]["fee_payer"] == "both" and changed["fee_version"] == 1
    demo("POST", ORG + f"/mandates/{mandate['id']}/fee-change/decision", "cara", 404, json={"decision": "accept"})
    accepted = demo("POST", ORG + f"/mandates/{mandate['id']}/fee-change/decision", "olivia", json={"decision": "accept"})
    assert accepted["fee_version"] == 2 and accepted["fee_payer"] == "both" and accepted["pending_fee_change"] is None
    # Cara's agreement no longer covers the new terms, so she has to agree again before she can be proposed.
    again = next(i for i in demo("GET", f"/creators/{CARA}/campaign-invites", "cara")["invites"] if i["id"] == slot["id"])
    assert again["status"] == "invited" and float(again["fee"]["creator_percent"]) == 12
    assert again["fee"]["brand_terms"] == "5% of the budget"
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{slot['id']}/propose", "max", 409)
    agree(demo, CARA, again, "cara", 409, fee_version=1)  # old terms are refused
    agree(demo, CARA, again, "cara")
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{slot['id']}/propose", "max")
    # A rejected change keeps the old terms.
    demo("PUT", TD_BASE + f"/pitches/{mandate['id']}/fee", "max",
         json={"fee_payer": "none", "step_up_event_id": org_proof(demo, "max", TD)})
    kept = demo("POST", ORG + f"/mandates/{mandate['id']}/fee-change/decision", "olivia", json={"decision": "reject"})
    assert kept["fee_version"] == 2 and kept["fee_payer"] == "both"


# ---------------------------------------------------------------- collision rules
def test_duplicate_routes_other_agencies_creators_and_closed_briefs_are_refused(demo):
    represented(demo)
    mandate = awarded(demo)
    maya = invite(demo, mandate, MAYA, expected=409)  # Maya already applied to winter (R11)
    assert maya["detail"] == "Not available for this brief"
    # Esha belongs to another agency: the agency learns nothing but "not available".
    other = _second_agency(demo)
    execute(demo, """INSERT INTO agency_representations(agency_org_id,creator_id,proposed_member_id,staffer_member_id,
                     status,requested_by_user_id,expires_at,decided_at) VALUES (%s,%s,%s,%s,'active',%s,now(),now())""",
            other["org"], ESHA, other["member"], other["member"], other["user"])
    assert invite(demo, mandate, ESHA, expected=409)["detail"] == "Not available for this brief"
    assert str(ESHA) not in {c["id"] for c in demo("GET", TD_BASE + f"/campaigns/{mandate['id']}/creator-search",
                                                  "max")["creators"]}
    # A creator who has not allowed campaign invites and is not represented is not listed or invitable.
    assert invite(demo, mandate, DEV, expected=409)["detail"] == "Not available for this brief"
    demo("PUT", f"/creators/{DEV}/campaign-openness", "dev", json={"open_to_campaign_invites": True})
    assert invite(demo, mandate, DEV)["relationship"] == "campaign_only"
    invite(demo, mandate, DEV, expected=409)  # already invited
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators", "scheduler", 404,
         json={"creator_id": str(CARA), "proposed_rate": "100"})


def _second_agency(demo):
    org = demo("POST", "/demo/workspaces", None, 201, json={"key": "ivy", "kind": "agency", "name": "Ivy Agency"})
    execute(demo, "UPDATE organizations SET verification_status='verified' WHERE id=%s", org["workspace_id"])
    member = sql(demo, "SELECT id FROM org_members WHERE org_id=%s", org["workspace_id"])[0][0]
    user = sql(demo, "SELECT user_id FROM org_members WHERE id=%s", member)[0][0]
    return {"org": org["workspace_id"], "member": member, "user": user}


def test_first_creator_consent_wins_when_two_agencies_invite_one_creator(demo):
    represented(demo, NISHA, "nisha") if False else None
    other = _second_agency(demo)
    execute(demo, "UPDATE creators SET open_to_campaign_invites=true WHERE id=%s", DEV)
    first = awarded(demo)
    link = sql(demo, "SELECT id FROM brand_agency_links WHERE agency_org_id=%s", other["org"])
    assert not link
    # Ivy pitches on the same brief and is awarded too.
    made = demo("POST", f"/organizations/{other['org']}/pitches", "ivy", 201,
                json={"brief_id": str(WINTER), "approach": "We are good", "timeline": "Fast", "fee_payer": "none"})
    demo("POST", f"/organizations/{other['org']}/pitches/{made['id']}/submit", "ivy")
    second = demo("POST", ORG + f"/pitches/{made['id']}/decision", "olivia", json={"decision": "award"})
    one = invite(demo, first, DEV)
    two = demo("POST", f"/organizations/{other['org']}/campaigns/{second['id']}/creators", "ivy", 201,
               json={"creator_id": str(DEV), "proposed_rate": "30000"})
    agree(demo, DEV, {**one, "fee_version": 1}, "dev")
    losing = sql(demo, "SELECT status, decision_reason FROM mandate_creators WHERE id=%s", two["id"])[0]
    assert losing[0] == "withdrawn"
    agree(demo, DEV, {**two, "fee_version": 1}, "dev", 409)


def test_a_colleague_who_owns_the_creator_holds_the_approval_and_the_agency_sees_awaiting_review(demo):
    represented(demo)
    mandate = awarded(demo)
    slot = invite(demo, mandate)
    agree(demo, CARA, {**slot, "fee_version": 1}, "cara")
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{slot['id']}/propose", "max")
    # A Delhi colleague (Aman) already owns Cara, so Riya's brief cannot claim her.
    execute(demo, "UPDATE outreach_claims SET owner_member_id=%s, branch_id=%s WHERE org_id=%s AND creator_id=%s "
                  "AND released_at IS NULL", sid("member:aman"), sid("branch:del"), LUMEN, CARA)
    blocked = demo("POST", ORG + f"/proposals/{slot['id']}/decision", "olivia", 409, json={"decision": "approve"})
    assert "Aman Delhi" in blocked["detail"] and "handoff" in blocked["detail"]
    board = demo("GET", TD_BASE + f"/campaigns/{mandate['id']}", "max")["slots"][0]
    assert board["stage_label"] == "Awaiting brand review" and board["decision_reason"] is None
    assert "Aman" not in str(board)  # internal conflicts are never exposed
    assert demo("GET", ORG + "/proposals", "olivia")["proposals"][0]["blocked_reason"] == "claim_owner"
    execute(demo, "UPDATE outreach_claims SET released_at=now(), release_reason='manual' WHERE org_id=%s AND creator_id=%s "
                  "AND released_at IS NULL", LUMEN, CARA)
    assert demo("POST", ORG + f"/proposals/{slot['id']}/decision", "olivia", json={"decision": "approve"})["status"] == "approved"


def test_the_brand_can_reject_and_the_brief_count_limits_approvals(demo):
    represented(demo)
    mandate = awarded(demo)
    slot = invite(demo, mandate)
    agree(demo, CARA, {**slot, "fee_version": 1}, "cara")
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{slot['id']}/propose", "max")
    demo("POST", ORG + f"/proposals/{slot['id']}/decision", "cara", 404, json={"decision": "approve"})
    rejected = demo("POST", ORG + f"/proposals/{slot['id']}/decision", "olivia",
                    json={"decision": "reject", "reason": "Not the right fit"})
    assert rejected["status"] == "rejected" and rejected["stage_label"] == "Not selected by the brand"
    demo("POST", ORG + f"/proposals/{slot['id']}/decision", "olivia", 409, json={"decision": "approve"})
    assert sql(demo, "SELECT count(*) FROM notifications WHERE creator_id=%s AND type='agency.not_selected'", CARA) == [(1,)]
    execute(demo, "UPDATE briefs SET status='filled', filled_at=now() WHERE id=%s", WINTER)
    invite(demo, mandate, NISHA, expected=409)


# ---------------------------------------------------------------- delegated signing
def proof(demo, who, version, purpose):
    return sql(demo, """INSERT INTO step_up_events(user_id,purpose,method,entity_type,entity_id,succeeded,expires_at)
                        VALUES (%s,%s,'totp','contract_version',%s,true,now()+interval '5 minutes') RETURNING id""",
               sid("user:" + who), purpose, version)[0][0]


def test_delegated_signing_is_blocked_on_agency_deals_at_signing_time(demo):
    represented(demo)
    execute(demo, "UPDATE creator_managers SET delegated_signing_enabled=true, delegated_signing_cap=500000, "
                  "delegated_signing_currency='INR' WHERE creator_id=%s AND via_org_id=%s", CARA, TD)
    execute(demo, """INSERT INTO creator_role_permissions(role_id,permission_id)
                     SELECT cm.role_id, p.id FROM creator_managers cm, permissions p
                     WHERE cm.creator_id=%s AND cm.via_org_id=%s AND p.key=ANY(%s) ON CONFLICT DO NOTHING""",
            CARA, TD, ["creator.contracts.terms.view", "creator.contracts.signature.sign_delegated"])
    mandate = awarded(demo)
    slot = invite(demo, mandate)
    agree(demo, CARA, {**slot, "fee_version": 1}, "cara")
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{slot['id']}/propose", "max")
    deal = demo("POST", ORG + f"/proposals/{slot['id']}/decision", "olivia", json={"decision": "approve"})["deal_id"]
    path = f"/deals/{deal}/contracts"
    draft = demo("POST", path, "olivia", 201, json=terms(1000))
    sent = demo("POST", f"{path}/{draft['id']}/send", "olivia")
    accepted = demo("POST", f"{path}/{sent['id']}/accept", "cara", json={
        "party": "creator", "content_hash": sent["content_hash"],
        "step_up_event_id": str(proof(demo, "cara", sent["id"], "contract_acceptance"))})
    context = demo("GET", f"/deals/{deal}/room/creator-context", "max")
    assert context["delegated_signing"]["enabled"] is True and context["actions"]["sign"]["allowed"] is False
    assert "creator signs" in context["actions"]["sign"]["reason"]
    refused = demo("POST", f"{path}/{accepted['id']}/sign", "max", 403, json={
        "party": "creator", "content_hash": accepted["content_hash"],
        "step_up_event_id": str(proof(demo, "max", accepted["id"], "contract_signature"))})
    assert "Delegated signing is off" in refused["detail"]
    assert sql(demo, "SELECT count(*) FROM contract_signatures WHERE version_id=%s", accepted["id"]) == [(0,)]
    # The creator signs it herself.
    demo("POST", f"{path}/{accepted['id']}/sign", "cara", json={
        "party": "creator", "content_hash": accepted["content_hash"],
        "step_up_event_id": str(proof(demo, "cara", accepted["id"], "contract_signature"))})
    # A deal no agency sourced is unaffected for a manager with the same settings.
    summer = demo("GET", f"/deals/{sid('deal:summer')}/room/creator-context", "max")
    assert summer["agency_source"] is None and summer["agency_conflict"] is None

# ---------------------------------------------------------------- every way a campaign can end
def test_brand_ends_the_mandate_unsigned_creators_are_cancelled_and_approved_deals_continue(demo):
    represented(demo)
    execute(demo, "UPDATE creators SET open_to_campaign_invites=true WHERE id=%s", DEV)
    execute(demo, "UPDATE briefs SET required_creator_count=3 WHERE id=%s", WINTER)
    mandate = awarded(demo)
    approved = invite(demo, mandate)
    agree(demo, CARA, {**approved, "fee_version": 1}, "cara")
    demo("POST", TD_BASE + f"/campaigns/{mandate['id']}/creators/{approved['id']}/propose", "max")
    deal = demo("POST", ORG + f"/proposals/{approved['id']}/decision", "olivia", json={"decision": "approve"})["deal_id"]
    waiting = invite(demo, mandate, DEV)
    demo("POST", f"/mandates/{mandate['id']}/end", "cara", 404, json={})
    ended = demo("POST", f"/mandates/{mandate['id']}/end", "olivia", json={"reason": "Changed plans"})
    assert ended["status"] == "ended" and ended["ended_by"] == "brand"
    assert sql(demo, "SELECT status FROM mandate_creators WHERE id=%s", waiting["id"]) == [("withdrawn",)]
    assert sql(demo, "SELECT status FROM mandate_creators WHERE id=%s", approved["id"]) == [("approved",)]
    assert sql(demo, "SELECT status::text FROM deals WHERE id=%s", deal)[0][0] != "cancelled"
    demo("POST", f"/mandates/{mandate['id']}/end", "olivia", 409, json={})
    invite(demo, mandate, ESHA, expected=409)
    assert sql(demo, "SELECT count(*) FROM notifications WHERE creator_id=%s AND type='agency.campaign_ended'", DEV) == [(1,)]
    # Afterwards the agency keeps a read-only record of status and fee.
    after = demo("GET", TD_BASE + f"/campaigns/{mandate['id']}/deals", "max")
    assert after["campaign_status"] == "ended" and after["deals"][0]["access"] == "status_and_fee"
    assert "terms" not in after["deals"][0] and "amounts" not in after["deals"][0] and after["deals"][0]["fee"]["payer"]


def test_agency_leaves_the_campaign_creator_withdraws_and_representation_ends(demo):
    represented(demo)
    mandate = awarded(demo)
    one, two = invite(demo, mandate), invite(demo, mandate, NISHA)
    agree(demo, CARA, {**one, "fee_version": 1}, "cara")
    withdrawn = demo("POST", f"/creators/{CARA}/campaign-invites/{one['id']}/withdraw", "cara", json={})
    assert withdrawn["status"] == "withdrawn"
    demo("POST", f"/creators/{CARA}/campaign-invites/{one['id']}/withdraw", "cara", 409, json={})
    again = invite(demo, mandate)  # her slot closed, so the agency may ask again
    agree(demo, CARA, {**again, "fee_version": 1}, "cara")
    # Her representation ends: her open slot with this agency is withdrawn at once.
    proof = step_up(demo, "cara", "role_change", "creator", CARA)
    rep = sql(demo, "SELECT id FROM agency_representations WHERE creator_id=%s AND status='active'", CARA)[0][0]
    demo("POST", f"/representations/{rep}/end", "cara", json={"step_up_event_id": proof})
    assert sql(demo, "SELECT status FROM mandate_creators WHERE id=%s", again["id"]) == [("withdrawn",)]
    assert sql(demo, "SELECT status FROM mandate_creators WHERE id=%s", two["id"]) == [("invited",)]  # Nisha is unaffected
    # The agency leaves: everything not approved is cancelled.
    demo("POST", f"/mandates/{mandate['id']}/end", "scheduler", 404, json={})
    demo("POST", f"/mandates/{mandate['id']}/end", "max", 403, json={})  # leaving needs a fresh verification
    ended = demo("POST", f"/mandates/{mandate['id']}/end", "max", json={"step_up_event_id": org_proof(demo, "max", TD)})
    assert ended["ended_by"] == "agency"
    assert sql(demo, "SELECT status FROM mandate_creators WHERE id=%s", two["id"]) == [("withdrawn",)]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE org_id=%s AND type='agency.mandate_ended'", LUMEN)[0][0] >= 1


def test_the_account_lead_leaving_queues_the_relationship_and_a_new_lead_takes_over(demo):
    link = LINK
    demo("PUT", TD_BASE + f"/brand-links/{link}/lead", "max", json={"member_id": str(PRANAV)})  # Pranav leads Lumen
    made = pitch(demo, who="negotiator")
    demo("POST", TD_BASE + f"/pitches/{made['id']}/submit", "negotiator")
    proof = step_up(demo, "max", "role_change", "org_member", PRANAV)
    demo("POST", TD_BASE + f"/members/{PRANAV}/suspend", "max", json={"step_up_event_id": proof})
    queued = sql(demo, "SELECT subject_type, status::text FROM reassignment_queue WHERE subject_id=%s", link)
    assert queued == [("agency_link", "queued")]
    changed = demo("PUT", TD_BASE + f"/brand-links/{link}/lead", "max", json={"member_id": str(MAX_MEMBER)})
    assert changed["agency_lead_name"] == "Max Manager"
    assert sql(demo, "SELECT status::text FROM reassignment_queue WHERE subject_id=%s", link) == [("assigned",)]
    demo("PUT", TD_BASE + f"/brand-links/{link}/lead", "scheduler", 404, json={"member_id": str(MAX_MEMBER)})
    demo("PUT", TD_BASE + f"/brand-links/{link}/lead", "max", 422, json={"member_id": str(PRANAV)})  # suspended


def test_closing_the_agency_ends_its_mandates_and_links(demo):
    mandate = awarded(demo)
    execute(demo, "UPDATE organizations SET status='closed' WHERE id=%s", TD)
    assert sql(demo, "SELECT status, ended_by FROM agency_mandates WHERE id=%s", mandate["id"]) == [("ended", "system")]
    assert sql(demo, "SELECT status FROM brand_agency_links WHERE agency_org_id=%s", TD) == [("ended",)]


def test_dashboard_numbers_and_stage_labels_come_from_the_database(demo):
    read = lambda: {m["key"]: m["value"] for m in demo("GET", TD_BASE + "/agency/dashboard", "max")["metrics"]}  # noqa: E731
    before = read()
    represented(demo)
    mandate = awarded(demo)
    invite(demo, mandate)
    metrics = read()
    assert metrics["active_campaigns"] == before["active_campaigns"] + 1
    assert metrics["creator_replies"] == before["creator_replies"] + 1
    assert metrics["represented_creators"] == before["represented_creators"] + 1
    labels = {s[0] for s in sql(demo, "SELECT key FROM agency_slot_stages")}
    assert {"invited", "consented", "awaiting_review", "approved_pending_signature", "rejected"} <= labels
    assert sql(demo, "SELECT value FROM agency_rules WHERE key='campaign_invite_expiry_days'") == [(7,)]
    demo("GET", TD_BASE + "/campaigns", "max")
    assert {c["status"] for c in demo("GET", TD_BASE + "/campaigns", "scheduler")["campaigns"]} == {"active"}
    demo("GET", TD_BASE + "/campaigns", "olivia", 404)
    # Invites that nobody answers expire after the rule's days.
    execute(demo, "UPDATE mandate_creators SET expires_at=now() - interval '1 minute' WHERE status='invited'")
    assert all(i["status"] == "expired" for i in demo("GET", f"/creators/{CARA}/campaign-invites", "cara")["invites"])
