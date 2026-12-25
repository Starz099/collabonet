"""The brand Approvals queue: publish, contract-send, second-approval and dispute-confirmation requests."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from .access import Context, brand_grant, conflict, missing, require_brand
from .common import audit, membership
from .contracts import Approval, decide_approval
from .disputes import decide_request, request_decider
from .payments import second_approval
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/organizations/{org_id}/approvals", tags=["approvals"])
PAYMENT_TYPES = ("release_second_approval",)
APPROVAL = """
SELECT a.id,a.org_id,a.branch_id,br.name AS branch,a.approval_type::text AS type,a.subject_type,a.subject_id,
    a.requested_by_member_id,ru.full_name AS requested_by_name,a.amount,a.currency,a.reason,a.required_role_keys,
    a.status::text AS status,a.decided_by_member_id,du.full_name AS decided_by_name,a.decided_at,a.decision_note,
    a.created_at,
    CASE a.subject_type
      WHEN 'brief' THEN (SELECT title FROM briefs WHERE id=a.subject_id)
      WHEN 'event' THEN (SELECT title FROM events WHERE id=a.subject_id)
      WHEN 'contract_version' THEN (SELECT d.title FROM contract_versions v JOIN deals d ON d.id=v.deal_id WHERE v.id=a.subject_id)
      WHEN 'payment_release' THEN (SELECT d.title FROM payment_releases r JOIN deals d ON d.id=r.deal_id WHERE r.id=a.subject_id)
      WHEN 'dispute' THEN (SELECT d.title FROM disputes x JOIN deals d ON d.id=x.deal_id WHERE x.id=a.subject_id)
    END AS subject_title,
    CASE a.subject_type
      WHEN 'contract_version' THEN (SELECT deal_id FROM contract_versions WHERE id=a.subject_id)
      WHEN 'payment_release' THEN (SELECT deal_id FROM payment_releases WHERE id=a.subject_id)
      WHEN 'dispute' THEN (SELECT deal_id FROM disputes WHERE id=a.subject_id)
    END AS deal_id
FROM approval_requests a JOIN org_members rm ON rm.id=a.requested_by_member_id JOIN users ru ON ru.id=rm.user_id
LEFT JOIN org_members dm ON dm.id=a.decided_by_member_id LEFT JOIN users du ON du.id=dm.user_id
LEFT JOIN org_branches br ON br.id=a.branch_id"""


class Decision(Input):
    decision: Literal["approved", "rejected"]
    note: Note | None = None
    step_up_event_id: UUID | None = None  # confirming a dispute freezes funds and needs a fresh verification


def decider(conn, uid, org_id, row):
    if row["subject_type"] == "dispute":
        return request_decider(conn, uid, org_id, row)
    conditions = ("payment_related_only",) if row["type"] in PAYMENT_TYPES else ()
    grant = brand_grant(conn, uid, org_id, "brand.approvals.decide", branch=row["branch_id"], conditions=conditions)
    if grant is None or grant["system_key"] not in row["required_role_keys"]:
        return None
    if grant["condition_key"] == "payment_related_only" and row["type"] not in PAYMENT_TYPES:
        return None
    return grant


@router.get("")
def approvals(org_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_brand(conn, uid, org_id, "brand.approvals.view_queue", collection=True)
    rows = conn.execute(APPROVAL + " WHERE a.org_id=%s ORDER BY (a.status='pending') DESC,a.created_at DESC,a.id",
                        (org_id,)).fetchall()
    visible = []
    for row in rows:
        grant = brand_grant(conn, uid, org_id, "brand.approvals.view_queue", branch=row["branch_id"])
        mine = row["requested_by_member_id"] == member["id"]
        if grant is None and not mine:
            continue
        if grant and grant["system_key"] == "finance" and row["type"] not in PAYMENT_TYPES and not mine:
            continue
        row["can_decide"] = (row["status"] == "pending" and not mine
                             and decider(conn, uid, org_id, row) is not None)
        visible.append(row)
    return {"approvals": visible}


@router.post("/{approval_id}/decision")
def decide(org_id: UUID, approval_id: UUID, data: Decision, ctx: Context):
    conn, uid = ctx
    row = conn.execute(APPROVAL + " WHERE a.id=%s AND a.org_id=%s", (approval_id, org_id)).fetchone()
    if row is None:
        raise missing()
    conn.execute("SELECT id FROM approval_requests WHERE id=%s FOR UPDATE", (approval_id,))
    member = membership(conn, uid, org_id)
    if row["status"] != "pending":
        raise conflict("This request was already decided")
    if row["requested_by_member_id"] == member["id"]:
        raise conflict("Nobody approves their own request")
    approve = data.decision == "approved"
    if row["type"] == "contract_send":
        decide_approval(row["deal_id"], row["subject_id"], Approval(decision=data.decision, note=data.note), (conn, uid))
    elif row["type"] in PAYMENT_TYPES:
        second_approval(conn, uid, {**row, "subject_id": row["subject_id"]}, approve)
        conn.execute("""
            UPDATE approval_requests SET status=%s,decided_by_member_id=%s,decided_at=now(),decision_note=%s WHERE id=%s
            """, (data.decision, member["id"], data.note, approval_id))
    elif row["type"] in ("brief_publish", "event_publish"):
        if decider(conn, uid, org_id, row) is None:
            raise missing()
        conn.execute("""
            UPDATE approval_requests SET status=%s,decided_by_member_id=%s,decided_at=now(),decision_note=%s WHERE id=%s
            """, (data.decision, member["id"], data.note, approval_id))
        if approve:
            table = "briefs" if row["type"] == "brief_publish" else "events"
            target = "open" if table == "briefs" else "published"
            updated = conn.execute(f"""
                UPDATE {table} SET status=%s,published_at=now() WHERE id=%s AND org_id=%s AND status='draft'
                """, (target, row["subject_id"], org_id)).rowcount
            if not updated:
                raise conflict("The draft changed. Ask the requester to submit it again.")
    elif row["subject_type"] == "dispute":
        decide_request(conn, uid, row, approve, data.step_up_event_id)
        conn.execute("""
            UPDATE approval_requests SET status=%s,decided_by_member_id=%s,decided_at=now(),decision_note=%s WHERE id=%s
            """, (data.decision, member["id"], data.note, approval_id))
    else:
        raise conflict("This request type is decided from its own screen")
    audit(conn, uid, f"approval.{data.decision}", "approval_request", approval_id, org_id=org_id,
          deal_id=row["deal_id"])
    return conn.execute(APPROVAL + " WHERE a.id=%s", (approval_id,)).fetchone()
