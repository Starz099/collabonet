"""Deal workspace read model, protected holds, milestone releases and completion (sections 13 and 14)."""
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from .access import Context, conflict, creator_grant, missing
from .common import audit, consume_step_up, membership
from .contracts import render_version
from .deals import brand_deal_grant, deal_access, deal_summary, load_deal
from .schemas import Input

router = APIRouter(prefix="/api/v1/deals/{deal_id}", tags=["payments"])


class Fund(Input):
    mode: Literal["full", "milestone"] = "full"
    step_up_event_id: UUID


class Release(Input):
    step_up_event_id: UUID


def deal_names(conn, deal):
    return conn.execute("""
        SELECT o.name AS organization_name,br.name AS branch,c.display_name AS creator_name,c.handle AS creator_handle,
            ou.full_name AS owner_name,bu.full_name AS backup_owner_name,d.total_amount,d.activated_at,d.completed_at,
            d.source_brief_id,d.source_event_id,coalesce(b.title,e.title) AS source_title
        FROM deals d JOIN organizations o ON o.id=d.org_id JOIN creators c ON c.id=d.creator_id
        LEFT JOIN org_branches br ON br.id=d.branch_id
        JOIN org_members om ON om.id=d.owner_member_id JOIN users ou ON ou.id=om.user_id
        LEFT JOIN org_members bm ON bm.id=d.backup_owner_member_id LEFT JOIN users bu ON bu.id=bm.user_id
        LEFT JOIN briefs b ON b.id=d.source_brief_id LEFT JOIN events e ON e.id=d.source_event_id
        WHERE d.id=%s
        """, (deal["id"],)).fetchone()


@router.get("/workspace")
def workspace(deal_id: UUID, ctx: Context):
    """Everything the deal room shows, scoped to what the caller may see."""
    from .disputes import deal_dispute, deal_reviews

    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, grant = deal_access(conn, uid, deal)
    terms = party == "brand" or creator_grant(conn, uid, deal["creator_id"], "creator.contracts.view_terms",
                                              deal_id=deal_id) is not None
    payments = party == "brand" or creator_grant(conn, uid, deal["creator_id"], "creator.payments.view_status",
                                                 deal_id=deal_id) is not None
    out = {**deal_summary(deal), **deal_names(conn, deal), "party": party,
           "manager_id": grant.get("manager_id") if party == "creator" else None,
           "member_id": grant.get("member_id") if party == "brand" else None,
           "can_view_terms": terms, "can_view_payments": payments}
    versions = []
    if terms:
        ids = conn.execute("""
            SELECT id FROM contract_versions WHERE deal_id=%s AND (authored_by_party=%s OR sent_at IS NOT NULL)
            ORDER BY version_no
            """, (deal_id, party)).fetchall()
        versions = [render_version(conn, row["id"]) for row in ids]
    out["versions"] = versions
    out["milestones"] = conn.execute("""
        SELECT id,position,title,amount,due_at,status::text AS status,released_at FROM milestones
        WHERE deal_id=%s ORDER BY position
        """, (deal_id,)).fetchall() if terms else []
    deliverables = conn.execute("""
        SELECT d.id,d.milestone_id,d.position,d.title,d.description,d.platform,d.quantity,d.due_at,d.status::text AS status,
            d.acceptance_criteria,d.rounds_included,d.revisions_used,d.submitted_at,d.approved_at,
            au.full_name AS approved_by_name,d.approved_by_member_id
        FROM deliverables d LEFT JOIN org_members am ON am.id=d.approved_by_member_id LEFT JOIN users au ON au.id=am.user_id
        WHERE d.deal_id=%s ORDER BY d.position
        """, (deal_id,)).fetchall()
    for item in deliverables:
        item["submissions"] = conn.execute("""
            SELECT s.id,s.submission_no,s.link_url,s.note,s.submitted_at,u.full_name AS submitted_by_name,
                (s.submitted_via_manager_id IS NOT NULL) AS via_manager,r.decision::text AS decision,r.comments,
                r.created_at AS reviewed_at,ru.full_name AS reviewed_by_name
            FROM deliverable_submissions s JOIN users u ON u.id=s.submitted_by_user_id
            LEFT JOIN deliverable_reviews r ON r.submission_id=s.id
            LEFT JOIN org_members rm ON rm.id=r.reviewer_member_id LEFT JOIN users ru ON ru.id=rm.user_id
            WHERE s.deliverable_id=%s ORDER BY s.submission_no
            """, (item["id"],)).fetchall()
    out["deliverables"] = deliverables
    if payments:
        out["holds"] = conn.execute("""
            SELECT id,milestone_id,amount,currency,status::text AS status,authorized_at FROM payment_holds
            WHERE deal_id=%s ORDER BY created_at,id
            """, (deal_id,)).fetchall()
        out["releases"] = conn.execute("""
            SELECT r.id,r.milestone_id,r.deliverable_id,r.amount,r.currency,r.status::text AS status,
                r.requires_second_approval,r.requested_by_member_id,ru.full_name AS requested_by_name,
                su.full_name AS second_approver_name,r.second_approval_request_id,r.paid_at,r.created_at
            FROM payment_releases r
            LEFT JOIN org_members rm ON rm.id=r.requested_by_member_id LEFT JOIN users ru ON ru.id=rm.user_id
            LEFT JOIN org_members sm ON sm.id=r.second_approver_member_id LEFT JOIN users su ON su.id=sm.user_id
            WHERE r.deal_id=%s ORDER BY r.created_at,r.id
            """, (deal_id,)).fetchall()
    else:
        out["holds"], out["releases"] = [], []
    out["signatures"] = conn.execute("""
        SELECT s.party::text AS party,s.capacity::text AS capacity,u.full_name AS signer_name,s.signed_at,s.version_id
        FROM contract_signatures s JOIN users u ON u.id=s.signer_user_id WHERE s.deal_id=%s ORDER BY s.signed_at,s.id
        """, (deal_id,)).fetchall()
    out["participants"] = conn.execute("""
        SELECT p.party::text AS party,p.participant_role::text AS role,u.full_name AS name,p.org_member_id
        FROM deal_participants p JOIN users u ON u.id=p.user_id WHERE p.deal_id=%s AND p.removed_at IS NULL
        ORDER BY p.added_at,p.id
        """, (deal_id,)).fetchall()
    out["dispute"] = deal_dispute(conn, uid, deal, party, grant)
    out["reviews"] = deal_reviews(conn, deal, party)
    return out


def funder_grant(conn, uid, deal):
    grant = brand_deal_grant(conn, uid, deal, "brand.payments.hold", flag="funder", step_up=True)
    if grant is None:
        raise missing()
    if grant["requires_flag"] == "funder" and not membership(conn, uid, deal["org_id"])["is_funder"]:
        raise missing()
    return grant


@router.post("/fund", status_code=201)
def fund(deal_id: UUID, data: Fund, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = funder_grant(conn, uid, deal)
    if deal["status"] not in ("pending_funding", "active"):
        raise conflict("Funding opens once both sides have signed")
    total = conn.execute("SELECT total_amount FROM deals WHERE id=%s", (deal_id,)).fetchone()["total_amount"]
    live = conn.execute("""
        SELECT COALESCE(sum(amount),0) AS n FROM payment_holds WHERE deal_id=%s AND status NOT IN ('failed','cancelled')
        """, (deal_id,)).fetchone()["n"]
    remaining = total - live
    if remaining <= 0:
        raise conflict("Nothing left to fund")
    amount, milestone_id = remaining, None
    if data.mode == "milestone":
        covered = Decimal(0)
        for milestone in conn.execute("SELECT id,amount FROM milestones WHERE deal_id=%s ORDER BY position", (deal_id,)):
            covered += milestone["amount"]
            if covered > live:
                amount, milestone_id = min(milestone["amount"], remaining), milestone["id"]
                break
    proof = consume_step_up(conn, uid, data.step_up_event_id, "fund_hold", "deal", deal_id)
    hold = conn.execute("""
        INSERT INTO payment_holds(deal_id,milestone_id,amount,currency,status,funder_member_id,step_up_event_id,
            authorized_at,provider)
        VALUES (%s,%s,%s,%s,'held',%s,%s,now(),'demo_psp') RETURNING id
        """, (deal_id, milestone_id, amount, deal["currency"], grant["member_id"], proof["id"])).fetchone()["id"]
    conn.execute("""
        INSERT INTO payment_ledger(deal_id,hold_id,entry_type,direction,amount,currency)
        VALUES (%s,%s,'hold_authorized','in',%s,%s)
        """, (deal_id, hold, amount, deal["currency"]))
    if deal["funding_status"] == "unfunded":
        conn.execute("UPDATE deals SET funding_status='pending_authorization' WHERE id=%s", (deal_id,))
        conn.execute("UPDATE deals SET funding_status='held' WHERE id=%s", (deal_id,))
    if deal["status"] == "pending_funding":
        conn.execute("UPDATE deals SET status='active',updated_at=now() WHERE id=%s", (deal_id,))
    audit(conn, uid, "payment.hold_placed", "payment_hold", hold, org_id=deal["org_id"], deal_id=deal_id,
          metadata={"amount": str(amount)})
    return {"hold_id": hold, "amount": amount, "deal": deal_summary(load_deal(conn, deal_id))}


def settle_release(conn, deal, release_id):
    """Pay an approved release and roll the milestone, hold and deal funding forward."""
    release = conn.execute("UPDATE payment_releases SET status='paid' WHERE id=%s RETURNING *", (release_id,)).fetchone()
    conn.execute("""
        INSERT INTO payment_ledger(deal_id,hold_id,release_id,entry_type,direction,amount,currency)
        VALUES (%s,%s,%s,'release','out',%s,%s)
        """, (deal["id"], release["hold_id"], release_id, release["amount"], release["currency"]))
    conn.execute("UPDATE milestones SET status='released',released_at=now() WHERE id=%s AND deal_id=%s",
                 (release["milestone_id"], deal["id"]))
    hold = conn.execute("""
        SELECT h.amount,h.status::text AS status,(SELECT COALESCE(sum(amount),0) FROM payment_releases
            WHERE hold_id=h.id AND status IN ('approved','processing','paid')) AS released
        FROM payment_holds h WHERE h.id=%s
        """, (release["hold_id"],)).fetchone()
    hold_status = "released" if hold["released"] >= hold["amount"] else "partially_released"
    if hold["status"] != hold_status:
        conn.execute("UPDATE payment_holds SET status=%s WHERE id=%s", (hold_status, release["hold_id"]))
    totals = conn.execute("""
        SELECT d.total_amount,d.funding_status::text AS funding_status,(SELECT COALESCE(sum(amount),0) FROM payment_releases
            WHERE deal_id=d.id AND status IN ('approved','processing','paid')) AS released
        FROM deals d WHERE d.id=%s
        """, (deal["id"],)).fetchone()
    funding = "released" if totals["released"] >= totals["total_amount"] else "partially_released"
    if totals["funding_status"] != funding:
        conn.execute("UPDATE deals SET funding_status=%s WHERE id=%s", (funding, deal["id"]))
    return release


@router.post("/milestones/{milestone_id}/release", status_code=201)
def release(deal_id: UUID, milestone_id: UUID, data: Release, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = brand_deal_grant(conn, uid, deal, "brand.payments.release", limit="release", step_up=True,
                             conditions=("above_limit_needs_second_approver",))
    if grant is None:
        raise missing()
    if deal["status"] != "active":
        raise conflict("Funds are released only on an active deal")
    milestone = conn.execute("SELECT * FROM milestones WHERE id=%s AND deal_id=%s FOR UPDATE",
                             (milestone_id, deal_id)).fetchone()
    if milestone is None:
        raise missing()
    if conn.execute("""SELECT 1 FROM payment_releases WHERE milestone_id=%s AND status NOT IN ('cancelled','failed')""",
                    (milestone_id,)).fetchone():
        raise conflict("A release for this milestone already exists")
    item = conn.execute("""
        SELECT id,approved_by_member_id FROM deliverables WHERE deal_id=%s AND milestone_id=%s AND status='approved'
        ORDER BY position LIMIT 1
        """, (deal_id, milestone_id)).fetchone()
    if item is None:
        raise conflict("Approve the deliverable first")
    hold = conn.execute("""
        SELECT h.id FROM payment_holds h WHERE h.deal_id=%s AND h.status IN ('held','partially_released')
          AND h.amount - (SELECT COALESCE(sum(amount),0) FROM payment_releases r
                          WHERE r.hold_id=h.id AND r.status NOT IN ('cancelled','failed')) >= %s
        ORDER BY h.created_at,h.id LIMIT 1 FOR UPDATE OF h
        """, (deal_id, milestone["amount"])).fetchone()
    if hold is None:
        raise conflict("This milestone is not funded yet")
    proof = consume_step_up(conn, uid, data.step_up_event_id, "release_funds", "deal", deal_id)
    payee = conn.execute("SELECT payee_payout_account_id FROM deals WHERE id=%s", (deal_id,)).fetchone()
    row = conn.execute("""
        INSERT INTO payment_releases(deal_id,hold_id,milestone_id,deliverable_id,amount,currency,status,
            requested_by_member_id,approved_deliverable_by_member_id,payee_payout_account_id,step_up_event_id)
        VALUES (%s,%s,%s,%s,%s,%s,'requested',%s,%s,%s,%s) RETURNING id,requires_second_approval
        """, (deal_id, hold["id"], milestone_id, item["id"], milestone["amount"], deal["currency"], grant["member_id"],
              item["approved_by_member_id"], payee["payee_payout_account_id"], proof["id"])).fetchone()
    if row["requires_second_approval"]:
        request = conn.execute("""
            INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,requested_by_member_id,
                amount,currency,reason,required_role_keys)
            VALUES (%s,%s,'release_second_approval','payment_release',%s,%s,%s,%s,'Above the releaser''s limit',
                    ARRAY['owner','brand_manager','finance']) RETURNING id
            """, (deal["org_id"], deal["branch_id"], row["id"], grant["member_id"], milestone["amount"],
                  deal["currency"])).fetchone()["id"]
        conn.execute("""UPDATE payment_releases SET status='pending_second_approval',second_approval_request_id=%s
                        WHERE id=%s""", (request, row["id"]))
        audit(conn, uid, "release.second_approval_requested", "payment_release", row["id"], org_id=deal["org_id"],
              deal_id=deal_id)
        return {"release_id": row["id"], "status": "pending_second_approval"}
    conn.execute("UPDATE payment_releases SET status='approved' WHERE id=%s", (row["id"],))
    settle_release(conn, deal, row["id"])
    audit(conn, uid, "release.paid", "payment_release", row["id"], org_id=deal["org_id"], deal_id=deal_id)
    return {"release_id": row["id"], "status": "paid"}


def second_approval(conn, uid, request, approve):
    """Decide a pending second approval for a release. Called from the approvals queue."""
    release_row = conn.execute("SELECT * FROM payment_releases WHERE id=%s FOR UPDATE", (request["subject_id"],)).fetchone()
    if release_row is None:
        raise missing()
    deal = load_deal(conn, release_row["deal_id"], lock=True)
    member = membership(conn, uid, deal["org_id"])
    grant = (brand_deal_grant(conn, uid, deal, "brand.approvals.decide", conditions=("payment_related_only",))
             or brand_deal_grant(conn, uid, deal, "brand.payments.release", limit="release",
                                 conditions=("second_approver", "above_limit_needs_second_approver"), step_up=True))
    if grant is None or grant["system_key"] not in request["required_role_keys"]:
        raise missing()
    if member["id"] in (release_row["requested_by_member_id"], release_row["approved_deliverable_by_member_id"]):
        raise conflict("A different person must give the second approval")
    if release_row["status"] != "pending_second_approval":
        raise conflict("This release is not waiting for a second approval")
    if approve:
        if deal["status"] != "active":
            raise conflict("Funds are frozen or the deal is not active")
        conn.execute("""UPDATE payment_releases SET second_approver_member_id=%s,status='approved' WHERE id=%s""",
                     (member["id"], release_row["id"]))
        settle_release(conn, deal, release_row["id"])
    else:
        conn.execute("UPDATE payment_releases SET status='cancelled' WHERE id=%s", (release_row["id"],))
    return member


@router.post("/complete")
def complete(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    if brand_deal_grant(conn, uid, deal, "brand.deliverables.approve", conditions=("own_deals",)) is None:
        raise missing()
    if deal["status"] != "active":
        raise conflict("Only an active deal can be completed")
    open_items = conn.execute("""
        SELECT count(*) AS n FROM deliverables WHERE deal_id=%s AND status NOT IN ('approved','rejected')
        """, (deal_id,)).fetchone()["n"]
    unreleased = conn.execute("""
        SELECT count(*) AS n FROM milestones m WHERE m.deal_id=%s AND m.status<>'released'
          AND NOT EXISTS (SELECT 1 FROM payment_releases r WHERE r.milestone_id=m.id
                          AND r.status IN ('approved','processing','paid'))
        """, (deal_id,)).fetchone()["n"]
    if open_items or unreleased:
        raise conflict("Resolve every deliverable and release every milestone first")
    conn.execute("UPDATE deals SET status='completed',updated_at=now() WHERE id=%s", (deal_id,))
    audit(conn, uid, "deal.completed", "deal", deal_id, org_id=deal["org_id"], deal_id=deal_id)
    return deal_summary(load_deal(conn, deal_id))
