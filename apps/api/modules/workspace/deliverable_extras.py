"""Deliverable files, private drafts, extension requests and final reject."""
from datetime import timedelta
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, Field

from modules.messaging import attachments
from modules.notify import member_users, notify

from .access import Context, conflict, missing
from .common import audit, consume_step_up
from .dates import not_past
from .deals import deal_access, load_deal
from .deliverables import load_item
from .room_access import creator_action, need_creator, need_org, org_action, require_reason, room_settings
from .schemas import Input, Name, Note
from modules.rbac import keys as k

router = APIRouter(prefix="/api/v1/deals/{deal_id}/deliverables/{deliverable_id}", tags=["deliverables"])
WORKING = ("not_started", "in_progress", "changes_requested")


class UploadRequest(Input):
    filename: Name
    mime_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)
    note: Note | None = None


class ExtensionRequest(Input):
    proposed_due_at: AwareDatetime
    reason: Note | None = None


class ExtensionDecision(Input):
    decision: str = Field(pattern="^(accepted|declined)$")
    note: Note | None = None


class Reject(Input):
    reason: Note | None = None
    step_up_event_id: UUID


def party_of(conn, uid, deal, creator_action_name, org_action_name):
    """('creator'|'brand', grant) for the caller, preferring the side that holds the permission."""
    grant = creator_action(conn, uid, deal, creator_action_name) if creator_action_name else None
    if grant is not None:
        return "creator", grant
    grant = org_action(conn, uid, deal, org_action_name) if org_action_name else None
    if grant is not None:
        return "brand", grant
    raise missing()


def load_upload(conn, deal_id, deliverable_id, file_id, *, lock=False):
    row = conn.execute("""
        SELECT u.*,f.storage_key,f.mime_type,f.size_bytes,f.original_name,f.scan_status::text AS scan_status
        FROM deliverable_uploads u JOIN files f ON f.id=u.file_id
        WHERE u.file_id=%s AND u.deal_id=%s AND u.deliverable_id=%s AND u.discarded_at IS NULL
        """ + (" FOR UPDATE OF u" if lock else ""), (file_id, deal_id, deliverable_id)).fetchone()
    if row is None:
        raise missing()
    return row


@router.post("/uploads", status_code=201)
def start_upload(deal_id: UUID, deliverable_id: UUID, data: UploadRequest, ctx: Context):
    """A creator-side private draft file. Nobody on the company side sees it until a submission includes it."""
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    need_creator(conn, uid, deal, "draft_upload")
    item = load_item(conn, deal_id, deliverable_id)
    if deal["status"] != "active" or item["status"] not in WORKING:
        raise conflict("This deliverable is not open for files")
    settings = room_settings(conn)
    mime = data.mime_type.split(";")[0].strip().lower()
    limit_mb = settings["upload_limits_mb"].get(mime)
    if limit_mb is None or data.size_bytes > limit_mb * 1024 ** 2:
        raise HTTPException(422, "This file type or size is not accepted")
    open_files = conn.execute("""
        SELECT count(*) AS n FROM deliverable_uploads
        WHERE deliverable_id=%s AND submission_id IS NULL AND discarded_at IS NULL AND expires_at>now()
        """, (deliverable_id,)).fetchone()["n"]
    if open_files >= settings["max_files_per_submission"]:
        raise conflict(f"A submission can hold {settings['max_files_per_submission']} files")
    s3, bucket = attachments.storage()
    key = f"deliverable/quarantine/{uuid4()}"
    file_id = conn.execute("""
        INSERT INTO files(storage_key,original_name,mime_type,size_bytes,uploaded_by) VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (key, data.filename, mime, data.size_bytes, uid)).fetchone()["id"]
    conn.execute("""
        INSERT INTO deliverable_uploads(file_id,deal_id,deliverable_id,uploaded_by_user_id,note,expires_at)
        VALUES (%s,%s,%s,%s,%s,now()+make_interval(hours=>%s))
        """, (file_id, deal_id, deliverable_id, uid, data.note, settings["upload_expires_hours"]))
    url = s3.generate_presigned_url("put_object", Params={"Bucket": bucket, "Key": key, "ContentType": mime},
                                    ExpiresIn=settings["upload_url_seconds"])
    return {"id": file_id, "url": url, "content_type": mime}


@router.post("/uploads/{file_id}/complete")
def complete_upload(deal_id: UUID, deliverable_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    need_creator(conn, uid, deal, "draft_upload")
    row = load_upload(conn, deal_id, deliverable_id, file_id, lock=True)
    if row["uploaded_by_user_id"] != uid:
        raise missing()
    if row["completed_at"]:
        return {"status": row["scan_status"]}
    s3, bucket = attachments.storage()
    try:
        head = s3.head_object(Bucket=bucket, Key=row["storage_key"])
    except (ClientError, BotoCoreError):
        raise HTTPException(422, "Upload not found") from None
    if head["ContentLength"] != row["size_bytes"] or head.get("ContentType") != row["mime_type"]:
        raise HTTPException(422, "File metadata mismatch")
    key = f"deliverable/pending/{uuid4()}"
    s3.copy_object(Bucket=bucket, Key=key, CopySource={"Bucket": bucket, "Key": row["storage_key"]},
                   CopySourceIfMatch=head["ETag"])
    conn.execute("UPDATE files SET storage_key=%s WHERE id=%s", (key, file_id))
    conn.execute("UPDATE deliverable_uploads SET completed_at=now() WHERE file_id=%s", (file_id,))
    return {"status": "pending"}


@router.delete("/uploads/{file_id}")
def discard_upload(deal_id: UUID, deliverable_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    need_creator(conn, uid, deal, "draft_upload")
    row = load_upload(conn, deal_id, deliverable_id, file_id, lock=True)
    if row["submission_id"] or row["uploaded_by_user_id"] != uid:
        raise conflict("Only your own unsubmitted drafts can be removed")
    conn.execute("UPDATE deliverable_uploads SET discarded_at=now() WHERE file_id=%s", (file_id,))
    return {"discarded": True}


@router.get("/files")
def files(deal_id: UUID, deliverable_id: UUID, ctx: Context):
    """Creator side: drafts and submitted files. Company side: only files that came with a submission."""
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    load_item(conn, deal_id, deliverable_id)
    party, _ = party_of(conn, uid, deal, "draft_upload", "files_view")
    rows = conn.execute("""
        SELECT u.file_id AS id,f.original_name AS name,f.mime_type,f.size_bytes,f.scan_status::text AS scan_status,
            u.note,u.submission_id,s.submission_no,(u.submission_id IS NULL) AS is_private_draft,u.completed_at,
            u.created_at
        FROM deliverable_uploads u JOIN files f ON f.id=u.file_id
        LEFT JOIN deliverable_submissions s ON s.id=u.submission_id
        WHERE u.deliverable_id=%s AND u.discarded_at IS NULL AND (%s OR u.submission_id IS NOT NULL)
        ORDER BY u.created_at,u.file_id
        """, (deliverable_id, party == "creator")).fetchall()
    return {"files": rows}


@router.get("/files/{file_id}/download")
def download(deal_id: UUID, deliverable_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    row = load_upload(conn, deal_id, deliverable_id, file_id)
    party, _ = party_of(conn, uid, deal, "draft_upload", "files_view")
    if party == "brand" and not row["submission_id"]:
        raise missing()
    if row["scan_status"] != "clean":
        raise HTTPException(409, "This file has not passed the safety scan yet")
    ttl = room_settings(conn)["download_url_seconds"]
    s3, bucket = attachments.storage()
    return {"name": row["original_name"], "url": s3.generate_presigned_url("get_object", Params={
        "Bucket": bucket, "Key": row["storage_key"], "ResponseContentType": row["mime_type"],
        "ResponseContentDisposition": attachments.disposition("attachment", row["original_name"])}, ExpiresIn=ttl)}


def extension_rows(conn, deliverable_id):
    return conn.execute("""
        SELECT r.id,r.requested_by_party::text AS requested_by_party,u.full_name AS requested_by_name,r.current_due_at,
            r.proposed_due_at,r.reason,r.status,r.decision_note,r.decided_at,r.created_at
        FROM deliverable_extension_requests r JOIN users u ON u.id=r.requested_by_user_id
        WHERE r.deliverable_id=%s ORDER BY r.created_at DESC,r.id
        """, (deliverable_id,)).fetchall()


@router.get("/extensions")
def extensions(deal_id: UUID, deliverable_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    deal_access(conn, uid, deal, k.CREATOR_DELIVERABLES_LIST_VIEW, k.ORG_DELIVERABLES_LIST_VIEW)
    load_item(conn, deal_id, deliverable_id)
    return {"extensions": extension_rows(conn, deliverable_id)}


def apply_extension(conn, item, proposed, settings):
    not_past(proposed, "The new date cannot be in the past.")
    if item["due_at"] is not None:
        if proposed <= item["due_at"]:
            raise conflict("The new date must be after the current due date")
        if proposed - item["due_at"] > timedelta(days=settings["max_extension_days"]):
            raise conflict(f"A deadline can move by at most {settings['max_extension_days']} days at a time")
    used = conn.execute("""
        SELECT count(*) AS n FROM deliverable_extension_requests WHERE deliverable_id=%s AND status='accepted'
        """, (item["id"],)).fetchone()["n"]
    if used >= settings["max_extensions_per_deliverable"]:
        raise conflict(f"This deliverable already has {settings['max_extensions_per_deliverable']} extensions")


@router.post("/extensions", status_code=201)
def request_extension(deal_id: UUID, deliverable_id: UUID, data: ExtensionRequest, ctx: Context):
    """A creator asks for more time. A company member who may agree dates can set the new date directly."""
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    party, grant = party_of(conn, uid, deal, "extension_request", "dates_extend")
    item = load_item(conn, deal_id, deliverable_id, lock=True)
    settings = room_settings(conn)
    if deal["status"] != "active" or item["status"] not in WORKING + ("submitted", "under_review"):
        raise conflict("This deliverable cannot be extended now")
    reason = require_reason(settings, data.reason)
    apply_extension(conn, item, data.proposed_due_at, settings)
    if conn.execute("SELECT 1 FROM deliverable_extension_requests WHERE deliverable_id=%s AND status='pending'",
                    (deliverable_id,)).fetchone():
        raise conflict("An extension request is already waiting for an answer")
    direct = party == "brand"
    row = conn.execute("""
        INSERT INTO deliverable_extension_requests(deal_id,deliverable_id,requested_by_user_id,requested_by_party,
            requested_via_manager_id,current_due_at,proposed_due_at,reason,status,decided_by_user_id,decided_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN now() END) RETURNING id
        """, (deal_id, deliverable_id, uid, party, grant.get("manager_id") if party == "creator" else None,
              item["due_at"], data.proposed_due_at, reason, "accepted" if direct else "pending",
              uid if direct else None, direct)).fetchone()
    if direct:
        conn.execute("UPDATE deliverables SET due_at=%s,updated_at=now() WHERE id=%s", (data.proposed_due_at, deliverable_id))
        creator = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (deal["creator_id"],)).fetchone()
        notify(conn, [creator["owner_user_id"]], "deliverable.date_changed", "A deliverable date was changed",
               body=item["title"], creator_id=deal["creator_id"], entity_type="deliverable", entity_id=deliverable_id,
               deal_id=deal_id, deep_link=f"/creator/deals/{deal_id}")
    else:
        notify(conn, member_users(conn, [m for m in (deal["owner_member_id"], deal["backup_owner_member_id"]) if m]),
               "deliverable.extension_requested", "A creator asked for more time", body=item["title"],
               org_id=deal["org_id"], entity_type="deliverable", entity_id=deliverable_id, deal_id=deal_id,
               deep_link=f"/brand/deals/{deal_id}")
    audit(conn, uid, "deliverable.extension_requested" if not direct else "deliverable.date_changed", "deliverable",
          deliverable_id, org_id=deal["org_id"] if direct else None, creator_id=None if direct else deal["creator_id"],
          deal_id=deal_id, manager_id=grant.get("manager_id") if party == "creator" else None)
    return {"id": row["id"], "extensions": extension_rows(conn, deliverable_id)}


@router.post("/extensions/{request_id}/decision")
def decide_extension(deal_id: UUID, deliverable_id: UUID, request_id: UUID, data: ExtensionDecision, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    need_org(conn, uid, deal, "dates_extend")
    item = load_item(conn, deal_id, deliverable_id, lock=True)
    request = conn.execute("""
        SELECT * FROM deliverable_extension_requests WHERE id=%s AND deliverable_id=%s FOR UPDATE
        """, (request_id, deliverable_id)).fetchone()
    if request is None:
        raise missing()
    if request["status"] != "pending" or request["requested_by_party"] != "creator":
        raise conflict("There is nothing to decide on this request")
    if data.decision == "accepted":
        if deal["status"] != "active":
            raise conflict("This deliverable cannot be extended now")
        apply_extension(conn, item, request["proposed_due_at"], room_settings(conn))
        conn.execute("UPDATE deliverables SET due_at=%s,updated_at=now() WHERE id=%s",
                     (request["proposed_due_at"], deliverable_id))
    conn.execute("""
        UPDATE deliverable_extension_requests SET status=%s,decided_by_user_id=%s,decided_at=now(),decision_note=%s
        WHERE id=%s
        """, (data.decision, uid, data.note, request_id))
    creator = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (deal["creator_id"],)).fetchone()
    notify(conn, [creator["owner_user_id"], request["requested_by_user_id"]], "deliverable.extension_decided",
           f"Your extension request was {data.decision}", body=item["title"], creator_id=deal["creator_id"],
           entity_type="deliverable", entity_id=deliverable_id, deal_id=deal_id, deep_link=f"/creator/deals/{deal_id}")
    audit(conn, uid, f"deliverable.extension_{data.decision}", "deliverable", deliverable_id, org_id=deal["org_id"],
          deal_id=deal_id)
    return {"extensions": extension_rows(conn, deliverable_id)}


@router.post("/extensions/{request_id}/withdraw")
def withdraw_extension(deal_id: UUID, deliverable_id: UUID, request_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    need_creator(conn, uid, deal, "extension_request")
    updated = conn.execute("""
        UPDATE deliverable_extension_requests SET status='withdrawn',decided_at=now(),decided_by_user_id=%s
        WHERE id=%s AND deliverable_id=%s AND deal_id=%s AND status='pending' AND requested_by_party='creator'
        RETURNING id
        """, (uid, request_id, deliverable_id, deal_id)).fetchone()
    if updated is None:
        raise missing()
    return {"extensions": extension_rows(conn, deliverable_id)}


@router.post("/reject")
def final_reject(deal_id: UUID, deliverable_id: UUID, data: Reject, ctx: Context):
    """Final reject, allowed only once every included revision round is used."""
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = need_org(conn, uid, deal, "review_reject")
    item = load_item(conn, deal_id, deliverable_id, lock=True)
    if deal["status"] != "active" or item["status"] not in ("submitted", "under_review"):
        raise conflict("Only a submitted deliverable can be rejected")
    if item["revisions_used"] < item["rounds_included"]:
        raise conflict("Request changes first: revision rounds are still available")
    reason = require_reason(room_settings(conn), data.reason)
    consume_step_up(conn, uid, data.step_up_event_id, "deliverable_reject", "deal", deal_id)
    if item["status"] == "submitted":
        conn.execute("UPDATE deliverables SET status='under_review' WHERE id=%s", (deliverable_id,))
    conn.execute("""
        UPDATE deliverables SET status='rejected',rejected_reason=%s,rejected_by_member_id=%s,updated_at=now() WHERE id=%s
        """, (reason, grant["member_id"], deliverable_id))
    creator = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (deal["creator_id"],)).fetchone()
    notify(conn, [creator["owner_user_id"]], "deliverable.rejected", "A deliverable was rejected", body=item["title"],
           creator_id=deal["creator_id"], entity_type="deliverable", entity_id=deliverable_id, deal_id=deal_id,
           deep_link=f"/creator/deals/{deal_id}")
    audit(conn, uid, "deliverable.rejected", "deliverable", deliverable_id, org_id=deal["org_id"], deal_id=deal_id,
          metadata={"reason": reason})
    return conn.execute("SELECT id,status::text AS status,rejected_at,rejected_reason FROM deliverables WHERE id=%s",
                        (deliverable_id,)).fetchone()
