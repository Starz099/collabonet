"""Deal room, company side: administration, contract terms, deliverable files and money records."""
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from db.seed import sid
from modules.messaging import attachments
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture
from tests.test_workspace import SUMMER, confirm, execute, open_deal, request, terms


def step_up(auth, who, purpose, entity_type, entity_id):
    return str(execute(auth, """
        INSERT INTO step_up_events(user_id,purpose,method,entity_type,entity_id,succeeded,expires_at)
        VALUES (%s,%s,'totp',%s,%s,true,now()+interval '5 minutes') RETURNING id
        """, (sid("user:" + who), purpose, entity_type, entity_id))[0][0])


def test_config_comes_from_the_database_and_capabilities_follow_permissions(auth):
    config = request(auth, "GET", "/deal-room/config", "riya")
    assert config["max_exclusivity_days"] == 365 and "#ad" in config["disclosure_options"]
    assert config["assignable_participant_roles"] == ["approver", "watcher", "participant"]
    assert "deal_cancelled" in config["refund_reasons"]
    execute(auth, "UPDATE deal_room_settings SET max_exclusivity_days=90")
    assert request(auth, "GET", "/deal-room/config", "riya")["max_exclusivity_days"] == 90
    owner = request(auth, "GET", SUMMER + "/room/capabilities", "olivia")
    assert owner["party"] == "brand" and owner["can"]["owner_change"] and owner["can"]["refund_approve"]
    marketing = request(auth, "GET", SUMMER + "/room/capabilities", "riya")["can"]
    assert marketing["draft_create"] and not marketing["people_view"] and not marketing["owner_change"]
    assert not marketing["refund_approve"] and not marketing["ledger_view"]
    assert request(auth, "GET", SUMMER + "/room/capabilities", "bela")["can"]["people_view"]
    assert request(auth, "GET", SUMMER + "/room/capabilities", "cara")["party"] == "creator"
    request(auth, "GET", SUMMER + "/room/capabilities", "aman", 404)


def test_owner_backup_participants_people_and_activity(auth):
    request(auth, "GET", SUMMER + "/people", "cara", 404)
    request(auth, "GET", SUMMER + "/people", "riya", 404)
    people = request(auth, "GET", SUMMER + "/people", "bela")
    assert people["owner_member_id"] == str(sid("member:riya")) and people["candidates"]
    request(auth, "PUT", SUMMER + "/owners", "riya", 404, json={"backup_owner_member_id": str(sid("member:aman"))})
    request(auth, "PUT", SUMMER + "/owners", "olivia", 422, json={})
    request(auth, "PUT", SUMMER + "/owners", "bela", 409, json={"backup_owner_member_id": str(sid("member:riya"))})
    request(auth, "PUT", SUMMER + "/owners", "olivia", 422, json={"backup_owner_member_id": str(uuid4())})
    changed = request(auth, "PUT", SUMMER + "/owners", "olivia", json={
        "owner_member_id": str(sid("member:aman")), "backup_owner_member_id": str(sid("member:riya"))})
    assert changed["owner_member_id"] == str(sid("member:aman"))
    roles = {(p["role"], p["name"]) for p in request(auth, "GET", SUMMER + "/people", "olivia")["participants"]}
    assert sum(r == "owner" for r, _ in roles) == 1 and sum(r == "backup_owner" for r, _ in roles) == 1
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='deal.owner_changed' AND deal_id=%s",
                   (sid("deal:summer"),)) == [(2,)]
    added = request(auth, "POST", SUMMER + "/participants", "olivia", 201,
                    json={"member_id": str(sid("member:bela")), "role": "approver"})
    request(auth, "POST", SUMMER + "/participants", "olivia", 409,
            json={"member_id": str(sid("member:bela")), "role": "approver"})
    request(auth, "POST", SUMMER + "/participants", "olivia", 422,
            json={"member_id": str(sid("member:bela")), "role": "owner"})
    request(auth, "POST", SUMMER + "/participants", "fiona", 404,
            json={"member_id": str(sid("member:bela")), "role": "watcher"})
    request(auth, "DELETE", SUMMER + f"/participants/{added['id']}", "fiona", 404)
    assert request(auth, "DELETE", SUMMER + f"/participants/{added['id']}", "olivia") == {"removed": True}
    assert request(auth, "GET", SUMMER + "/people", "olivia")["candidates"]
    brand = request(auth, "GET", SUMMER + "/activity", "olivia")["activity"]
    assert {"deal.owner_changed", "deal.participant_added"} <= {row["action"] for row in brand}
    creator = request(auth, "GET", SUMMER + "/activity", "cara")["activity"]
    assert not {"deal.owner_changed", "deal.participant_added"} & {row["action"] for row in creator}
    request(auth, "GET", SUMMER + "/activity", "riya", 404)


def test_cancel_before_activation_only(auth):
    deal = open_deal(auth)
    request(auth, "POST", deal + "/cancel", "riya", 404, json={"reason": "No longer needed here"})
    request(auth, "POST", deal + "/cancel", "bela", 422, json={"reason": "short"})
    sent = request(auth, "POST", deal + "/contracts", "riya", 201, json=terms())
    request(auth, "POST", deal + f"/contracts/{sent['id']}/send", "riya")
    request(auth, "POST", deal + "/cancel", "olivia", 403, json={"reason": "Campaign was cancelled"})
    cancelled = request(auth, "POST", deal + "/cancel", "olivia", json={"reason": "Campaign was cancelled",
                        "step_up_event_id": step_up(auth, "olivia", "security_change", "deal", deal.split("/")[-1])})
    assert cancelled["status"] == "cancelled"
    assert execute(auth, "SELECT status FROM contract_versions WHERE id=%s", (sent["id"],)) == [("withdrawn",)]
    request(auth, "POST", deal + "/cancel", "olivia", 409, json={"reason": "Campaign was cancelled"})
    request(auth, "POST", SUMMER + "/cancel", "olivia", 409, json={"reason": "Campaign was cancelled"})


def test_contract_terms_limits_resolve_countersign_and_pdf(auth):
    deal = open_deal(auth)
    path = deal + "/contracts"
    full = {**terms(60000), "exclusivity_text": "No rival beverage brands", "exclusivity_days": 60,
            "disclosure_text": "Use #ad in the first line", "cancellation_fee_percent": 20,
            "cancellation_terms_text": "Fee applies after the shoot starts", "is_confidential": True}
    request(auth, "POST", path, "riya", 422, json={**full, "exclusivity_days": 366})
    request(auth, "POST", path, "riya", 422, json={**full, "cancellation_fee_percent": 51})
    request(auth, "POST", path, "riya", 422, json={**full, "disclosure_required": False})
    first = request(auth, "POST", path, "riya", 201, json=full)
    assert first["exclusivity_days"] == 60 and first["is_confidential"] is True
    assert first["disclosure_required"] is True and first["cancellation_fee_percent"] == 20
    plain = request(auth, "POST", path, "riya", 201, json=terms())
    assert plain["disclosure_required"] is True and plain["exclusivity_text"] is None and plain["is_confidential"] is False
    execute(auth, "UPDATE deal_room_settings SET default_disclosure_required=false")
    assert request(auth, "POST", path, "riya", 201, json=terms())["disclosure_required"] is False
    execute(auth, "UPDATE deal_room_settings SET default_disclosure_required=true")
    # Change requests are resolved in a later version by the party that wrote the version.
    execute(auth, "UPDATE org_settings SET approvals_enabled=false WHERE org_id=%s", (sid("org"),))
    draft = request(auth, "POST", path, "riya", 201, json={**full, "total_amount": 60000})
    request(auth, "POST", path + f"/{draft['id']}/send", "riya")
    changed = request(auth, "POST", path + f"/{draft['id']}/request-changes", "cara", json={
        "summary": "Shorter exclusivity", "items": [{"field_path": "exclusivity_days", "proposed_value": 30}]})
    change_id = changed["change_requests"][0]["id"]
    resolve = path + f"/{draft['id']}/change-requests/{change_id}/resolve"
    request(auth, "POST", resolve, "cara", 404, json={"resolved_in_version_id": draft["id"]})
    request(auth, "POST", resolve, "fiona", 404, json={"resolved_in_version_id": draft["id"]})
    request(auth, "POST", resolve, "riya", 404, json={"resolved_in_version_id": draft["id"]})
    request(auth, "POST", resolve, "bela", 409, json={"resolved_in_version_id": draft["id"]})
    later = request(auth, "POST", path, "riya", 201, json={**full, "total_amount": 60000, "exclusivity_days": 30})
    # Drafting from "changes requested" already resolves the request. A second call finds it closed.
    request(auth, "POST", resolve, "bela", 409, json={"resolved_in_version_id": later["id"]})
    request(auth, "GET", path + f"/{later['id']}/pdf", "bela", 404)
    # Sign with a second signature above the first signer's limit, then download the PDF.
    execute(auth, "UPDATE org_member_authority SET signing_limit=500 WHERE member_id=%s", (sid("member:bela"),))
    sent = request(auth, "POST", path + f"/{later['id']}/send", "riya")
    accepted = confirm(auth, path, "cara", sent, "accept", "creator")
    assert accepted["second_signature_required"] is False
    confirm(auth, path, "bela", accepted, "sign", "brand")
    confirm(auth, path, "cara", accepted, "sign", "creator")
    again = request(auth, "GET", path + f"/{later['id']}", "riya")
    assert again["second_signature_required"] is True
    execute(auth, """
        UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s
        """, (sid("member:fiona"),))
    signed = confirm(auth, path, "olivia", accepted, "sign", "brand")
    assert signed["status"] == "signed"
    http, headers, _ = auth
    pdf = http.get("/api/v1" + path + f"/{later['id']}/pdf", headers=headers("bela"))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and b"CONFIDENTIAL" in pdf.content
    assert http.get("/api/v1" + path + f"/{later['id']}/pdf", headers=headers("cara")).status_code == 200
    assert http.get("/api/v1" + path + f"/{later['id']}/pdf", headers=headers("aman")).status_code == 404


class FakeS3:
    def __init__(self):
        self.objects = {}

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://storage.example/{op}/{Params['Key']}?ttl={ExpiresIn}"

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return self.objects[Key]

    def copy_object(self, Bucket, Key, CopySource, CopySourceIfMatch):
        self.objects[Key] = self.objects[CopySource["Key"]]


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3()
    monkeypatch.setattr(attachments, "storage", lambda: (fake, "bucket"))
    return fake


def second_item(auth):
    items = request(auth, "GET", SUMMER + "/deliverables", "cara")["deliverables"]
    return items[1]["id"]


def test_private_draft_file_submission_and_download(auth, s3):
    item = second_item(auth)
    base = SUMMER + f"/deliverables/{item}"
    body = {"filename": "cut.mp4", "mime_type": "video/mp4", "size_bytes": 1000, "note": "rough cut"}
    request(auth, "POST", base + "/uploads", "riya", 404, json=body)
    request(auth, "POST", base + "/uploads", "cara", 422, json={**body, "mime_type": "application/x-msdownload"})
    request(auth, "POST", base + "/uploads", "cara", 422, json={**body, "size_bytes": 101 * 1024 ** 2})
    upload = request(auth, "POST", base + "/uploads", "cara", 201, json=body)
    key = upload["url"].split("/put_object/")[1].split("?")[0]
    request(auth, "POST", base + f"/uploads/{upload['id']}/complete", "cara", 422)
    s3.objects[key] = {"ContentLength": 1000, "ContentType": "video/mp4", "ETag": "e"}
    assert request(auth, "POST", base + f"/uploads/{upload['id']}/complete", "cara")["status"] == "pending"
    # A draft is private to the creator side.
    assert [f["is_private_draft"] for f in request(auth, "GET", base + "/files", "cara")["files"]] == [True]
    assert request(auth, "GET", base + "/files", "riya")["files"] == []
    request(auth, "GET", base + f"/files/{upload['id']}/download", "riya", 404)
    request(auth, "GET", base + f"/files/{upload['id']}/download", "cara", 409)
    request(auth, "POST", base + "/submissions", "cara", 422, json={})
    request(auth, "POST", base + "/submissions", "cara", 404, json={"file_ids": [str(uuid4())]})
    submitted = request(auth, "POST", base + "/submissions", "cara", 201, json={"file_ids": [upload["id"]]})
    assert submitted["link_url"] is None
    request(auth, "DELETE", base + f"/uploads/{upload['id']}", "cara", 409)
    shown = request(auth, "GET", base + "/files", "riya")["files"]
    assert [f["submission_no"] for f in shown] == [1] and shown[0]["is_private_draft"] is False
    request(auth, "GET", base + f"/files/{upload['id']}/download", "riya", 409)
    execute(auth, "UPDATE files SET scan_status='clean' WHERE id=%s", (upload["id"],))
    assert request(auth, "GET", base + f"/files/{upload['id']}/download", "riya")["url"].startswith("https://storage")
    request(auth, "GET", base + f"/files/{upload['id']}/download", "aman", 404)
    # Delivered by the outbox trigger, not by the endpoint: run the dispatch job, then once more to prove no repeat.
    import psycopg
    from psycopg.rows import dict_row
    from modules.company.notifications import dispatch
    for _ in range(2):
        with psycopg.connect(auth[2], row_factory=dict_row) as conn:
            dispatch(conn)
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='deliverable.submitted' AND entity_id=%s",
                   (item,)) == [(1,)]


def test_discard_draft_and_file_limit_from_settings(auth, s3):
    item = second_item(auth)
    base = SUMMER + f"/deliverables/{item}"
    execute(auth, "UPDATE deal_room_settings SET max_files_per_submission=1")
    body = {"filename": "a.png", "mime_type": "image/png", "size_bytes": 10}
    first = request(auth, "POST", base + "/uploads", "cara", 201, json=body)
    request(auth, "POST", base + "/uploads", "cara", 409, json=body)
    request(auth, "DELETE", base + f"/uploads/{first['id']}", "riya", 404)
    assert request(auth, "DELETE", base + f"/uploads/{first['id']}", "cara") == {"discarded": True}
    request(auth, "POST", base + "/uploads", "cara", 201, json=body)


def test_extension_request_decision_and_direct_date_change(auth):
    item = second_item(auth)
    base = SUMMER + f"/deliverables/{item}/extensions"
    execute(auth, "UPDATE deliverables SET due_at=now()+interval '5 days' WHERE id=%s", (item,))
    due = execute(auth, "SELECT due_at FROM deliverables WHERE id=%s", (item,))[0][0]
    proposed = (due.replace(microsecond=0) + (due - due + __import__("datetime").timedelta(days=3))).isoformat()
    too_far = (due + __import__("datetime").timedelta(days=45)).isoformat()
    request(auth, "POST", base, "cara", 422, json={"proposed_due_at": proposed, "reason": "short"})
    request(auth, "POST", base, "cara", 409, json={"proposed_due_at": too_far, "reason": "Need much longer"})
    request(auth, "POST", base, "aman", 404, json={"proposed_due_at": proposed, "reason": "Need more time please"})
    asked = request(auth, "POST", base, "cara", 201, json={"proposed_due_at": proposed, "reason": "Shoot was rained out"})
    assert asked["extensions"][0]["status"] == "pending"
    request(auth, "POST", base, "cara", 409, json={"proposed_due_at": proposed, "reason": "Asking a second time"})
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='deliverable.extension_requested'") == [(1,)]
    decision = base + f"/{asked['id']}/decision"
    request(auth, "POST", decision, "cara", 404, json={"decision": "accepted"})
    request(auth, "POST", decision, "riya", 404, json={"decision": "accepted"})
    decided = request(auth, "POST", decision, "bela", json={"decision": "accepted"})
    assert decided["extensions"][0]["status"] == "accepted"
    new_due = execute(auth, "SELECT due_at FROM deliverables WHERE id=%s", (item,))[0][0]
    assert new_due > due
    request(auth, "POST", decision, "bela", 409, json={"decision": "declined"})
    later = (new_due + __import__("datetime").timedelta(days=2)).isoformat()
    direct = request(auth, "POST", base, "bela", 201, json={"proposed_due_at": later, "reason": "Agreed on a call"})
    assert direct["extensions"][0]["requested_by_party"] == "brand" and direct["extensions"][0]["status"] == "accepted"
    assert len(request(auth, "GET", base, "cara")["extensions"]) == 2
    execute(auth, "UPDATE deal_room_settings SET max_extensions_per_deliverable=2")
    request(auth, "POST", base, "bela", 409, json={
        "proposed_due_at": (new_due + __import__("datetime").timedelta(days=4)).isoformat(), "reason": "One more time"})


def test_final_reject_needs_used_rounds_permission_and_fresh_verification(auth):
    item = second_item(auth)
    base = SUMMER + f"/deliverables/{item}"
    work = request(auth, "POST", base + "/submissions", "cara", 201, json={"url": "https://example.test/one"})
    review = base + f"/submissions/{work['id']}/review"
    reject = base + "/reject"
    proof = step_up(auth, "olivia", "deliverable_reject", "deal", sid("deal:summer"))
    request(auth, "POST", reject, "olivia", 409, json={"reason": "Not what was agreed", "step_up_event_id": proof})
    request(auth, "POST", review, "riya", 201, json={"decision": "changes_requested", "comments": "Add a subtitle"})
    second = request(auth, "POST", base + "/submissions", "cara", 201, json={"url": "https://example.test/two"})
    assert second["submission_no"] == 2
    request(auth, "POST", reject, "riya", 404, json={"reason": "Not what was agreed", "step_up_event_id": proof})
    request(auth, "POST", reject, "olivia", 422, json={"reason": "no", "step_up_event_id": proof})
    request(auth, "POST", reject, "olivia", 403, json={"reason": "Not what was agreed", "step_up_event_id": str(uuid4())})
    rejected = request(auth, "POST", reject, "olivia", json={"reason": "Not what was agreed", "step_up_event_id": proof})
    assert rejected["status"] == "rejected" and rejected["rejected_reason"] == "Not what was agreed"
    request(auth, "POST", reject, "olivia", 409, json={"reason": "Not what was agreed", "step_up_event_id": proof})


def test_refund_request_approval_ledger_and_invoices(auth):
    base = SUMMER + "/payments"
    hold = str(sid("hold:summer"))
    request(auth, "GET", base + "/ledger", "cara", 404)
    ledger = request(auth, "GET", base + "/ledger", "olivia")
    assert ledger["totals"]["held_in"] == 10000 and ledger["totals"]["balance"] == 10000
    request(auth, "GET", base + "/refunds", "riya", 404)
    refunds = request(auth, "GET", base + "/refunds", "bela")
    assert refunds["holds"][0]["refundable"] == 4000
    body = {"hold_id": hold, "amount": 1500, "reason": "remaining_balance", "note": "Scope reduced"}
    request(auth, "POST", base + "/refunds", "riya", 404, json=body)
    request(auth, "POST", base + "/refunds", "bela", 422, json={**body, "reason": "payment_failed"})
    request(auth, "POST", base + "/refunds", "bela", 409, json={**body, "amount": 4001})
    asked = request(auth, "POST", base + "/refunds", "bela", 201, json=body)
    assert asked["status"] == "requested" and asked["requested_by_name"]
    assert execute(auth, "SELECT count(*) FROM notifications WHERE type='refund.requested'")[0][0] >= 1
    request(auth, "POST", base + "/refunds", "bela", 409, json={**body, "amount": 2600})
    decide = base + f"/refunds/{asked['id']}/decision"
    request(auth, "POST", decide, "riya", 404, json={"decision": "approved"})
    request(auth, "POST", decide, "bela", 409, json={"decision": "approved"})
    request(auth, "POST", decide, "fiona", 403, json={"decision": "approved"})
    approved = request(auth, "POST", decide, "fiona", json={
        "decision": "approved", "step_up_event_id": step_up(auth, "fiona", "refund_approve", "deal", sid("deal:summer"))})
    assert approved["status"] == "refunded" and approved["approved_by_name"]
    request(auth, "POST", decide, "fiona", 409, json={"decision": "rejected"})
    assert request(auth, "GET", base + "/ledger", "fiona")["totals"]["refunded_out"] == 1500
    again = request(auth, "POST", base + "/refunds", "bela", 201, json={**body, "amount": 2500})
    rejected = request(auth, "POST", base + f"/refunds/{again['id']}/decision", "olivia", json={"decision": "rejected"})
    assert rejected["status"] == "cancelled"
    assert request(auth, "GET", base + "/refunds", "bela")["holds"][0]["refundable"] == 2500
    invoices = request(auth, "GET", base + "/invoices", "fiona")["invoices"]
    assert [i["kind"] for i in invoices] == ["refund_receipt"] and invoices[0]["invoice_number"].startswith("INV-")
    request(auth, "GET", base + "/invoices", "aman", 404)
    assert request(auth, "GET", base + "/invoices", "cara")["invoices"] == []
    http, headers, _ = auth
    pdf = http.get("/api/v1" + base + f"/invoices/{invoices[0]['id']}/pdf", headers=headers("fiona"))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert http.get("/api/v1" + base + f"/invoices/{invoices[0]['id']}/pdf", headers=headers("cara")).status_code == 404


def test_release_second_approval_and_creator_receipt(auth):
    base = SUMMER + "/payments"
    release = sid("release:1")
    execute(auth, "UPDATE payment_releases SET status='requested' WHERE id=%s", (release,))
    execute(auth, """
        UPDATE payment_releases SET requires_second_approval=true,status='pending_second_approval',
            second_approver_member_id=NULL WHERE id=%s
        """, (release,))
    path = base + f"/releases/{release}/second-approval"
    request(auth, "POST", path, "cara", 404, json={"decision": "approved"})
    request(auth, "POST", path, "riya", 404, json={"decision": "approved"})
    request(auth, "POST", path, "fiona", 403, json={"decision": "approved"})
    done = request(auth, "POST", path, "fiona", json={
        "decision": "approved", "step_up_event_id": step_up(auth, "fiona", "release_funds", "deal", sid("deal:summer"))})
    assert done["status"] == "paid"
    assert request(auth, "GET", base + "/ledger", "fiona")["totals"]["released_out"] == 6000
    request(auth, "POST", path, "fiona", 409, json={"decision": "rejected"})
    receipts = request(auth, "GET", base + "/invoices", "cara")["invoices"]
    assert [r["kind"] for r in receipts] == ["release_receipt"]
