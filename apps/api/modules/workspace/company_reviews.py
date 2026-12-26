"""Reviews a company received: public reply and abuse reports (flow v3 sections 10.14 and 19.9).

Reviews belong to the company and branch, never to an employee. The reply and report window is
org_settings.review_window_days counted from the day the review was revealed.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import StringConstraints

from modules.notify import notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, membership
from .deals import org_deal_grant
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/organizations/{org_id}/reviews", tags=["company reviews"])
Reason = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=40)]

RECEIVED = """
SELECT r.id,r.branch_id,b.name AS branch,r.overall_rating AS rating,r.body,r.submitted_at,c.cycle_deal_id AS deal_id,
    c.deal_title,cr.display_name AS creator_name,cr.handle AS creator_handle,cy.revealed_at,
    cy.revealed_at+make_interval(days=>%(days)s) AS window_closes_at,
    cy.revealed_at+make_interval(days=>%(days)s)>now() AS window_open,
    rp.body AS reply_body,rp.created_at AS reply_at,rp.updated_at AS reply_updated_at,ru.full_name AS reply_by_name,
    ab.status AS report_status,ab.reason_code AS report_reason,ab.created_at AS reported_at,
    COALESCE((SELECT jsonb_object_agg(x.dimension,x.score) FROM review_ratings x WHERE x.review_id=r.id),'{}') AS ratings
FROM reviews r JOIN review_cycles cy ON cy.id=r.cycle_id AND cy.revealed_at IS NOT NULL
JOIN creators cr ON cr.id=r.creator_id
LEFT JOIN LATERAL (SELECT d.id AS cycle_deal_id,d.title AS deal_title FROM deals d WHERE d.id=cy.deal_id) c ON true
LEFT JOIN org_branches b ON b.id=r.branch_id
LEFT JOIN review_replies rp ON rp.review_id=r.id
LEFT JOIN org_members rm ON rm.id=rp.posted_by_member_id LEFT JOIN users ru ON ru.id=rm.user_id
LEFT JOIN review_abuse_reports ab ON ab.review_id=r.id AND ab.org_id=r.org_id
WHERE r.org_id=%(org)s AND r.direction='creator_to_brand' AND r.status='submitted'"""


class Reply(Input):
    body: Note


class Report(Input):
    reason_code: Reason
    details: Note | None = None


def window_days(conn, org_id):
    conn.execute("INSERT INTO org_settings(org_id) VALUES (%s) ON CONFLICT DO NOTHING", (org_id,))
    return conn.execute("SELECT review_window_days FROM org_settings WHERE org_id=%s", (org_id,)).fetchone()[
        "review_window_days"]


def received(conn, org_id, days, review_id=None):
    query = RECEIVED + (" AND r.id=%(review)s" if review_id else "") + " ORDER BY r.submitted_at DESC,r.id"
    return conn.execute(query, {"org": org_id, "days": days, "review": review_id}).fetchall()


def load_review(conn, uid, org_id, review_id, key):
    """A revealed review of this company that the caller may act on with `key`, and its grant."""
    membership(conn, uid, org_id)
    days = window_days(conn, org_id)
    rows = received(conn, org_id, days, review_id)
    if not rows:
        raise missing()
    row = rows[0]
    view = org_grant(conn, uid, org_id, k.ORG_REVIEWS_RECEIVED_VIEW, branch=row["branch_id"])
    grant = org_grant(conn, uid, org_id, key, branch=row["branch_id"])
    if view is None or grant is None:
        raise missing()
    return row, grant, days


def present(conn, uid, org_id, row):
    """Adds what the caller may do with the review. The reply needs company-wide authority, a report a branch grant."""
    row["can_reply"] = bool(row["window_open"] and org_grant(conn, uid, org_id, k.ORG_REVIEWS_REPLY_POST,
                                                             branch=row["branch_id"]))
    row["can_report"] = bool(row["window_open"] and row["report_status"] is None
                             and org_grant(conn, uid, org_id, k.ORG_REVIEWS_ABUSE_REPORT, branch=row["branch_id"]))
    return row


@router.get("")
def list_received(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_REVIEWS_RECEIVED_VIEW, collection=True)
    days = window_days(conn, org_id)
    out = [present(conn, uid, org_id, row) for row in received(conn, org_id, days)
           if org_grant(conn, uid, org_id, k.ORG_REVIEWS_RECEIVED_VIEW, branch=row["branch_id"])]
    reasons = conn.execute("SELECT code,label FROM review_report_reasons ORDER BY sort_order,code").fetchall()
    return {"reviews": out, "window_days": days, "report_reasons": reasons}


@router.get("/awaiting")
def awaiting(org_id: UUID, ctx: Context):
    """Completed deals where this company has not yet reviewed the creator, with the days left."""
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_REVIEWS_REVIEW_DRAFT, collection=True, conditions=("only_if_deal_owner",),
                owners=(member["id"],))
    days = window_days(conn, org_id)
    out = []
    for deal in conn.execute("""
            SELECT d.id,d.org_id,d.branch_id,d.owner_member_id,d.backup_owner_member_id,d.title,d.deal_number,
                c.display_name AS creator_name,
                COALESCE(cy.closes_at,d.completed_at+make_interval(days=>%s)) AS closes_at
            FROM deals d JOIN creators c ON c.id=d.creator_id
            LEFT JOIN review_cycles cy ON cy.deal_id=d.id
            WHERE d.org_id=%s AND d.status='completed'
              AND NOT EXISTS (SELECT 1 FROM reviews r WHERE r.cycle_id=cy.id AND r.direction='brand_to_creator')
              AND COALESCE(cy.closes_at,d.completed_at+make_interval(days=>%s))>now()
            ORDER BY closes_at,d.id
            """, (days, org_id, days)):
        if org_deal_grant(conn, uid, deal, k.ORG_REVIEWS_REVIEW_DRAFT, conditions=("only_if_deal_owner",)):
            deal["can_submit"] = bool(org_deal_grant(conn, uid, deal, k.ORG_REVIEWS_REVIEW_SUBMIT,
                                                     conditions=("only_if_deal_owner",)))
            out.append({key: deal[key] for key in ("id", "branch_id", "title", "deal_number", "creator_name",
                                                   "closes_at", "can_submit")})
    return {"awaiting": out, "window_days": days}


@router.put("/{review_id}/reply")
def post_reply(org_id: UUID, review_id: UUID, data: Reply, ctx: Context):
    conn, uid = ctx
    row, _grant, _days = load_review(conn, uid, org_id, review_id, k.ORG_REVIEWS_REPLY_POST)
    if not row["window_open"]:
        raise conflict("The reply window for this review has closed.")
    member = membership(conn, uid, org_id)
    conn.execute("""
        INSERT INTO review_replies(review_id,org_id,body,posted_by_member_id) VALUES (%s,%s,%s,%s)
        ON CONFLICT (review_id) DO UPDATE SET body=excluded.body,posted_by_member_id=excluded.posted_by_member_id,
            updated_at=now()
        """, (review_id, org_id, data.body, member["id"]))
    audit(conn, uid, "review.reply_posted", "review", review_id, org_id=org_id)
    owner = conn.execute("SELECT c.owner_user_id,c.id FROM reviews r JOIN creators c ON c.id=r.creator_id WHERE r.id=%s",
                         (review_id,)).fetchone()
    if row["reply_body"] is None:
        notify(conn, [owner["owner_user_id"]], "review.reply", "A company replied to your review", creator_id=owner["id"],
               entity_type="review", entity_id=review_id, deep_link="/creator/dashboard", reason="review_author")
    return present(conn, uid, org_id, received(conn, org_id, window_days(conn, org_id), review_id)[0])


@router.post("/{review_id}/report", status_code=201)
def report_abuse(org_id: UUID, review_id: UUID, data: Report, ctx: Context):
    conn, uid = ctx
    row, _grant, _days = load_review(conn, uid, org_id, review_id, k.ORG_REVIEWS_ABUSE_REPORT)
    if not row["window_open"]:
        raise conflict("The window to report this review has closed.")
    if row["report_status"] is not None:
        raise conflict("You already reported this review.")
    if conn.execute("SELECT 1 FROM review_report_reasons WHERE code=%s", (data.reason_code,)).fetchone() is None:
        raise missing()
    member = membership(conn, uid, org_id)
    report_id = conn.execute("""
        INSERT INTO review_abuse_reports(review_id,org_id,reported_by_member_id,reason_code,details)
        VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (review_id, org_id, member["id"], data.reason_code, data.details)).fetchone()["id"]
    audit(conn, uid, "review.abuse_reported", "review", review_id, org_id=org_id, metadata={"reason": data.reason_code})
    staff = [s["user_id"] for s in conn.execute(
        "SELECT user_id FROM platform_staff WHERE active AND staff_role IN ('support','admin')").fetchall()]
    notify(conn, staff, "review.abuse_reported", "A company reported a review", entity_type="review_abuse_report",
           entity_id=report_id, reason="moderation")
    return present(conn, uid, org_id, received(conn, org_id, window_days(conn, org_id), review_id)[0])
