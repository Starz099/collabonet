"""Phase 7: manager contact lock, one route per brief, outreach rules, handoff inbox and the scheduled job."""
from concurrent.futures import ThreadPoolExecutor

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401
from tests.test_workspace import ORG, execute, request

ESHA, DEV = sid("creator:esha"), sid("creator:dev")
RULES = ORG + "/outreach-rules"


def claim_path(creator):
    return ORG + f"/outreach/{creator}/claim"


def share_manager(auth, *creators):
    """Give these creators the same manager as Cara (Max)."""
    for creator in creators:
        role = execute(auth, "INSERT INTO creator_roles(creator_id,name) VALUES (%s,'Shared') RETURNING id",
                       (creator,))[0][0]
        execute(auth, """
            INSERT INTO creator_managers(creator_id,manager_user_id,invited_email,role_id,status,accepted_at,
                verified_at,invited_by_user_id)
            SELECT c.id,u.id,u.email,%s,'active',now(),now(),c.owner_user_id FROM users u, creators c
            WHERE u.id=%s AND c.id=%s
            """, (role, sid("user:max"), creator))


def release_all(auth):
    execute(auth, "UPDATE invitations SET status='withdrawn' WHERE status='invited'")
    execute(auth, "UPDATE outreach_claims SET released_at=now(),release_reason='manual' WHERE released_at IS NULL")


def test_rules_are_read_from_the_database_and_validated(auth):
    body = request(auth, "GET", RULES, "olivia")
    assert body["rules"]["claim_lock_minutes"] == 30 and body["rules"]["manager_contact_lock"] == "strict"
    assert body["lock_modes"] == ["strict", "warn", "off"] and body["can_edit"]
    saved = request(auth, "PATCH", RULES, "olivia",
                    json={"claim_lock_minutes": 45, "owner_inactive_days": 10, "manager_contact_lock": "warn"})
    assert saved["rules"]["claim_lock_minutes"] == 45 and saved["rules"]["manager_contact_lock"] == "warn"
    assert request(auth, "GET", RULES, "olivia")["rules"]["owner_inactive_days"] == 10
    request(auth, "PATCH", RULES, "olivia", 422, json={"owner_inactive_warning_days": 10})
    request(auth, "PATCH", RULES, "olivia", 422, json={"claim_lock_minutes": 0})
    request(auth, "PATCH", RULES, "olivia", 422, json={"manager_contact_lock": "loose"})
    request(auth, "PATCH", RULES, "cara", 404, json={"claim_lock_minutes": 5})
    release_all(auth)
    row = request(auth, "POST", claim_path(ESHA), "riya", json={})
    minutes = execute(auth, "SELECT extract(epoch FROM claim_expires_at-claimed_at)/60 FROM outreach_claims WHERE id=%s",
                      (row["claim_id"],))[0][0]
    assert round(minutes) == 45


def test_manager_lock_strict_warn_off_and_status_chip(auth):
    share_manager(auth, ESHA)  # Riya already holds Cara, who Max manages too
    refused = request(auth, "POST", claim_path(ESHA), "aman", 409, json={})
    assert "manager" in refused["detail"]
    assert request(auth, "GET", ORG + f"/outreach/{ESHA}", "aman")["chip"] == "manager_in_contact"
    contacts = request(auth, "GET", ORG + "/relationships", "aman")["manager_contacts"]
    assert [c["creator_id"] for c in contacts] == [str(ESHA)]
    # The colleague who already talks to the manager is not blocked by their own contact.
    assert request(auth, "POST", claim_path(ESHA), "riya", json={})["manager_contact"] is None
    request(auth, "DELETE", claim_path(ESHA), "riya")
    request(auth, "PATCH", RULES, "olivia", json={"manager_contact_lock": "warn"})
    warned = request(auth, "POST", claim_path(ESHA), "aman", json={})
    assert warned["manager_contact"]["owner_name"]
    request(auth, "DELETE", claim_path(ESHA), "aman")
    request(auth, "PATCH", RULES, "olivia", json={"manager_contact_lock": "off"})
    assert request(auth, "POST", claim_path(ESHA), "aman", json={})["manager_contact"] is None
    assert request(auth, "GET", ORG + "/relationships", "aman")["manager_contacts"] == []


def test_delegation_lifts_the_manager_lock_after_the_owner_approves(auth):
    share_manager(auth, ESHA)
    handoffs = ORG + f"/outreach/{ESHA}/handoff-requests"
    campaign = str(sid("brief:monsoon"))  # Aman's branch
    request(auth, "POST", handoffs, "aman", 409, json={"kind": "handoff"})
    asked = request(auth, "POST", handoffs, "aman", 201,
                    json={"kind": "delegation", "target": "brief", "campaign_id": campaign})
    inbox = request(auth, "GET", ORG + "/handoff-requests", "riya")["incoming"]
    assert [r["id"] for r in inbox] == [asked["id"]] and inbox[0]["campaign_title"]
    assert request(auth, "GET", ORG + "/handoff-requests", "aman")["incoming"] == []
    request(auth, "POST", handoffs + f"/{asked['id']}/decision", "riya", json={"decision": "approved"})
    claimed = request(auth, "POST", claim_path(ESHA), "aman", json={"target": "brief", "campaign_id": campaign})
    assert claimed["granted"]
    assert request(auth, "GET", ORG + "/handoff-requests", "aman")["outgoing"][0]["status"] == "approved"


def test_owner_can_refuse_from_the_inbox(auth):
    handoffs = ORG + f"/outreach/{sid('creator:cara')}/handoff-requests"
    asked = request(auth, "POST", handoffs, "aman", 201, json={"kind": "handoff", "reason": "Delhi launch"})
    request(auth, "POST", handoffs + f"/{asked['id']}/decision", "aman", 404, json={"decision": "approved"})
    decided = request(auth, "POST", handoffs + f"/{asked['id']}/decision", "riya",
                      json={"decision": "rejected", "note": "Mid campaign"})
    assert decided["status"] == "rejected"
    assert request(auth, "GET", ORG + "/handoff-requests", "riya")["incoming"] == []


def test_two_simultaneous_claims(auth):
    release_all(auth)
    http, headers, _ = auth

    def race(pairs):
        with ThreadPoolExecutor(2) as pool:
            return list(pool.map(lambda p: http.post("/api/v1" + claim_path(p[1]), headers=headers(p[0]), json={}),
                                 pairs))

    for _ in range(3):  # the same creator: one wins
        codes = sorted(r.status_code for r in race([("riya", ESHA), ("aman", ESHA)]))
        assert codes == [200, 409]
        assert execute(auth, "SELECT count(*) FROM outreach_claims WHERE creator_id=%s AND released_at IS NULL",
                       (ESHA,))[0][0] == 1
        release_all(auth)
    share_manager(auth, ESHA, DEV)  # two creators, one manager: still one wins
    for _ in range(3):
        codes = sorted(r.status_code for r in race([("riya", ESHA), ("aman", DEV)]))
        assert codes == [200, 409]
        release_all(auth)


def test_one_route_per_brief_and_creator(auth):
    release_all(auth)
    execute(auth, "UPDATE users SET neon_auth_subject='esha' WHERE id=%s", (sid("user:esha"),))
    brief = str(sid("brief:summer"))
    path = f"/creators/{ESHA}/applications"
    invite = {"creator_id": str(ESHA), "target": "brief", "campaign_id": brief}
    applied = request(auth, "POST", path, "esha", 201, json={"brief_id": brief, "pitch": "I would like this one"})
    assert "applied" in request(auth, "POST", ORG + "/invitations", "riya", 409, json=invite)["detail"]
    request(auth, "POST", path + f"/{applied['id']}/withdraw", "esha")
    request(auth, "POST", ORG + "/invitations", "riya", 201, json=invite)
    refused = request(auth, "POST", path, "esha", 409, json={"brief_id": brief, "pitch": "Again"})
    assert "invitation" in refused["detail"]


def job(auth, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    http = auth[0]
    assert http.post("/internal/jobs/outreach", headers={"X-Cron-Secret": "wrong"}).status_code == 401
    response = http.post("/internal/jobs/outreach", headers={"X-Cron-Secret": "s3cret"})
    assert response.status_code == 200, response.text
    return response.json()


def test_job_expires_warns_releases_and_escalates(auth, monkeypatch):
    release_all(auth)
    soft = request(auth, "POST", claim_path(ESHA), "riya", json={})["claim_id"]
    execute(auth, "UPDATE outreach_claims SET claim_expires_at=now()-interval '1 minute' WHERE id=%s", (soft,))
    assert job(auth, monkeypatch)["expired_claims"] == 1

    idle = request(auth, "POST", claim_path(DEV), "riya", json={})["claim_id"]
    execute(auth, """UPDATE outreach_claims SET state='engaged',engaged_at=now(),
                     last_owner_activity_at=now()-interval '5 days 1 hour' WHERE id=%s""", (idle,))
    handoffs = ORG + f"/outreach/{DEV}/handoff-requests"
    asked = request(auth, "POST", handoffs, "aman", 201, json={"kind": "handoff"})
    execute(auth, "UPDATE outreach_handoff_requests SET due_at=now()-interval '1 minute' WHERE id=%s", (asked["id"],))
    first = job(auth, monkeypatch)
    assert (first["warned"], first["released_idle"], first["escalated"]) == (1, 0, 1)
    again = job(auth, monkeypatch)
    assert (again["warned"], again["released_idle"], again["escalated"]) == (0, 0, 0)
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='outreach.inactive_warning'")[0][0] == 1
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='handoff.escalated'")[0][0] >= 1

    # A holder of the escalation permission decides, and the decision is logged as escalated.
    assert [r["id"] for r in request(auth, "GET", ORG + "/handoff-requests", "olivia")["incoming"]] == [asked["id"]]
    request(auth, "POST", handoffs + f"/{asked['id']}/decision", "olivia", json={"decision": "approved"})
    assert execute(auth, "SELECT kind::text FROM outreach_claim_transfers WHERE handoff_request_id=%s",
                   (asked["id"],)) == [("escalated_decision",)]

    # Day 7, with the warning sent two days earlier.
    execute(auth, """UPDATE outreach_claims SET last_owner_activity_at=now()-interval '7 days 1 hour',
                     inactivity_warning_sent_at=now()-interval '2 days 1 hour' WHERE id=%s""", (idle,))
    assert job(auth, monkeypatch)["released_idle"] == 1
    assert execute(auth, "SELECT release_reason::text FROM outreach_claims WHERE id=%s", (idle,)) == [("owner_inactive",)]
