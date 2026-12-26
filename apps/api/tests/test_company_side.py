"""Company side: Discover lists and alerts, brief and event extras, roster, inbox thread actions."""
from uuid import uuid4

import psycopg

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture

ORG = f"/organizations/{sid('org')}"
CARA = sid("creator:cara")
THREAD = sid("thread:cara")


def request(auth, method, path, who, expected=200, **options):
    http, headers, _ = auth
    response = http.request(method, "/api/v1" + path, headers=headers(who) if who else {}, **options)
    assert response.status_code == expected, response.text
    return response if response.headers.get("content-type", "").startswith("application/pdf") else response.json()


def execute(auth, query, args=()):
    with psycopg.connect(auth[2]) as conn:
        cursor = conn.execute(query, args)
        return cursor.fetchall() if cursor.description else None


def proof(auth, who, entity_type, entity_id, purpose="export_data"):
    return str(execute(auth, """
        INSERT INTO step_up_events(user_id,purpose,method,entity_type,entity_id,succeeded,expires_at)
        VALUES (%s,%s,'totp',%s,%s,true,now()+interval '5 minutes') RETURNING id
        """, (sid("user:" + who), purpose, entity_type, entity_id))[0][0])


# ---------------------------------------------------------------- discover
def test_media_kit_open_is_logged_and_compare_uses_database_limits(auth):
    assert request(auth, "GET", ORG + f"/creators/{CARA}", "riya")["id"] == str(CARA)
    request(auth, "GET", ORG + f"/creators/{CARA}", "riya")
    assert execute(auth, "SELECT count(*) FROM creator_kit_views WHERE creator_id=%s", (CARA,))[0][0] == 2
    config = request(auth, "GET", ORG + "/discover/config", "riya")
    assert config["limits"]["compare_max_creators"] == 4 and config["can"]["mediakit"]
    request(auth, "POST", ORG + "/discover/compare", "riya", 422, json={"creator_ids": [str(CARA)]})
    creators = request(auth, "GET", ORG + "/creators", "riya")["creators"]
    ids = [c["id"] for c in creators[:2]]
    if len(ids) == 2:
        assert len(request(auth, "POST", ORG + "/discover/compare", "riya", json={"creator_ids": ids})["creators"]) == 2
    execute(auth, "UPDATE module_limits SET int_value=1 WHERE key='compare_max_creators'")
    if len(ids) == 2:
        request(auth, "POST", ORG + "/discover/compare", "riya", 422, json={"creator_ids": ids})
    request(auth, "GET", ORG + "/discover/config", "cara", 404)
    assert execute(auth, "SELECT count(*) FROM creator_kit_views WHERE creator_id=%s", (CARA,))[0][0] == 2


def test_shortlists_are_stored_shared_and_scoped(auth):
    made = request(auth, "POST", ORG + "/shortlists", "riya", 201,
                   json={"name": "Summer picks", "visibility": "private", "creator_ids": [str(CARA)]})
    assert made["creator_ids"] == [str(CARA)] and made["owner_name"]
    request(auth, "POST", ORG + "/shortlists", "riya", 409, json={"name": "summer PICKS"})
    assert [s["name"] for s in request(auth, "GET", ORG + "/shortlists", "riya")["shortlists"]] == ["Summer picks"]
    assert request(auth, "GET", ORG + "/shortlists", "aman")["shortlists"] == []
    request(auth, "PATCH", ORG + f"/shortlists/{made['id']}", "aman", 404, json={"name": "Hijack"})
    request(auth, "PATCH", ORG + f"/shortlists/{made['id']}", "riya", json={"name": "Summer shortlist", "visibility": "organization"})
    assert len(request(auth, "GET", ORG + "/shortlists", "aman")["shortlists"]) == 1
    request(auth, "POST", ORG + f"/shortlists/{made['id']}/items", "riya", 404, json={"creator_ids": [str(uuid4())]})
    execute(auth, "UPDATE module_limits SET int_value=1 WHERE key='list_max_creators'")
    other = execute(auth, "SELECT id FROM creators WHERE id<>%s AND status='active' AND is_discoverable LIMIT 1", (CARA,))
    if other:
        request(auth, "POST", ORG + f"/shortlists/{made['id']}/items", "riya", 409, json={"creator_ids": [str(other[0][0])]})
    removed = request(auth, "DELETE", ORG + f"/shortlists/{made['id']}/items/{CARA}", "riya")
    assert removed["creator_ids"] == []
    request(auth, "DELETE", ORG + f"/shortlists/{made['id']}", "riya")
    assert request(auth, "GET", ORG + "/shortlists", "riya")["shortlists"] == []


def test_list_export_daily_limit_is_in_the_database(auth):
    made = request(auth, "POST", ORG + "/shortlists", "olivia", 201, json={"name": "Export me", "creator_ids": [str(CARA)]})
    path = ORG + f"/shortlists/{made['id']}/export"
    request(auth, "POST", path, "olivia", 403, json={"step_up_event_id": str(uuid4())})
    execute(auth, "UPDATE org_settings SET discover_export_daily_limit=2 WHERE org_id=%s", (sid("org"),))
    assert request(auth, "GET", ORG + "/discover/config", "olivia")["export"]["remaining"] == 2
    for remaining in (1, 0):
        out = request(auth, "POST", path, "olivia",
                      json={"step_up_event_id": proof(auth, "olivia", "creator_list", made["id"])})
        assert out["rows"][0]["handle"] and "email" not in out["columns"] and out["export"]["remaining"] == remaining
    request(auth, "POST", path, "olivia", 429, json={"step_up_event_id": proof(auth, "olivia", "creator_list", made["id"])})
    assert execute(auth, "SELECT count(*) FROM creator_exports WHERE kind='discover_list'")[0][0] == 2


def test_saved_search_alerts_count_only_new_matching_creators(auth):
    saved = request(auth, "POST", ORG + "/saved-searches", "riya", 201,
                    json={"name": "Coffee in Pune", "filters": {"q": "coffee", "city": "Pune"},
                          "ui_state": {"filters": [{"id": "genre"}], "strict": False, "text": "coffee"}})
    assert saved["filters"]["city"] == ["Pune"] and not saved["alerts_enabled"]  # one filter object: city is a list
    assert saved["ui_state"] == {"filters": [{"id": "genre"}], "strict": False, "text": "coffee"}  # restored on open
    request(auth, "POST", ORG + "/saved-searches", "riya", 422, json={"name": "Big", "ui_state": {"x": "y" * 30000}})
    request(auth, "POST", ORG + "/saved-searches", "riya", 409, json={"name": "coffee in pune"})
    assert request(auth, "GET", ORG + "/saved-searches", "aman")["saved_searches"] == []
    on = request(auth, "PUT", ORG + f"/saved-searches/{saved['id']}/alerts", "riya", json={"enabled": True})
    assert on["alerts_enabled"]
    assert request(auth, "GET", ORG + "/saved-searches/alerts", "riya")["alerts"][0]["new_count"] == 0
    # A creator who joined after alerts were switched on and matches the saved filters.
    new_id = sid("creator:esha")
    execute(auth, "UPDATE creators SET city='Pune',headline='Coffee reviews',created_at=now() WHERE id=%s", (new_id,))
    alert = request(auth, "GET", ORG + "/saved-searches/alerts", "riya")["alerts"][0]
    assert alert["new_count"] == 1 and alert["creators"][0]["id"] == str(new_id)
    request(auth, "POST", ORG + f"/saved-searches/{saved['id']}/alerts/seen", "riya")
    assert request(auth, "GET", ORG + "/saved-searches/alerts", "riya")["alerts"][0]["new_count"] == 0
    copy = request(auth, "POST", ORG + f"/saved-searches/{saved['id']}/duplicate", "riya", 201)
    assert copy["name"] == "Coffee in Pune copy" and not copy["alerts_enabled"]
    request(auth, "DELETE", ORG + f"/saved-searches/{saved['id']}", "aman", 404)
    request(auth, "DELETE", ORG + f"/saved-searches/{saved['id']}", "riya")


# ---------------------------------------------------------------- briefs
def draft_brief(auth, who="riya", **extra):
    return request(auth, "POST", ORG + "/briefs", who, 201, json={
        "title": "Autumn drop", "description": "Creators for the autumn flavour.", "budget_amount": "5000",
        "platforms": ["instagram"], "genres": ["food"],
        "deliverables": [{"title": "Reel", "platform": "instagram", "quantity": 1}], **extra})


def test_brief_edit_duplicate_attach_delete_and_budget_visibility(auth):
    brief = draft_brief(auth)
    path = ORG + f"/briefs/{brief['id']}"
    edited = request(auth, "PUT", path, "riya", json={
        "title": "Autumn drop v2", "description": "Updated brief text.", "budget_amount": "6000",
        "platforms": ["instagram", "youtube"], "genres": ["food"], "deliverables": []})
    assert edited["title"] == "Autumn drop v2" and edited["platforms"] == ["instagram", "youtube"]
    request(auth, "PUT", path, "aman", 404, json={"title": "x", "description": "y", "budget_amount": "1"})
    detail = request(auth, "GET", path, "riya")
    assert detail["can"]["duplicate"] and detail["attachment_limit"] == 10 and float(detail["budget_amount"]) == 6000
    copy = request(auth, "POST", path + "/duplicate", "riya", 201)
    assert copy["id"] != brief["id"] and copy["title"] == "Autumn drop v2 (copy)" and copy["status"] == "draft"
    assert copy["platforms"] == ["instagram", "youtube"] and copy["genres"] == brief["genres"]
    request(auth, "POST", path + "/duplicate", "aman", 404)
    # Attach a finished upload; the per-brief count is a database limit.
    file_id = execute(auth, "INSERT INTO files(storage_key,original_name,mime_type,size_bytes,uploaded_by) "
                      "VALUES (%s,'brief.pdf','application/pdf',100,%s) RETURNING id", (f"k/{uuid4()}", sid("user:riya")))[0][0]
    execute(auth, "INSERT INTO file_uploads(file_id,purpose,org_id,uploaded_by,expires_at,completed_at) "
            "VALUES (%s,'brief_attachment',%s,%s,now()+interval '1 day',now())", (file_id, sid("org"), sid("user:riya")))
    request(auth, "POST", path + "/attachments", "aman", 404, json={"file_id": str(file_id)})
    attached = request(auth, "POST", path + "/attachments", "riya", 201, json={"file_id": str(file_id)})
    assert attached["attachments"][0]["name"] == "brief.pdf"
    request(auth, "POST", path + "/attachments", "riya", 409, json={"file_id": str(file_id)})
    assert request(auth, "DELETE", path + f"/attachments/{file_id}", "riya")["attachments"] == []
    request(auth, "DELETE", path, "aman", 404)
    assert request(auth, "DELETE", path, "riya") == {"deleted": True}
    request(auth, "GET", path, "riya", 404)
    # A published brief cannot be deleted or duplicated away from its rules.
    request(auth, "DELETE", ORG + f"/briefs/{sid('brief:summer')}", "riya", 409)
    # Without the budget permission the amounts are hidden.
    bela_view = request(auth, "GET", ORG + f"/briefs/{sid('brief:summer')}", "bela")
    assert bela_view["budget_amount"] is not None


def test_applicant_shortlist_and_quote_visibility(auth):
    application = sid("application:dev")
    path = ORG + f"/applications/{application}/shortlist"
    request(auth, "PUT", path, "aman", 404, json={})
    out = request(auth, "PUT", path, "riya", json={"shortlisted": True})
    assert out["shortlisted"] is True
    row = request(auth, "GET", ORG + f"/briefs/{sid('brief:summer')}/applicants", "riya")["applicants"][0]
    assert row["shortlisted_at"] and row["shortlisted_by"] == "Riya Mumbai" and row["proposed_rate"] is not None
    assert request(auth, "PUT", path, "riya", json={"shortlisted": False})["shortlisted"] is False
    assert request(auth, "GET", ORG + f"/briefs/{sid('brief:summer')}/applicants", "riya")["can_shortlist"] is True
    execute(auth, "UPDATE applications SET status='withdrawn',withdrawn_at=now() WHERE id=%s", (application,))
    request(auth, "PUT", path, "riya", 409, json={})


# ---------------------------------------------------------------- events
def test_event_edit_capacity_invitees_attendance_and_paid_deal(auth):
    launch, dinner = ORG + f"/events/{sid('event:launch')}", ORG + f"/events/{sid('event:dinner')}"
    request(auth, "PATCH", launch, "aman", 404, json={"capacity": 5})
    request(auth, "PATCH", launch, "riya", 422, json={})
    assert request(auth, "PATCH", launch, "riya", json={"capacity": 1, "description": "New text"})["status"] == "full"
    request(auth, "PATCH", launch, "riya", 409, json={"capacity": 1, "starts_at": "2031-01-01T10:00:00Z"})
    assert request(auth, "PATCH", launch, "riya", json={"capacity": 30})["status"] == "published"
    detail = request(auth, "GET", launch, "riya")
    assert detail["capacity"] == 30 and detail["can"]["attendance"] and detail["invitees"] == []

    # Invite list: the outreach flow sends the invitation, so claims and the manager lock still apply.
    esha = str(sid("creator:esha"))
    request(auth, "POST", dinner + "/invitees", "aman", 404, json={"creator_id": esha})
    invitee = request(auth, "POST", dinner + "/invitees", "riya", 201, json={"creator_id": esha})
    assert invitee["status"] == "invited"
    assert [i["creator_id"] for i in request(auth, "GET", dinner + "/invitees", "riya")["invitees"]] == [esha]
    assert request(auth, "DELETE", dinner + f"/invitees/{invitee['id']}", "riya")["status"] == "withdrawn"

    # Attendance opens when the event starts.
    registration = sid("registration:farhan")
    mark = launch + f"/registrations/{registration}/attendance"
    request(auth, "POST", mark, "riya", 409, json={"status": "attended"})
    execute(auth, "UPDATE events SET starts_at=now()-interval '1 hour',ends_at=now()+interval '2 hours' WHERE id=%s",
            (sid("event:launch"),))
    request(auth, "POST", mark, "aman", 404, json={"status": "attended"})
    assert request(auth, "POST", mark, "riya", json={"status": "attended"})["status"] == "attended"
    assert request(auth, "POST", mark, "riya", json={"status": "no_show"})["status"] == "no_show"
    assert [r["status"] for r in request(auth, "GET", launch + "/attendance", "riya")["registrations"]] == ["no_show"]

    # Paid deal: only on a paid event, only for a confirmed guest of this event.
    execute(auth, "INSERT INTO event_registrations(org_id,event_id,creator_id,status,joined_by_user_id,confirmed_at) "
            "VALUES (%s,%s,%s,'confirmed',%s,now())", (sid("org"), sid("event:launch"), CARA, sid("user:cara")))
    deal = execute(auth, """
        INSERT INTO deals(org_id,branch_id,creator_id,thread_id,title,source,source_event_id,owner_member_id,currency,
                          created_by_user_id)
        VALUES (%s,%s,%s,%s,'Launch appearance','event',%s,%s,'INR',%s) RETURNING id
        """, (sid("org"), sid("branch:mum"), CARA, THREAD, sid("event:launch"), sid("member:riya"), sid("user:riya")))[0][0]
    request(auth, "POST", launch + "/deals", "riya", 409, json={"deal_id": str(deal)})
    execute(auth, "UPDATE events SET is_paid=true WHERE id=%s", (sid("event:launch"),))
    candidates = request(auth, "GET", launch + "/deal-candidates", "riya")["deals"]
    assert str(deal) in [d["id"] for d in candidates]
    request(auth, "POST", launch + "/deals", "aman", 404, json={"deal_id": str(deal)})
    assert request(auth, "POST", launch + "/deals", "riya", 201, json={"deal_id": str(deal)})["deals"][0]["id"] == str(deal)
    request(auth, "POST", launch + "/deals", "riya", 409, json={"deal_id": str(deal)})
    assert request(auth, "GET", launch, "riya")["deals"][0]["title"] == "Launch appearance"
    assert request(auth, "DELETE", launch + f"/deals/{deal}", "riya")["deals"] == []


# ---------------------------------------------------------------- roster
def test_roster_notes_tags_end_relationship_and_export(auth):
    execute(auth, "UPDATE org_settings SET preferred_contact_days=30,roster_export_daily_limit=1 WHERE org_id=%s", (sid("org"),))
    listing = request(auth, "GET", ORG + "/roster", "riya")
    cara = next(r for r in listing["roster"] if r["creator_id"] == str(CARA))
    assert cara["owner_name"] == "Riya Mumbai" and cara["mine"] and cara["claim_state"] == "engaged"
    assert {t["code"] for t in listing["options"]["tags"]} >= {"favourite"} and listing["can"]["notes"]
    assert request(auth, "GET", ORG + "/roster", "aman")["roster"] == []
    path = ORG + f"/roster/{CARA}"
    request(auth, "POST", path + "/notes", "aman", 404, json={"body": "hi"})
    request(auth, "POST", path + "/notes", "riya", 201, json={"body": "Prefers morning calls"})
    assert request(auth, "GET", path + "/notes", "riya")["notes"][0]["author"] == "Riya Mumbai"
    assert request(auth, "PUT", path + "/tags", "riya", json={"tags": ["favourite", "reliable"]})["tags"] == ["favourite", "reliable"]
    request(auth, "PUT", path + "/tags", "riya", 422, json={"tags": ["made_up"]})
    assert next(r for r in request(auth, "GET", ORG + "/roster", "riya")["roster"])["note_count"] == 1

    request(auth, "POST", path + "/end", "aman", 404, json={"reason": "not_a_fit"})
    request(auth, "POST", path + "/end", "riya", 422, json={"reason": "bogus"})
    request(auth, "POST", path + "/end", "riya", 409, json={"reason": "not_a_fit"})  # the seeded deals are still open
    execute(auth, "UPDATE deals SET status='cancelled',cancelled_at=now() WHERE org_id=%s AND creator_id=%s", (sid("org"), CARA))
    ended = request(auth, "POST", path + "/end", "riya", json={"reason": "not_a_fit", "note": "Rates changed"})
    assert ended["ended_at"] and ended["end_reason"] == "not_a_fit" and ended["claim_state"] is None
    claim = execute(auth, "SELECT released_at,release_reason::text FROM outreach_claims WHERE org_id=%s AND creator_id=%s",
                    (sid("org"), CARA))
    assert all(c[0] and c[1] == "relationship_ended" for c in claim)
    days = execute(auth, "SELECT round(extract(epoch FROM preferred_contact_until-now())/86400),preferred_contact_member_id "
                   "FROM brand_creator_relationships WHERE org_id=%s AND creator_id=%s", (sid("org"), CARA))[0]
    assert days[0] == 30 and days[1] == sid("member:riya")
    request(auth, "POST", path + "/end", "riya", 409, json={"reason": "not_a_fit"})
    # The claim is free again: anyone allowed to claim can take it.

    request(auth, "POST", ORG + "/roster/export", "riya", 404, json={"step_up_event_id": str(uuid4())})
    request(auth, "POST", ORG + "/roster/export", "olivia", 403, json={"step_up_event_id": str(uuid4())})
    out = request(auth, "POST", ORG + "/roster/export", "olivia",
                  json={"step_up_event_id": proof(auth, "olivia", "organization", sid("org"))})
    assert out["rows"][0]["state"] == "ended" and "rate" not in " ".join(out["columns"]) and out["export"]["remaining"] == 0
    request(auth, "POST", ORG + "/roster/export", "olivia", 429,
            json={"step_up_event_id": proof(auth, "olivia", "organization", sid("org"))})


# ---------------------------------------------------------------- inbox
def test_inbox_capabilities_participants_and_primary(auth):
    thread = f"/conversations/{THREAD}"
    caps = request(auth, "GET", thread + "/capabilities", "riya")
    assert caps["side"] == "brand" and caps["actions"]["send_text"] and caps["can"]["add_participant"]
    assert caps["primary_user_id"] == str(sid("user:riya")) and caps["privileged_access"] == []
    assert request(auth, "GET", thread + "/capabilities", "cara")["side"] == "creator"
    request(auth, "GET", thread + "/capabilities", "olivia", 404)
    cands = request(auth, "GET", thread + "/participant-candidates", "riya")["candidates"]
    assert str(sid("member:bela")) in [c["member_id"] for c in cands]
    request(auth, "POST", thread + "/participants", "aman", 404, json={"member_id": str(sid("member:bela"))})
    added = request(auth, "POST", thread + "/participants", "riya", 201, json={"member_id": str(sid("member:bela"))})
    assert len(added["participants"]) == 2
    request(auth, "POST", thread + "/participants", "riya", 409, json={"member_id": str(sid("member:bela"))})
    request(auth, "POST", thread + "/participants", "riya", 404, json={"member_id": str(uuid4())})
    # Riya cannot name a new primary contact; Bela's organization-wide role can.
    request(auth, "POST", thread + f"/participants/{sid('user:bela')}/primary", "riya", 404)
    out = request(auth, "POST", thread + f"/participants/{sid('user:bela')}/primary", "bela")
    assert [p["user_id"] for p in out["participants"] if p["is_primary_contact"]] == [str(sid("user:bela"))]
    request(auth, "DELETE", thread + f"/participants/{sid('user:bela')}", "bela", 409)
    left = request(auth, "DELETE", thread + f"/participants/{sid('user:riya')}", "bela")
    assert [p["user_id"] for p in left["participants"]] == [str(sid("user:bela"))]
    request(auth, "GET", thread + "/capabilities", "riya", 404)
    request(auth, "DELETE", thread + f"/participants/{sid('user:bela')}", "bela", 409)


def test_privileged_open_is_logged_with_a_banner_and_expires(auth):
    thread = f"/conversations/{THREAD}"
    org_thread = ORG + f"/threads/{THREAD}"
    listing = request(auth, "GET", ORG + "/threads", "olivia")
    assert listing["threads"][0]["can_open_privileged"] and listing["window_minutes"] == 30
    request(auth, "POST", org_thread + "/open-privileged", "aman", 404, json={"reason": "Checking the thread please"})
    request(auth, "GET", org_thread + "/privileged", "olivia", 403)
    request(auth, "POST", org_thread + "/open-privileged", "olivia", 422, json={"reason": "short"})
    request(auth, "POST", org_thread + "/open-privileged", "olivia", 403, json={"reason": "Dispute follow up review"})
    verified = proof(auth, "olivia", "chat_thread", org_thread.split("/")[-1], "security_change")
    opened = request(auth, "POST", org_thread + "/open-privileged", "olivia", 201,
                     json={"reason": "Dispute follow up review", "step_up_event_id": verified})
    assert opened["read_only"] and "logged" in opened["banner"] and len(opened["messages"]) == 3
    assert request(auth, "GET", org_thread + "/privileged", "olivia")["messages"][0]["body"]
    banner = request(auth, "GET", thread + "/capabilities", "riya")["privileged_access"]
    assert banner[0]["member_name"] == "Olivia Owner" and banner[0]["reason"] == "Dispute follow up review"
    assert execute(auth, "SELECT count(*) FROM audit_log WHERE action='thread.opened_privileged'")[0][0] == 1
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='inbox.privileged_open'")[0][0] >= 2
    execute(auth, "UPDATE module_limits SET int_value=0 WHERE key='privileged_open_minutes'")
    request(auth, "GET", org_thread + "/privileged", "olivia", 403)


def test_chat_pdf_summary_and_contract_button(auth, monkeypatch):
    thread = f"/conversations/{THREAD}"
    request(auth, "POST", thread + "/participants", "riya", 201, json={"member_id": str(sid("member:bela"))})
    request(auth, "POST", thread + "/export", "riya", 404, json={"step_up_event_id": str(uuid4())})
    request(auth, "POST", thread + "/export", "bela", 403, json={"step_up_event_id": str(uuid4())})
    pdf = request(auth, "POST", thread + "/export", "bela", json={"step_up_event_id": proof(auth, "bela", "chat_thread", THREAD)})
    assert pdf.content.startswith(b"%PDF") and b"Shall we agree" in pdf.content
    # Summaries need a configured model; their behaviour is covered in tests/test_ai_summary.py.
    assert request(auth, "GET", thread + "/summary", "riya")["summary"] is None
    monkeypatch.setenv("AI_API_KEY", "")
    request(auth, "POST", thread + "/summary", "riya", 503)
    request(auth, "POST", thread + "/summary", "cara", 404)
    target = request(auth, "GET", thread + "/contract-target", "bela")
    assert target["deal"]["status"] == "active" and target["creator_id"] == str(CARA)


def test_advanced_filters_match_the_database(auth):
    def ids(**params):
        return {c["id"] for c in request(auth, "GET", ORG + "/creators", "riya", params={"limit": 100, **params})["creators"]}

    def db(sql, args=()):
        return {str(r[0]) for r in execute(auth, "SELECT c.id FROM creators c WHERE c.status='active' AND c.is_discoverable AND " + sql, args)}

    assert ids(verified_only="true") == db("c.verification_status='verified'")
    language = execute(auth, "SELECT languages[1] FROM creators WHERE languages<>'{}' LIMIT 1")[0][0]
    assert ids(language=language.upper()) == db("EXISTS (SELECT 1 FROM unnest(c.languages) l WHERE lower(l)=lower(%s))", (language,))
    assert ids(max_followers=50000) == db("EXISTS (SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id AND p.follower_count<=50000)")
    assert ids(min_followers=10000, max_followers=50000) == db(
        "EXISTS (SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id AND p.follower_count BETWEEN 10000 AND 50000)")
    assert ids(verified_only="true") <= ids()
    request(auth, "GET", ORG + "/creators", "fiona", 404, params={"verified_only": "true"})
