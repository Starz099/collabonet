"""A new company owner (zero roles) drafts, lists and publishes a brief and an event with the web form payloads."""
import psycopg

from tests.test_demo_workspace import demo  # noqa: F401 - fixture


def owner_org(demo):
    created = demo("POST", "/demo/workspaces", "olivia", 201,
                   json={"key": "new.brand_1", "kind": "brand", "name": "New Brand"})
    ws = next(w for w in created["user"]["workspaces"] if w["name"] == "New Brand")
    org = f"/organizations/{ws['id']}"
    branches = demo("GET", org + "/membership", "new.brand_1")["organization"]["branches"]
    return org, {b["name"]: b["id"] for b in branches}


def test_new_owner_drafts_and_publishes_brief(demo):
    org, branch_ids = owner_org(demo)
    body = {  # what BRIEF_SAVE in apps/web/src/features/workspace/actions.js sends with the editor defaults
        "title": "Launch", "description": "Two reels", "budget_amount": "20000", "deadline": "2030-01-10T18:29:00.000Z",
        "branch_id": branch_ids.get("Main"), "platforms": ["instagram"], "genres": ["Food & Beverage"],
        "deliverables": [{"title": "2 reels"}], "required_creator_count": 1,
        "compensation": "paid", "location_mode": None, "location_city": None, "language": None,
    }
    brief = demo("POST", org + "/briefs", "new.brand_1", 201, json=body)
    assert brief["status"] == "draft"
    listed = demo("GET", org + "/briefs", "new.brand_1")["briefs"]
    assert [b["id"] for b in listed] == [brief["id"]]
    assert demo("POST", org + f"/briefs/{brief['id']}/publish", "new.brand_1", json={})["status"] == "open"


def test_owner_publishes_a_brief_stuck_on_their_own_approval_request(demo):
    """Before the fix the owner's cap was their approval limit (0), so publishing sent a request nobody could decide."""
    org, _ = owner_org(demo)
    body = {"title": "Old", "description": "x", "budget_amount": "5000", "deliverables": [{"title": "Reel"}]}
    brief = demo("POST", org + "/briefs", "new.brand_1", 201, json=body)
    with psycopg.connect(demo.url) as c:
        c.execute("UPDATE briefs SET budget_cap=0 WHERE id=%s", (brief["id"],))
        request = c.execute("""
            INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,requested_by_member_id,
                amount,currency,reason,required_permission)
            VALUES (%s,%s,'brief_publish','brief',%s,%s,5000,'INR','old','org.approvals.brief_publish.decide') RETURNING id
            """, (brief["org_id"], brief["branch_id"], brief["id"], brief["owner_member_id"])).fetchone()[0]
        c.execute("UPDATE briefs SET approval_request_id=%s WHERE id=%s", (request, brief["id"]))
    stuck = next(b for b in demo("GET", org + "/briefs", "new.brand_1")["briefs"] if b["id"] == brief["id"])
    assert stuck["status"] == "pending_approval"
    assert demo("POST", org + f"/briefs/{brief['id']}/publish", "new.brand_1", json={})["status"] == "open"
    with psycopg.connect(demo.url) as c:
        assert c.execute("SELECT status::text FROM approval_requests WHERE id=%s", (request,)).fetchone()[0] == "cancelled"


def test_new_owner_drafts_and_publishes_event(demo):
    org, branch_ids = owner_org(demo)
    body = {  # what EVENT_SAVE sends with the editor defaults
        "title": "Tasting", "mode": "walk_in", "starts_at": "2030-01-10T12:30:00.000Z", "ends_at": "2030-01-10T15:30:00.000Z",
        "venue_name": "Cafe", "capacity": 20, "requires_approval": True, "is_paid": False, "branch_id": branch_ids.get("Main"),
        "verified_creators_only": True, "min_followers": None, "venue_address": None, "online_url": None,
        "genres": [], "deliverables": [],
    }
    event = demo("POST", org + "/events", "new.brand_1", 201, json=body)
    assert event["status"] == "draft"
    listed = demo("GET", org + "/events", "new.brand_1")["events"]
    assert [e["id"] for e in listed] == [event["id"]]
    assert demo("POST", org + f"/events/{event['id']}/publish", "new.brand_1", json={})["status"] == "published"
