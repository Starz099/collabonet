"""The brand Approvals queue: publish, contract-send, second-approval and dispute-confirmation requests."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .approval_policy import effective_policy, may_decide
from .common import audit, membership
from .contract_access import hidden_deal_ids
from .contracts import Approval, decide_approval
from .disputes import decide_request, request_decider
from .payments import second_approval
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/organizations/{org_id}/approvals", tags=["approvals"])
PAYMENT_TYPES = ("release_second_approval",)
# Who decides a request: a permission per request type (section 10.12), never a role name.
DECIDE = {"brief_publish": k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE, "event_publish": k.ORG_APPROVALS_EVENT_PUBLISH_DECIDE,
          "contract_send": k.ORG_APPROVALS_CONTRACT_SEND_DECIDE, "release_second_approval": k.ORG_APPROVALS_RELEASE_DECIDE}
GENERAL = (k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE, k.ORG_APPROVALS_EVENT_PUBLISH_DECIDE, k.ORG_APPROVALS_CONTRACT_SEND_DECIDE)
APPROVAL = """
SELECT a.id,a.org_id,a.branch_id,br.name AS branch,a.approval_type::text AS type,a.subject_type,a.subject_id,
    a.requested_by_member_id,ru.full_name AS requested_by_name,a.amount,a.currency,a.reason,a.required_permission,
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
    key = DECIDE.get(row["type"])
    if key is None:
        return None
    # Release approvals are R3, but the queue sends no step-up proof yet (step_up_gap).
    grant = org_grant(conn, uid, org_id, key, branch=row["branch_id"], step_up_gap=key == k.ORG_APPROVALS_RELEASE_DECIDE)
    # Above the policy's escalation amount only a company-wide grant decides (approval_policy.py).
    return grant if may_decide(effective_policy(conn, org_id, row["type"]), grant, row["amount"]) else None


@router.get("")
def approvals(org_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_APPROVALS_QUEUE_VIEW, collection=True)
    rows = conn.execute(APPROVAL + " WHERE a.org_id=%s ORDER BY (a.status='pending') DESC,a.created_at DESC,a.id",
                        (org_id,)).fetchall()
    visible = []
    hidden = set(hidden_deal_ids(conn, uid, org_id))
    for row in rows:
        # A member sees their own requests and, in scope, what they may decide. Members with general approval
        # authority (briefs, events, contracts) see every request in scope, decidable or not.
        mine = row["requested_by_member_id"] == member["id"]
        can_decide = decider(conn, uid, org_id, row) is not None
        if not mine and not (org_grant(conn, uid, org_id, k.ORG_APPROVALS_QUEUE_VIEW, branch=row["branch_id"]) and (
                can_decide or any(org_grant(conn, uid, org_id, key, branch=row["branch_id"]) for key in GENERAL))):
            continue
        row["can_decide"] = row["status"] == "pending" and not mine and can_decide and row["deal_id"] not in hidden
        if row["can_decide"] and row["type"] in PAYMENT_TYPES:  # whoever approved the work cannot also pass the money
            row["can_decide"] = not conn.execute(
                "SELECT 1 FROM payment_releases WHERE id=%s AND approved_deliverable_by_member_id=%s",
                (row["subject_id"], member["id"])).fetchone()
        if row["deal_id"] in hidden:  # confidential contract: the amount stays with the people who may see it
            row.pop("amount")
            row["contract_restricted"] = True
        visible.append(row)
    return {"approvals": visible}


@router.post("/{approval_id}/decision")
def decide(org_id: UUID, approval_id: UUID, data: Decision, ctx: Context):
    conn, uid = ctx
    row = conn.execute(APPROVAL + " WHERE a.id=%s AND a.org_id=%s", (approval_id, org_id)).fetchone()
    if row is None:
        raise missing()
    row["status"] = conn.execute("SELECT status::text AS status FROM approval_requests WHERE id=%s FOR UPDATE",
                                 (approval_id,)).fetchone()["status"]
    member = membership(conn, uid, org_id)
    if row["status"] != "pending":
        raise conflict("This request was already decided")
    if row["requested_by_member_id"] == member["id"]:
        raise conflict("Nobody approves their own request")
    approve = data.decision == "approved"
    if row["subject_type"] != "dispute" and row["type"] in DECIDE and decider(conn, uid, org_id, row) is None:
        raise missing()
    if row["type"] == "contract_send":
        decide_approval(row["deal_id"], row["subject_id"], Approval(decision=data.decision, note=data.note), (conn, uid))
    elif row["type"] in PAYMENT_TYPES:
        second_approval(conn, uid, {**row, "subject_id": row["subject_id"]}, approve, data.step_up_event_id)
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
