from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import AnyHttpUrl, Field, model_validator

from modules.rbac import keys as k

from .access import Context, conflict, missing, require_creator
from .deals import deal_access, load_deal, org_deal_grant
from .room_access import is_deal_reviewer
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/deals/{deal_id}/deliverables", tags=["deliverables"])


class Submission(Input):
    url: AnyHttpUrl | None = None
    note: Note | None = None
    file_ids: list[UUID] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def has_work(self):
        if self.url is None and not self.file_ids:
            raise ValueError("Give a link or at least one uploaded file")
        return self


class Review(Input):
    decision: Literal["approved", "changes_requested"]
    comments: Note | None = None


def attach_files(conn, deal_id, deliverable_id, submission_id, file_ids):
    ids = list(dict.fromkeys(file_ids))
    if not ids:
        return
    limit = conn.execute("SELECT max_files_per_submission FROM deal_room_settings WHERE singleton").fetchone()
    if len(ids) > limit["max_files_per_submission"]:
        raise conflict(f"A submission can hold {limit['max_files_per_submission']} files")
    rows = conn.execute("""
        SELECT u.file_id,u.completed_at,f.scan_status::text AS scan_status FROM deliverable_uploads u
        JOIN files f ON f.id=u.file_id
        WHERE u.file_id=ANY(%s) AND u.deal_id=%s AND u.deliverable_id=%s AND u.submission_id IS NULL
          AND u.discarded_at IS NULL FOR UPDATE OF u
        """, (ids, deal_id, deliverable_id)).fetchall()
    if len(rows) != len(ids):
        raise missing()
    if any(r["completed_at"] is None for r in rows):
        raise conflict("Finish uploading every file first")
    if any(r["scan_status"] in ("infected", "failed") for r in rows):
        raise conflict("A file did not pass the safety scan")
    conn.execute("UPDATE deliverable_uploads SET submission_id=%s WHERE file_id=ANY(%s)", (submission_id, ids))
    for file_id in ids:
        conn.execute("INSERT INTO deliverable_submission_files(submission_id,file_id) VALUES (%s,%s)", (submission_id, file_id))


def load_item(conn, deal_id, item_id, *, lock=False):
    row = conn.execute("""
        SELECT * FROM deliverables WHERE deal_id=%s AND id=%s
        """ + (" FOR UPDATE" if lock else ""), (deal_id, item_id)).fetchone()
    if row is None:
        raise missing()
    return row


@router.get("")
def deliverables(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal_access(conn, uid, load_deal(conn, deal_id), k.CREATOR_DELIVERABLES_LIST_VIEW, k.ORG_DELIVERABLES_LIST_VIEW)
    return {"deliverables": conn.execute("""
        SELECT id,milestone_id,position,title,description,platform,quantity,due_at,status,
            acceptance_criteria,rounds_included,revisions_used,submitted_at,approved_at
        FROM deliverables WHERE deal_id=%s ORDER BY position
        """, (deal_id,)).fetchall()}


@router.get("/{deliverable_id}/submissions")
def submissions(deal_id: UUID, deliverable_id: UUID, ctx: Context,
                limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    deal_access(conn, uid, load_deal(conn, deal_id), k.CREATOR_CONTRACTS_TERMS_VIEW, k.ORG_DELIVERABLES_FILES_VIEW)
    load_item(conn, deal_id, deliverable_id)
    return {"submissions": conn.execute("""
        SELECT s.id,s.submission_no,s.link_url,s.note,s.submitted_by_user_id,
            s.submitted_via_manager_id,s.submitted_at,r.decision,r.comments,r.created_at AS reviewed_at
        FROM deliverable_submissions s LEFT JOIN deliverable_reviews r ON r.submission_id=s.id
        WHERE s.deliverable_id=%s ORDER BY s.submission_no DESC LIMIT %s OFFSET %s
        """, (deliverable_id, limit, offset)).fetchall()}


@router.post("/{deliverable_id}/submissions", status_code=201)
def submit(deal_id: UUID, deliverable_id: UUID, data: Submission, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    item = load_item(conn, deal_id, deliverable_id, lock=True)
    # Sending work again after a change request is a resubmission, with its own permission.
    creator = require_creator(conn, uid, deal["creator_id"], k.CREATOR_DELIVERABLES_WORK_RESUBMIT
                              if item["status"] == "changes_requested" else k.CREATOR_DELIVERABLES_WORK_SUBMIT,
                              deal_id=deal_id, item_key=str(deliverable_id))
    if deal["status"] != "active" or item["status"] not in ("not_started", "in_progress", "changes_requested"):
        raise conflict("This deliverable is not ready to accept a submission")
    if item["status"] != "in_progress":
        conn.execute("UPDATE deliverables SET status='in_progress' WHERE id=%s", (deliverable_id,))
    submission = conn.execute("""
        INSERT INTO deliverable_submissions(deliverable_id,submission_no,submitted_by_user_id,
            submitted_via_manager_id,link_url,note)
        SELECT %s,COALESCE(max(submission_no),0)+1,%s,%s,%s,%s
        FROM deliverable_submissions WHERE deliverable_id=%s RETURNING *
        """, (deliverable_id, uid, creator["manager_id"], str(data.url) if data.url else None, data.note,
              deliverable_id)).fetchone()
    attach_files(conn, deal_id, deliverable_id, submission["id"], data.file_ids)
    # The deliverable.submitted notification comes from trg_outbox_submission (0021); notifying here too would tell the owners twice.
    conn.execute("UPDATE deliverables SET status='submitted',updated_at=now() WHERE id=%s", (deliverable_id,))
    return submission


@router.post("/{deliverable_id}/submissions/{submission_id}/review", status_code=201)
def review(deal_id: UUID, deliverable_id: UUID, submission_id: UUID, data: Review, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    key = k.ORG_DELIVERABLES_REVIEW_APPROVE if data.decision == "approved" else k.ORG_DELIVERABLES_REVIEW_REQUEST_CHANGES
    brand = org_deal_grant(conn, uid, deal, key, conditions=("own_deals",))
    if not is_deal_reviewer(conn, uid, deal, brand):
        raise missing()
    item = load_item(conn, deal_id, deliverable_id, lock=True)
    if deal["status"] != "active" or item["status"] not in ("submitted", "under_review"):
        raise conflict("This deliverable is not ready for review")
    latest = conn.execute("""
        SELECT id FROM deliverable_submissions WHERE deliverable_id=%s ORDER BY submission_no DESC LIMIT 1
        """, (deliverable_id,)).fetchone()
    if not latest or latest["id"] != submission_id:
        raise conflict("Review the most recent submission")
    if data.decision == "changes_requested":
        if not data.comments:
            raise conflict("Explain the requested changes")
        if item["revisions_used"] >= item["rounds_included"]:
            raise conflict("This deliverable has no included revisions remaining")
    if item["status"] == "submitted":
        conn.execute("UPDATE deliverables SET status='under_review' WHERE id=%s", (deliverable_id,))
    row = conn.execute("""
        INSERT INTO deliverable_reviews(submission_id,reviewer_member_id,decision,comments)
        VALUES (%s,%s,%s,%s) RETURNING *
        """, (submission_id, brand["member_id"], data.decision, data.comments)).fetchone()
    conn.execute("""
        UPDATE deliverables SET status=%s,approved_by_member_id=%s,updated_at=now() WHERE id=%s
        """, (data.decision, brand["member_id"] if data.decision == "approved" else None, deliverable_id))
    if data.decision == "approved":
        conn.execute("""
            UPDATE milestones SET status='ready_for_release' WHERE id=%s AND deal_id=%s AND status='pending'
            AND NOT EXISTS (SELECT 1 FROM deliverables WHERE milestone_id=%s AND status<>'approved')
            """, (item["milestone_id"], deal_id, item["milestone_id"]))
    return row
