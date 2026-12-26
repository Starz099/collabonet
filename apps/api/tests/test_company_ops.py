"""Company-side disputes (evidence files, pack PDF), received reviews, approval policy, calendar and portfolio.

Runs against the full demo seed. Storage is faked; nothing talks to R2.
"""
from datetime import datetime, timedelta, timezone

import pytest

from db.seed import sid
from modules.messaging import attachments
from tests.test_demo_workspace import ORG, demo, sql, step_up  # noqa: F401 - demo fixture and helpers
from tests.test_disputes_reviews import ISHA, TARA, execute

ORG_ID = sid("org")
PNG = {"filename": "chat.png", "mime_type": "image/png", "size_bytes": 1000}


class FakeS3:
    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://r2.test/{op}/{Params['Key']}?ttl={ExpiresIn}"

    def head_object(self, Bucket, Key):
        return {"ContentLength": 1000, "ContentType": "image/png", "ETag": "etag"}

    def copy_object(self, **kwargs):
        return {}


@pytest.fixture(autouse=True)
def storage(monkeypatch):
    monkeypatch.setattr(attachments, "storage", lambda: (FakeS3(), "bucket"))


def clean(demo, file_id):
    execute(demo, "UPDATE files SET scan_status='clean' WHERE id=%s", file_id)


def upload(demo, path, who, body=PNG):
    prepared = demo("POST", path + "/uploads", who, 201, json=body)
    assert prepared["url"].startswith("https://r2.test/put_object/")
    demo("POST", f"{path}/uploads/{prepared['id']}/complete", who)
    return prepared["id"]


# ---------------------------------------------------------------- disputes: evidence files and pack
def dispute_of(demo, deal=TARA):
    return demo("GET", f"/deals/{deal}/workspace", "aman")["dispute"]["id"]


def test_evidence_file_flow_and_rules_come_from_the_database(demo):
    dispute = dispute_of(demo)
    base = f"/deals/{TARA}/disputes/{dispute}/evidence"
    rules = demo("GET", "/upload-rules/dispute_evidence", "aman")
    assert rules["max_files"] == 25 and {"mime_type": "application/pdf", "max_mb": 25} in rules["types"]
    execute(demo, "UPDATE upload_rules SET max_mb=1 WHERE purpose='dispute_evidence' AND mime_type='image/png'")
    demo("POST", base + "/uploads", "aman", 422, json={**PNG, "size_bytes": 2 * 1024 ** 2})
    demo("POST", base + "/uploads", "aman", 422, json={**PNG, "mime_type": "text/html"})
    file_id = upload(demo, base, "aman")
    item = demo("POST", base + "/files", "aman", 201, json={"file_id": file_id, "note": "Chat screenshot"})
    assert item["kind"] == "file" and item["party"] == "brand" and item["file_name"] == "chat.png"
    demo("POST", base + "/files", "aman", 409, json={"file_id": file_id})  # an upload attaches once
    link = demo("POST", base + "/links", "aman", 201, json={"url": "https://example.com/proof", "note": "Brief"})
    assert link["kind"] == "link"
    demo("POST", base + "/links", "aman", 422, json={"url": "javascript:alert(1)"})
    listed = demo("GET", base, "tara")["evidence"]  # the creator sees the other side's evidence
    assert {"file", "link"} <= {e["kind"] for e in listed}
    demo("GET", f"{base}/{item['id']}/download", "aman", 404)  # not scanned yet
    clean(demo, file_id)
    assert demo("GET", f"{base}/{item['id']}/download", "tara")["url"].startswith("https://r2.test/get_object/")
    # the creator was told, and the file is audited
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='dispute.evidence_added' AND creator_id IS NOT NULL")[0][0] == 2


def test_evidence_permissions_and_window(demo):
    dispute = dispute_of(demo)
    base = f"/deals/{TARA}/disputes/{dispute}/evidence"
    demo("POST", base + "/uploads", "riya", 404, json=PNG)  # not her deal
    demo("GET", base, "riya", 404)
    demo("POST", base + "/uploads", "viewer", 404, json=PNG)  # read-only role
    foreign = upload(demo, base, "aman")
    execute(demo, "UPDATE disputes SET evidence_closes_at=now()-interval '1 hour' WHERE id=%s", dispute)
    demo("POST", base + "/uploads", "aman", 409, json=PNG)
    demo("POST", base + "/files", "aman", 409, json={"file_id": foreign})
    demo("POST", base + "/links", "aman", 409, json={"url": "https://example.com"})


def test_evidence_file_limit_is_a_database_setting(demo):
    dispute = dispute_of(demo)
    base = f"/deals/{TARA}/disputes/{dispute}/evidence"
    execute(demo, "UPDATE upload_purposes SET max_files=1 WHERE purpose='dispute_evidence'")
    demo("POST", base + "/uploads", "aman", 201, json=PNG)
    demo("POST", base + "/uploads", "aman", 409, json=PNG)


def test_dispute_pack_pdf_needs_the_permission_and_a_fresh_verification(demo):
    dispute = dispute_of(demo)
    path = f"/deals/{TARA}/disputes/{dispute}/pack"
    demo("POST", path, "olivia", 403, json={})
    demo("POST", path, "aman", 404, json={"step_up_event_id": step_up(demo, "aman", "dispute_action", "dispute", dispute)})
    demo("POST", path, "fiona", 404, json={"step_up_event_id": step_up(demo, "fiona", "dispute_action", "dispute", dispute)})
    proof = step_up(demo, "olivia", "dispute_action", "dispute", dispute)
    response = demo.http.post("/api/v1" + path, json={"step_up_event_id": proof}, headers={
        "Authorization": "Bearer " + demo.http.post("/api/v1/demo/session", json={"key": "olivia"}).json()["token"]})
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF-1.4") and b"Dispute pack" in response.content
    assert b"The food walk video was due" in response.content
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='dispute.pack_exported'")[0][0] == 1
    demo("POST", path, "olivia", 403, json={"step_up_event_id": proof})  # single use
    creator = step_up(demo, "tara", "dispute_action", "dispute", dispute)
    assert demo.http.post("/api/v1" + path, json={"step_up_event_id": creator}, headers={
        "Authorization": "Bearer " + demo.http.post("/api/v1/demo/session", json={"key": "tara"}).json()["token"]
    }).status_code == 200


# ---------------------------------------------------------------- reviews
def seeded_review(demo):
    return demo("GET", ORG + "/reviews", "olivia")


def test_received_reviews_reply_report_and_window(demo):
    listing = seeded_review(demo)
    assert listing["window_days"] == 14
    assert {r["code"] for r in listing["report_reasons"]} >= {"harassment", "other"}
    review = next(r for r in listing["reviews"] if r["deal_id"] == str(ISHA))
    assert review["rating"] == 4 and review["creator_name"] == "Isha Nair" and review["branch"] == "Mumbai"
    assert review["reply_body"] is None and "author" not in review
    # Opens the day the review is revealed and lasts review_window_days
    execute(demo, "UPDATE review_cycles SET revealed_at=now()-interval '2 days' WHERE deal_id=%s", ISHA)
    review = next(r for r in seeded_review(demo)["reviews"] if r["id"] == review["id"])
    assert review["window_open"] and review["can_reply"] and review["can_report"]
    path = f"{ORG}/reviews/{review['id']}"
    demo("PUT", path + "/reply", "viewer", 404, json={"body": "Thanks"})  # no reviews module
    demo("PUT", path + "/reply", "riya", 404, json={"body": "Thanks"})
    reply = demo("PUT", path + "/reply", "olivia", json={"body": "Thank you, Isha."})
    assert reply["reply_body"] == "Thank you, Isha." and reply["reply_by_name"] == "Olivia Owner"
    assert demo("PUT", path + "/reply", "olivia", json={"body": "Edited"})["reply_body"] == "Edited"
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='review.reply'")[0][0] == 1  # told once
    demo("POST", path + "/report", "viewer", 404, json={"reason_code": "other"})
    demo("POST", path + "/report", "olivia", 404, json={"reason_code": "unknown_reason"})
    reported = demo("POST", path + "/report", "olivia", 201, json={"reason_code": "false_claims", "details": "Not true"})
    assert reported["report_status"] == "open" and reported["can_report"] is False
    demo("POST", path + "/report", "olivia", 409, json={"reason_code": "other"})
    # a shorter window closes it; the days come from org_settings
    execute(demo, "UPDATE org_settings SET review_window_days=1 WHERE org_id=%s", ORG_ID)
    closed = next(r for r in seeded_review(demo)["reviews"] if r["id"] == review["id"])
    assert closed["window_open"] is False and closed["can_reply"] is False
    demo("PUT", path + "/reply", "olivia", 409, json={"body": "Late"})


def test_reviews_are_branch_scoped_and_awaiting_lists_open_cycles(demo):
    demo("GET", ORG + "/reviews", "viewer", 404)
    demo("GET", ORG + "/reviews", "riya", 404)
    demo("GET", ORG + "/reviews", "branch-manager")
    awaiting = demo("GET", ORG + "/reviews/awaiting", "riya")
    assert awaiting["window_days"] == 14
    assert any(d["id"] == str(sid("deal:dispute:zoya")) for d in awaiting["awaiting"])
    assert all(d["can_submit"] is True for d in awaiting["awaiting"])
    demo("GET", ORG + "/reviews/awaiting", "viewer", 404)


# ---------------------------------------------------------------- approval policy
def test_policy_defaults_edit_and_routing_by_amount(demo):
    policy = demo("GET", ORG + "/approval-policy", "olivia")
    assert policy["can_edit"] is True and policy["approvals_enabled"] is False
    types = {t["approval_type"]: t for t in policy["types"]}
    assert set(types) == {"brief_publish", "event_publish", "contract_send", "release_second_approval"}
    assert types["event_publish"]["amount_based"] is False and types["brief_publish"]["customized"] is False
    assert demo("GET", ORG + "/approval-policy", "branch-manager")["can_edit"] is False
    demo("GET", ORG + "/approval-policy", "riya", 404)
    body = {"approvals_enabled": True, "types": [
        {"approval_type": "brief_publish", "enabled": True, "threshold_amount": "50000", "escalation_amount": "200000"}]}
    demo("PUT", ORG + "/approval-policy", "olivia", 403, json=body)  # needs a fresh verification
    proof = lambda who: step_up(demo, who, "role_change", "organization", ORG_ID)  # noqa: E731
    demo("PUT", ORG + "/approval-policy", "riya", 404, json={**body, "step_up_event_id": proof("riya")})
    saved = demo("PUT", ORG + "/approval-policy", "olivia", json={**body, "step_up_event_id": proof("olivia")})
    brief = next(t for t in saved["types"] if t["approval_type"] == "brief_publish")
    assert saved["approvals_enabled"] is True and brief["customized"] and float(brief["threshold_amount"]) == 50000
    demo("PUT", ORG + "/approval-policy", "olivia", 422, json={"types": [
        {"approval_type": "brief_publish", "enabled": True, "threshold_amount": "9", "escalation_amount": "1"}],
        "step_up_event_id": proof("olivia")})
    demo("PUT", ORG + "/approval-policy", "olivia", 409, json={"types": [
        {"approval_type": "event_publish", "enabled": True, "threshold_amount": "5"}],
        "step_up_event_id": proof("olivia")})
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='approvals.policy_changed'")[0][0] == 1

    # Above the escalation amount only a company-wide approver (or the owner) may decide.
    requester = sql(demo, "SELECT id FROM org_members WHERE user_id=%s AND org_id=%s", sid("user:riya"), ORG_ID)[0][0]
    for amount in (100000, 300000):
        execute(demo, """
            INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,requested_by_member_id,
                amount,currency,reason,required_permission)
            VALUES (%s,%s,'brief_publish','brief',gen_random_uuid(),%s,%s,'INR','test','org.approvals.brief_publish.decide')
            """, ORG_ID, sid("branch:mum"), requester, amount)

    def decidable(who):
        return {float(a["amount"]): a["can_decide"] for a in demo("GET", ORG + "/approvals", who)["approvals"]
                if a["type"] == "brief_publish" and float(a["amount"]) in (100000.0, 300000.0)}

    assert decidable("olivia") == {100000.0: True, 300000.0: True}
    branch = decidable("branch-manager")
    assert branch.get(100000.0) is True and branch.get(300000.0, False) is False


# ---------------------------------------------------------------- calendar
def test_calendar_edit_follows_permissions_and_kind_rules(demo):
    kinds = demo("GET", ORG + "/calendar/kinds", "riya")
    assert kinds["can_create"] is True and kinds["can_edit"] is True
    assert {k["kind"]: k["user_editable"] for k in kinds["kinds"]}["manual"] is True
    assert {k["kind"]: k["user_editable"] for k in kinds["kinds"]}["event"] is False
    starts = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    entry = demo("POST", ORG + "/calendar", "riya", 201, json={"title": "Review moodboard", "starts_at": starts})
    path = f"{ORG}/calendar/{entry['id']}"
    edited = demo("PATCH", path, "riya", json={"title": "Review moodboard v2", "all_day": True})
    assert edited["title"] == "Review moodboard v2" and edited["all_day"] is True and edited["updated_at"]
    assert edited["can_edit"] is True and edited["kind_label"] == "Task"
    demo("PATCH", path, "riya", 409, json={"ends_at": "2001-01-01T00:00:00Z"})
    demo("PATCH", path, "riya", 409, json={"title": None})
    demo("PATCH", path, "riya", 422, json={"unknown": 1})
    demo("PATCH", path, "viewer", 404, json={"title": "Nope"})       # a read-only role cannot edit
    demo("PATCH", path, "aman", 404, json={"title": "Nope"})         # marketing is branch scoped: another branch
    # moving it to a branch needs the right to edit there
    demo("PATCH", path, "riya", 404, json={"branch_id": str(sid("branch:del"))})
    other = sql(demo, "SELECT id FROM calendar_entries WHERE title='Shortlist winter creators'")[0][0]
    demo("PATCH", f"{ORG}/calendar/{other}", "riya", json={"title": "Shortlist winter creators!"})
    # system rows follow their deal, brief or event
    execute(demo, "UPDATE calendar_entries SET kind='event',event_id=(SELECT id FROM events LIMIT 1) WHERE id=%s", entry["id"])
    demo("PATCH", path, "olivia", 409, json={"title": "Nope"})
    # listing and adding tasks now need the calendar permissions
    demo("GET", ORG + "/calendar", "fiona")
    demo("POST", ORG + "/calendar", "viewer", 404, json={"title": "Nope", "starts_at": starts})
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='calendar.entry_edited'")[0][0] == 2


# ---------------------------------------------------------------- portfolio
def test_portfolio_is_a_draft_until_published(demo):
    base = ORG + "/portfolio"
    view = demo("GET", base, "olivia")
    assert view["draft"] is True and view["can"]["publish"] and {k["kind"] for k in view["kinds"]} >= {"gallery", "case_study"}
    assert view["upload_rules"]["max_files"] == 60
    demo("PATCH", base + "/basics", "riya", 404, json={"tagline": "x"})
    edited = demo("PATCH", base + "/basics", "olivia", json={"tagline": "Drinks, made well", "website_url": "https://lumen.example"})
    assert edited["basics"]["tagline"] == "Drinks, made well" and edited["has_changes"] is True
    demo("PATCH", base + "/basics", "olivia", 422, json={"website_url": "ftp://nope"})
    # the public page is unchanged until publish
    assert sql(demo, "SELECT tagline FROM organizations WHERE id=%s", ORG_ID)[0][0] != "Drinks, made well"
    logo = upload(demo, base, "olivia")
    assert demo("PATCH", base + "/basics", "olivia", json={"logo_file_id": logo})["logo"]["name"] == "chat.png"
    gallery = demo("POST", base + "/sections", "olivia", 201, json={"kind": "gallery", "title": "Gallery"})
    demo("POST", base + "/sections", "olivia", 409, json={"kind": "gallery", "title": "Second"})
    photo = upload(demo, base, "olivia")
    added = demo("POST", f"{base}/sections/{gallery['id']}/media", "olivia", 201, json={"file_id": photo, "caption": "Launch"})
    assert added["section"]["media"][0]["state"] == "new"
    demo("POST", f"{base}/sections/{gallery['id']}/media", "olivia", 409, json={"file_id": photo})
    # a viewer sees only what is published
    assert demo("GET", base, "fiona")["draft"] is False
    published = demo("POST", base + "/publish", "olivia")
    assert published["has_changes"] is False and published["skipped"] == []
    assert sql(demo, "SELECT tagline,logo_file_id FROM organizations WHERE id=%s", ORG_ID)[0] == ("Drinks, made well", __import__("uuid").UUID(logo))
    page = demo("GET", base, "fiona")
    assert page["basics"]["tagline"] == "Drinks, made well"
    assert [s["media"][0]["state"] for s in page["sections"] if s["kind"] == "gallery"] == ["published"]
    # editing a live section is a draft too; removing media waits for publish
    demo("PATCH", f"{base}/sections/{gallery['id']}", "olivia", json={"title": "Our work"})
    assert next(s for s in demo("GET", base, "fiona")["sections"] if s["id"] == gallery["id"])["title"] == "Gallery"
    media_id = added["id"]
    demo("DELETE", f"{base}/sections/{gallery['id']}/media/{media_id}", "olivia")
    assert demo("GET", base, "olivia")["has_changes"] is True
    demo("POST", base + "/publish", "fiona", 404)
    after = demo("POST", base + "/publish", "olivia")
    gallery_after = next(s for s in after["sections"] if s["id"] == gallery["id"])
    assert gallery_after["title"] == "Our work" and gallery_after["media"] == []
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='portfolio.published'")[0][0] == 2


def test_portfolio_permissions_follow_the_section_kind(demo):
    base = ORG + "/portfolio"
    mum, delhi = str(sid("branch:mum")), str(sid("branch:del"))
    demo("POST", base + "/sections", "branch-manager", 404, json={"kind": "gallery", "title": "G"})
    own = demo("POST", base + "/sections", "branch-manager", 201, json={"kind": "about", "branch_id": mum, "title": "About Mumbai"})
    demo("POST", base + "/sections", "branch-manager", 404, json={"kind": "about", "branch_id": delhi, "title": "About Delhi"})
    demo("POST", base + "/sections", "branch-manager", 409, json={"kind": "about", "title": "No branch"})
    demo("POST", base + "/sections", "olivia", 409, json={"kind": "about", "branch_id": mum, "title": "Second"})
    demo("PATCH", f"{base}/sections/{own['id']}", "branch-manager", json={"body": "Mumbai office"})
    demo("PATCH", f"{base}/sections/{own['id']}", "viewer", 404, json={"body": "x"})
    demo("POST", base + "/publish", "branch-manager", 404)  # publishing is company-wide
    demo("PATCH", base + "/basics", "branch-manager", 404, json={"tagline": "x"})
    demo("DELETE", f"{base}/sections/{own['id']}", "branch-manager")
    assert sql(demo, "SELECT count(*) FROM org_portfolio_sections WHERE id=%s", own["id"])[0][0] == 0
    execute(demo, "UPDATE portfolio_section_kinds SET max_sections=5 WHERE kind='about'")
    demo("POST", base + "/sections", "olivia", 201, json={"kind": "about", "branch_id": mum, "title": "A"})
    demo("POST", base + "/sections", "olivia", 201, json={"kind": "about", "branch_id": mum, "title": "B"})


def test_case_study_needs_creator_consent_to_publish(demo):
    base = ORG + "/portfolio"
    isha = str(sql(demo, "SELECT creator_id FROM deals WHERE id=%s", ISHA)[0][0])
    nobody = str(sid("creator:cara"))
    demo("POST", base + "/sections", "olivia", 409, json={"kind": "case_study", "title": "Cara", "creator_id": nobody})
    study = demo("POST", base + "/sections", "olivia", 201, json={
        "kind": "case_study", "title": "Monsoon Getaway", "body": "A travel reel series.", "creator_id": isha})
    assert study["creator"]["consent_status"] == "pending"
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='portfolio.consent_requested'")[0][0] == 1
    skipped = demo("POST", base + "/publish", "olivia")["skipped"]
    assert skipped == [{"id": study["id"], "reason": "creator_consent_pending"}]
    assert not [s for s in demo("GET", base, "fiona")["sections"] if s["id"] == study["id"]]
    demo("POST", f"/creators/{isha}/portfolio-consents/{study['id']}", "cara", 404, json={"decision": "granted"})
    demo("POST", f"/creators/{isha}/portfolio-consents/{study['id']}", "isha", 200, json={"decision": "granted"})
    assert demo("POST", base + "/publish", "olivia")["skipped"] == []
    assert [s["state"] for s in demo("GET", base, "fiona")["sections"] if s["id"] == study["id"]] == ["published"]
    demo("POST", f"/creators/{isha}/portfolio-consents/{study['id']}", "isha", 404, json={"decision": "declined"})


def test_pdf_writer_paginates_and_escapes():
    from modules.workspace import pdf
    document = pdf.build([("h1", "Title (draft)"), *[("body", f"Line {i} with a \\ backslash and caf\u00e9") for i in range(120)]])
    assert document.startswith(b"%PDF-1.4") and document.rstrip().endswith(b"%%EOF")
    assert document.count(b"/Type /Page ") >= 2 and b"Title \\(draft\\)" in document
