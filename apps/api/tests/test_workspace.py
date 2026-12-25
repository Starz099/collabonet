from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg
import pytest

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture

ORG = f"/organizations/{sid('org')}"
CARA = f"/creators/{sid('creator:cara')}"
SUMMER = f"/deals/{sid('deal:summer')}"


def request(auth, method, path, who, expected=200, **options):
    http, headers, _ = auth
    response = http.request(method, "/api/v1" + path, headers=headers(who) if who else {}, **options)
    assert response.status_code == expected, response.text
    return response.json()


def execute(auth, query, args=()):
    with psycopg.connect(auth[2]) as conn:
        cursor = conn.execute(query, args)
        return cursor.fetchall() if cursor.description else None


def test_user_and_organization_read_update_and_scope(auth):
    request(auth, "GET", "/users/me", None, 401)
    request(auth, "GET", "/users/me", "unknown", 403)
    before = request(auth, "GET", "/users/me", "riya")
    updated = request(auth, "PATCH", "/users/me", "riya",
                      json={"display_name": "Riya M", "timezone": "Asia/Kolkata"})
    assert updated["id"] == before["id"] and updated["display_name"] == "Riya M"
    assert request(auth, "GET", "/users/me", "riya") == updated
    request(auth, "PATCH", "/users/me", "riya", 422, json={"email": "other@example.test"})
    request(auth, "PATCH", "/users/me", "riya", 422, json={"timezone": "Not/A/Zone"})
    request(auth, "PATCH", "/users/me", "riya", 422, json={"full_name": None})
    assert request(auth, "GET", "/organizations", "cara") == {"organizations": []}
    assert request(auth, "GET", "/organizations", "riya")["organizations"][0]["id"] == str(sid("org"))
    request(auth, "GET", ORG, "cara", 404)
    request(auth, "PATCH", ORG, "riya", 404, json={"name": "Other company"})
    request(auth, "PATCH", ORG, "olivia", 422, json={"website_url": "javascript:alert(1)"})
    assert request(auth, "PATCH", ORG, "olivia", json={"name": "Lumen Drinks"})["name"] == "Lumen Drinks"
    assert request(auth, "GET", ORG, "riya")["name"] == "Lumen Drinks"
    assert [b["name"] for b in request(auth, "GET", ORG + "/branches", "riya")["branches"]] == ["Mumbai"]
    assert len(request(auth, "GET", ORG + "/members", "olivia")["members"]) >= 5
    request(auth, "GET", ORG + "/members", "riya", 404)
    execute(auth, "UPDATE users SET status='suspended' WHERE id=%s", (sid("user:riya"),))
    request(auth, "GET", "/users/me", "riya", 403)


def test_profile_persistence_validation_and_discovery_visibility(auth):
    genres = request(auth, "GET", "/creators/genres", "cara")["genres"]
    food = next(g for g in genres if g["slug"] == "food")
    edited = request(auth, "PATCH", CARA + "/profile", "cara", json={
        "bio": "Specialty coffee reviews", "languages": ["English"], "genre_ids": [food["id"]],
        "portfolio": [{"title": "Coffee series", "url": "https://example.test/coffee"}],
        "is_discoverable": True,
    })
    assert edited["genres"] == [food["name"]]
    assert edited["portfolio"][0]["external_url"] == "https://example.test/coffee"
    link_id = edited["portfolio"][0]["id"]
    saved = request(auth, "PATCH", CARA + "/profile", "cara", json={
        "portfolio": [{"id": link_id, "title": "Updated series", "url": "https://example.test/coffee"}],
    })
    assert saved["portfolio"][0]["id"] == link_id
    request(auth, "PATCH", CARA + "/profile", "cara", 422, json={
        "portfolio": [{"id": str(uuid4()), "title": "Unknown", "url": "https://example.test/coffee"}],
    })
    assert request(auth, "GET", CARA + "/profile", "cara")["portfolio"][0]["id"] == link_id
    request(auth, "PATCH", CARA + "/profile", "cara", 422, json={"bio": "Rollback", "genre_ids": [-1]})
    assert request(auth, "GET", CARA + "/profile", "cara")["bio"] == "Specialty coffee reviews"
    assert request(auth, "PATCH", CARA + "/profile", "max", json={"headline": "Coffee"})["headline"] == "Coffee"
    request(auth, "PATCH", CARA + "/profile", "max", 403, json={"is_discoverable": False})
    request(auth, "PATCH", CARA + "/rates", "max", 403, json={"floor": None})
    request(auth, "GET", CARA + "/profile", "riya", 404)
    rates = [{"deliverable_type": "reel", "amount": 400, "currency": "INR"},
             {"deliverable_type": "story", "amount": 999, "currency": "INR", "is_public": False}]
    request(auth, "PATCH", CARA + "/rates", "cara", 422, json={"rates": [rates[0], rates[0]]})
    own = request(auth, "PATCH", CARA + "/rates", "cara", json={
        "rates": rates, "floor": {"amount": 333, "currency": "INR"},
    })
    assert own["floor"]["amount"] == 333 and len(own["rates"]) == 2
    manager = request(auth, "GET", CARA + "/profile", "max")
    assert "floor" not in manager and len(manager["rates"]) == 1
    request(auth, "GET", ORG + "/creators", "fiona", 404)
    request(auth, "GET", ORG + "/creators", "cara", 404)
    path = ORG + "/creators/" + str(sid("creator:cara"))
    public = request(auth, "GET", path, "riya")
    assert public["bio"] == edited["bio"] and "floor" not in public and "email" not in public
    assert [rate["deliverable_type"] for rate in public["rates"]] == ["reel"]
    assert public["rate_bands"][0]["lower"] == 400
    delhi_member = request(auth, "GET", path, "aman")
    assert "rates" not in delhi_member and delhi_member["rate_bands"] == public["rate_bands"]
    execute(auth, "UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s", (sid("member:aman"),))
    execute(auth, """
        INSERT INTO org_member_roles(org_id,member_id,role_id)
        SELECT %s,%s,id FROM org_roles WHERE org_id=%s AND name='Viewer'
        """, (sid("org"), sid("member:aman"), sid("org")))
    viewer = request(auth, "GET", path, "aman")
    assert "rates" not in viewer and "rate_bands" not in viewer
    results = request(auth, "GET", ORG + "/creators", "riya",
                      params={"q": "coffee", "genre": "food", "city": "Mumbai", "platform": "instagram",
                              "min_followers": 1, "limit": 1})
    assert [row["id"] for row in results["creators"]] == [str(sid("creator:cara"))]
    first = request(auth, "GET", ORG + "/creators", "riya", params={"limit": 1})
    assert first["next_offset"] == 1
    second = request(auth, "GET", ORG + "/creators", "riya", params={"limit": 1, "offset": 1})
    assert second["creators"][0]["id"] != first["creators"][0]["id"]
    request(auth, "PATCH", CARA + "/profile", "cara", json={"is_discoverable": False})
    request(auth, "GET", path, "riya", 404)
    assert request(auth, "GET", ORG + "/creators", "riya", params={"q": "coffee"})["creators"] == []


def new_invite(auth, creator="cara", who="riya", expected=201, event="dinner"):
    return request(auth, "POST", ORG + "/invitations", who, expected, json={
        "creator_id": str(sid("creator:" + creator)), "target": "event",
        "campaign_id": str(sid("event:" + event)), "message": "Join us for a tasting",
    })


def response(auth, invitation, who="cara", decision="accepted", expected=200):
    return request(auth, "POST", CARA + f"/invitations/{invitation['id']}/respond",
                   who, expected, json={"decision": decision})


def test_claim_contention_release_and_revocation(auth):
    path = ORG + f"/outreach/{sid('creator:esha')}"
    assert request(auth, "GET", path, "olivia")["chip"] == "available"
    http, headers, _ = auth
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda who: http.post("/api/v1" + path + "/claim",
                                 headers=headers(who), json={}), ["riya", "bela"]))
    assert sorted(r.status_code for r in outcomes) == [200, 409]
    winner = "riya" if outcomes[0].status_code == 200 else "bela"
    loser = "riya" if winner == "bela" else "bela"
    request(auth, "DELETE", path + "/claim", loser, 404)
    assert request(auth, "DELETE", path + "/claim", winner) == {"released": True}
    request(auth, "POST", path + "/claim", loser, json={})
    execute(auth, "UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s", (sid("member:" + loser),))
    request(auth, "DELETE", path + "/claim", loser, 404)
    # The loser holds the claim, so the winner gets 409, until a branch deny override refuses first with 404.
    # The owner is exempt from overrides (section 8.4), so this uses a member who wins on a role grant.
    request(auth, "POST", path + "/claim", winner, 409, json={})
    execute(auth, "UPDATE org_members SET home_branch_id=%s WHERE id=%s", (sid("branch:mum"), sid("member:" + winner)))
    execute(auth, """
        INSERT INTO org_member_permission_overrides(org_id,member_id,permission_id,effect,branch_id,scope)
        SELECT %s,%s,id,'deny',%s,'branch' FROM permissions WHERE key='brand.outreach.claim_invite'
        """, (sid("org"), sid("member:" + winner), sid("branch:mum")))
    request(auth, "POST", path + "/claim", winner, 404, json={})


def test_invite_acceptance_chat_reuse_deal_creation_and_branch_isolation(auth):
    new_invite(auth, who="aman", expected=404)
    new_invite(auth, who="bela", expected=409)
    invite = new_invite(auth)
    assert invite["status"] == "invited" and invite["thread_id"] is None
    assert invite["id"] in [row["id"] for row in request(auth, "GET", ORG + "/invitations", "riya")["invitations"]]
    assert invite["id"] in [row["id"] for row in request(auth, "GET", CARA + "/invitations", "cara")["invitations"]]
    response(auth, invite, "aman", expected=404)
    new_invite(auth, expected=409)
    assert response(auth, invite)["thread_id"] == str(sid("thread:cara"))
    assert response(auth, invite)["status"] == "accepted"
    request(auth, "POST", ORG + f"/invitations/{invite['id']}/withdraw", "riya", 409)
    deal = request(auth, "POST", ORG + "/deals", "riya", 201, json={"invitation_id": invite["id"]})
    assert deal["status"] == "draft" and deal["source"] == "event"
    assert request(auth, "POST", ORG + "/deals", "riya", 201, json={"invitation_id": invite["id"]})["id"] == deal["id"]
    assert request(auth, "GET", "/deals/" + deal["id"], "cara")["id"] == deal["id"]
    request(auth, "GET", "/deals/" + deal["id"], "aman", 404)
    assert request(auth, "GET", ORG + "/deals", "aman")["deals"] == []
    assert len(request(auth, "GET", ORG + "/deals", "riya")["deals"]) == 2
    assert len(request(auth, "GET", CARA + "/deals", "max")["deals"]) == 2
    execute(auth, "UPDATE users SET neon_auth_subject='esha' WHERE id=%s", (sid("user:esha"),))
    fresh = new_invite(auth, creator="esha")
    esha_path = f"/creators/{sid('creator:esha')}/invitations/{fresh['id']}/respond"
    accepted = request(auth, "POST", esha_path, "esha", json={"decision": "accepted"})
    assert accepted["thread_id"] and accepted["thread_id"] != str(sid("thread:cara"))
    request(auth, "GET", f"/conversations/{accepted['thread_id']}/sync", "esha")
    request(auth, "GET", f"/conversations/{accepted['thread_id']}/sync", "riya")


@pytest.mark.parametrize("days,expected", [(0, 201), (30, 409)])
def test_invitation_cooldown_and_withdrawal(auth, days, expected):
    execute(auth, "UPDATE org_settings SET decline_cooldown_days=%s WHERE org_id=%s", (days, sid("org")))
    invite = new_invite(auth)
    assert response(auth, invite, decision="declined")["status"] == "declined"
    response(auth, invite, expected=409)
    another = new_invite(auth, expected=expected)
    if expected == 201:
        path = ORG + f"/invitations/{another['id']}/withdraw"
        request(auth, "POST", path, "aman", 404)
        assert request(auth, "POST", path, "riya")["status"] == "withdrawn"


def test_expired_invite_can_be_replaced_and_manager_confirmation_is_required(auth):
    invite = new_invite(auth)
    execute(auth, "UPDATE creator_managers SET ask_me_first=true WHERE id=%s", (sid("manager:cara:max"),))
    response(auth, invite, "max", expected=202)  # queued for the creator (Ask me first)
    execute(auth, "UPDATE invitations SET expires_at=now()-interval '1 second' WHERE id=%s", (invite["id"],))
    response(auth, invite, expected=409)
    replacement = new_invite(auth)
    assert replacement["id"] != invite["id"]
    assert request(auth, "GET", CARA + "/invitations", "cara")["invitations"][1]["status"] == "expired"


def test_handoff_and_campaign_delegation_require_current_owner_consent(auth):
    claim_path = ORG + f"/outreach/{sid('creator:esha')}"
    handoffs = claim_path + "/handoff-requests"
    request(auth, "POST", claim_path + "/claim", "bela", json={"branch_id": str(sid("branch:mum"))})
    new_invite(auth, creator="esha", expected=409)
    data = {"kind": "delegation", "target": "event", "campaign_id": str(sid("event:dinner"))}
    delegation = request(auth, "POST", handoffs, "riya", 201, json=data)
    assert request(auth, "POST", handoffs, "riya", 201, json=data)["id"] == delegation["id"]
    assert request(auth, "GET", handoffs, "bela")["requests"][0]["id"] == delegation["id"]
    decision = handoffs + f"/{delegation['id']}/decision"
    request(auth, "POST", decision, "riya", 404, json={"decision": "approved"})
    request(auth, "POST", decision, "bela", json={"decision": "approved"})
    new_invite(auth, creator="esha", event="launch", expected=409)
    assert new_invite(auth, creator="esha")["status"] == "invited"
    transfer = request(auth, "POST", handoffs, "aman", 201, json={"kind": "handoff"})
    request(auth, "POST", handoffs + f"/{transfer['id']}/decision", "bela", json={"decision": "approved"})
    status = request(auth, "GET", claim_path, "aman")
    assert status["owner_member_id"] == str(sid("member:aman")) and status["branch_id"] == str(sid("branch:del"))
    assert execute(auth, "SELECT count(*) FROM outreach_claim_transfers WHERE handoff_request_id=%s",
                   (transfer["id"],)) == [(1,)]
    assert execute(auth, "SELECT status FROM outreach_delegations WHERE claim_id=%s",
                   (transfer["claim_id"],)) == [("ended",)]


def test_handoff_updates_chat_contact_and_notify_requests_track_availability(auth):
    available = ORG + f"/outreach/{sid('creator:esha')}"
    request(auth, "POST", available + "/claim", "riya", json={})
    notification = request(auth, "POST", available + "/handoff-requests", "bela", 201,
                           json={"kind": "notify_when_free"})
    assert notification["due_at"] is None
    request(auth, "DELETE", available + "/claim", "riya")
    assert request(auth, "GET", available + "/handoff-requests", "bela")["requests"][0]["creator_available"]
    path = ORG + f"/outreach/{sid('creator:cara')}/handoff-requests"
    handoff = request(auth, "POST", path, "aman", 201, json={"kind": "handoff"})
    request(auth, "POST", path + f"/{handoff['id']}/decision", "riya", json={"decision": "approved"})
    assert execute(auth, """
        SELECT org_member_id FROM chat_participants WHERE thread_id=%s AND side='brand'
          AND is_primary_contact AND removed_at IS NULL
        """, (sid("thread:cara"),)) == [(sid("member:aman"),)]


def open_deal(auth):
    invite = new_invite(auth)
    response(auth, invite)
    deal = request(auth, "POST", ORG + "/deals", "riya", 201, json={"invitation_id": invite["id"]})
    return f"/deals/{deal['id']}"


def terms(amount=1000):
    return {"party": "brand", "total_amount": amount, "milestones": [{"title": "Delivery", "amount": amount}],
            "deliverables": [{"title": "One video", "acceptance_criteria": "Show the product", "milestone": 1}],
            "clauses": [{"key": "usage", "title": "Usage", "body": "Organic social use for 30 days."}]}


def create_proof(auth, who, version, purpose):
    return execute(auth, """
        INSERT INTO step_up_events(user_id,purpose,method,entity_type,entity_id,succeeded,expires_at)
        VALUES (%s,%s,'totp','contract_version',%s,true,now()+interval '5 minutes') RETURNING id
        """, (sid("user:" + who), purpose, version))[0][0]


def confirm(auth, path, who, version, action, party, expected=200, **overrides):
    proof = create_proof(auth, who, version["id"], "contract_signature" if action == "sign" else "contract_acceptance")
    return request(auth, "POST", f"{path}/{version['id']}/{action}", who, expected, json={
        "party": party, "step_up_event_id": str(proof), "content_hash": version["content_hash"], **overrides,
    })


def test_contract_workflow_internal_approval_changes_and_second_signature(auth):
    deal = open_deal(auth)
    path = deal + "/contracts"
    execute(auth, "UPDATE org_settings SET approvals_enabled=true WHERE org_id=%s", (sid("org"),))
    execute(auth, "UPDATE org_member_authority SET signing_limit=500 WHERE member_id=%s", (sid("member:bela"),))
    bad = terms()
    bad["deliverables"][0]["milestone"] = 2
    request(auth, "POST", path, "riya", 422, json=bad)
    first = request(auth, "POST", path, "riya", 201, json=terms())
    assert request(auth, "GET", path, "cara")["contracts"] == []
    request(auth, "GET", path + f"/{first['id']}", "cara", 404)
    assert request(auth, "POST", path + f"/{first['id']}/send", "riya")["status"] == "sent"
    change = request(auth, "POST", path + f"/{first['id']}/request-changes", "cara", json={
        "summary": "More time to deliver", "items": [{"field_path": "response_window_hours", "proposed_value": 96}],
    })
    assert change["change_requests"][0]["items"][0]["proposed_value"] == 96
    second = request(auth, "POST", path, "riya", 201, json={**terms(60000), "response_window_hours": 96})
    assert second["version_no"] == 2
    assert request(auth, "GET", path + f"/{first['id']}", "cara")["change_requests"][0]["status"] == "resolved"
    version_path = path + f"/{second['id']}"
    assert request(auth, "POST", version_path + "/send", "riya")["status"] == "pending_internal_approval"
    request(auth, "POST", version_path + "/internal-approval", "riya", 404, json={"decision": "approved"})
    sent = request(auth, "POST", version_path + "/internal-approval", "bela", json={"decision": "approved"})
    assert sent["status"] == "sent"
    confirm(auth, path, "cara", sent, "accept", "creator", 403, step_up_event_id=str(uuid4()))
    confirm(auth, path, "cara", sent, "accept", "creator", 409, content_hash="0" * 64)
    accepted = confirm(auth, path, "cara", sent, "accept", "creator")
    assert accepted["status"] == "accepted"
    confirm(auth, path, "riya", accepted, "sign", "brand", 404)
    assert confirm(auth, path, "bela", accepted, "sign", "brand")["status"] == "accepted"
    assert confirm(auth, path, "cara", accepted, "sign", "creator")["status"] == "accepted"
    confirm(auth, path, "bela", accepted, "sign", "brand", 409)
    signed = confirm(auth, path, "olivia", accepted, "sign", "brand")
    assert signed["status"] == "signed" and len(signed["signatures"]) == 3
    assert request(auth, "GET", deal, "cara")["status"] == "pending_funding"
    assert len(request(auth, "GET", deal + "/deliverables", "cara")["deliverables"]) == 1
    items = request(auth, "GET", deal + "/deliverables", "cara")["deliverables"]
    request(auth, "POST", deal + f"/deliverables/{items[0]['id']}/submissions", "cara", 409,
            json={"url": "https://example.test/video"})
    assert execute(auth, "SELECT count(*) FROM contract_snapshots WHERE version_id=%s", (second["id"],)) == [(1,)]


def test_deliverable_submission_revision_approval_and_no_release(auth):
    path = SUMMER + "/deliverables"
    items = request(auth, "GET", path, "cara")["deliverables"]
    target = items[1]
    submissions = path + f"/{target['id']}/submissions"
    request(auth, "POST", submissions, "riya", 404, json={"url": "https://example.test/draft"})
    request(auth, "POST", submissions, "cara", 422, json={"url": "javascript:alert(1)"})
    first = request(auth, "POST", submissions, "max", 201, json={"url": "https://example.test/draft"})
    assert first["submitted_via_manager_id"] == str(sid("manager:cara:max"))
    review = submissions + f"/{first['id']}/review"
    request(auth, "POST", review, "cara", 404, json={"decision": "approved"})
    request(auth, "POST", review, "olivia", 404, json={"decision": "approved"})
    request(auth, "POST", review, "riya", 201, json={"decision": "changes_requested", "comments": "Add a subtitle"})
    second = request(auth, "POST", submissions, "cara", 201, json={"url": "https://example.test/final"})
    request(auth, "POST", review, "riya", 409, json={"decision": "approved"})
    review = submissions + f"/{second['id']}/review"
    request(auth, "POST", review, "riya", 409, json={"decision": "changes_requested", "comments": "Another revision"})
    request(auth, "POST", review, "riya", 201, json={"decision": "approved"})
    history = request(auth, "GET", submissions, "riya")["submissions"]
    assert [(s["submission_no"], s["decision"]) for s in history] == [(2, "approved"), (1, "changes_requested")]
    assert execute(auth, "SELECT status FROM milestones WHERE id=%s", (target["milestone_id"],)) == [("ready_for_release",)]
    assert execute(auth, "SELECT count(*) FROM payment_releases WHERE milestone_id=%s", (target["milestone_id"],)) == [(0,)]


def test_contract_withdrawal_preserves_history_and_allows_a_replacement(auth):
    deal = open_deal(auth)
    path = deal + "/contracts"
    first = request(auth, "POST", path, "riya", 201, json=terms())
    version = f"{path}/{first['id']}"
    sent = request(auth, "POST", version + "/send", "riya")
    confirm(auth, path, "cara", sent, "accept", "creator")
    request(auth, "POST", version + "/withdraw", "cara", 404)
    assert request(auth, "POST", version + "/withdraw", "riya")["status"] == "withdrawn"
    assert request(auth, "GET", deal, "cara")["status"] == "negotiating"
    second = request(auth, "POST", path, "riya", 201, json=terms(2000))
    assert second["supersedes_version_id"] == first["id"]
    assert request(auth, "GET", version, "cara")["status"] == "withdrawn"
