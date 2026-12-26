"""Deal workspace read model, protected holds, milestone releases and completion (sections 13 and 14)."""
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException

from modules.rbac import keys as k

from .access import Context, conflict, creator_grant, missing
from .approval_policy import effective_policy, may_decide
from .common import audit, consume_step_up, membership
from .contract_access import can_view_confidential_contract, is_confidential
from .contracts import render_version
from .deals import deal_access, deal_summary, load_deal, org_deal_grant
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


def ledger_totals(conn, deal_id):
    """The one money summary: the Payments tab and the ledger both show these."""
    totals = conn.execute("""
        SELECT COALESCE(sum(amount) FILTER (WHERE direction='in'),0) AS held_in,
               COALESCE(sum(amount) FILTER (WHERE direction='out' AND entry_type='release'),0) AS released_out,
               COALESCE(sum(amount) FILTER (WHERE direction='out' AND entry_type='refund'),0) AS refunded_out
        FROM payment_ledger WHERE deal_id=%s
        """, (deal_id,)).fetchone()
    totals["balance"] = totals["held_in"] - totals["released_out"] - totals["refunded_out"]
    return totals


def mark_second_approvers(conn, uid, deal, releases):
    """can_second_approve on each waiting release, by the same rules the second-approval endpoint applies."""
    from .room_access import org_action  # room_access is loaded after this module

    waiting = [r for r in releases if r["status"] == "pending_second_approval"]
    if not waiting:
        return
    grant = org_action(conn, uid, deal, "release_second_approve", gap=True)
    policy = effective_policy(conn, deal["org_id"], "release_second_approval")
    for release in waiting:
        release["can_second_approve"] = (
            deal["status"] == "active" and may_decide(policy, grant, release["amount"])
            and not conn.execute("""SELECT 1 FROM payment_releases WHERE id=%s
                    AND %s IN (requested_by_member_id,approved_deliverable_by_member_id)""",
                                 (release["id"], grant["member_id"])).fetchone())


@router.get("/workspace")
def workspace(deal_id: UUID, ctx: Context):
    """Everything the deal room shows, scoped to what the caller may see."""
    from .disputes import deal_dispute, deal_reviews

    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, grant = deal_access(conn, uid, deal)
    terms = party == "brand" or creator_grant(conn, uid, deal["creator_id"], k.CREATOR_CONTRACTS_TERMS_VIEW,
                                              deal_id=deal_id) is not None
    payments = party == "brand" or creator_grant(conn, uid, deal["creator_id"], k.CREATOR_MONEY_STATUS_VIEW,
                                                 deal_id=deal_id) is not None
    # Confidential contract: the brand-side caller without access gets the deal, but no terms, amounts or money lines.
    restricted = party == "brand" and not can_view_confidential_contract(conn, uid, deal)
    terms, payments = terms and not restricted, payments and not restricted
    out = {**deal_summary(deal, party), **deal_names(conn, deal), "party": party,
           "manager_id": grant.get("manager_id") if party == "creator" else None,
           "member_id": grant.get("member_id") if party == "brand" else None,
           "can_view_terms": terms, "can_view_payments": payments,
           "contract_confidential": is_confidential(conn, deal_id), "contract_restricted": restricted}
    if restricted:
        out.pop("total_amount")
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
        out["money"] = ledger_totals(conn, deal_id)
        if party == "brand":
            mark_second_approvers(conn, uid, deal, out["releases"])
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
    if restricted:
        for key in ("versions", "milestones", "holds", "releases", "money"):
            out.pop(key, None)
    if party == "creator":
        scrub_for_creator(out)
    return out


def scrub_for_creator(out):
    """The creator sees who the brand contact is and what each release is worth, not the brand's internal approval trail."""
    for key in ("owner_member_id", "backup_owner_member_id", "approval_request_id", "backup_owner_name"):
        out.pop(key, None)
    for release in out.get("releases", []):
        for key in ("requested_by_member_id", "requested_by_name", "second_approver_name", "second_approval_request_id"):
            release.pop(key, None)
    for item in out.get("deliverables", []):
        item.pop("approved_by_member_id", None)
    for person in out.get("participants", []):
        person.pop("org_member_id", None)


def funder_grant(conn, uid, deal):
    grant = org_deal_grant(conn, uid, deal, k.ORG_PAYMENTS_HOLD_PLACE, flag="funder", step_up=True)
    if grant is not None and not can_view_confidential_contract(conn, uid, deal):
        grant = None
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
            WHERE hold_id=h.id AND status IN ('approved','processing','paid')) AS released,
            (SELECT COALESCE(sum(amount),0) FROM payment_refunds WHERE hold_id=h.id AND status::text='refunded') AS refunded
        FROM payment_holds h WHERE h.id=%s
        """, (release["hold_id"],)).fetchone()
    hold_status = "released" if hold["released"] + hold["refunded"] >= hold["amount"] else "partially_released"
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
    grant = org_deal_grant(conn, uid, deal, k.ORG_PAYMENTS_RELEASE_EXECUTE, limit="release", step_up=True,
                             conditions=("above_limit_needs_second_approver",))
    if grant is not None and not can_view_confidential_contract(conn, uid, deal):
        grant = None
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
                          WHERE r.hold_id=h.id AND r.status NOT IN ('cancelled','failed'))
                       - (SELECT COALESCE(sum(amount),0) FROM payment_refunds f
                          WHERE f.hold_id=h.id AND f.status::text IN ('requested','approved','processing','refunded')) >= %s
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
                amount,currency,reason,required_permission)
            VALUES (%s,%s,'release_second_approval','payment_release',%s,%s,%s,%s,'Above the releaser''s limit',
                    %s) RETURNING id
            """, (deal["org_id"], deal["branch_id"], row["id"], grant["member_id"], milestone["amount"],
                  deal["currency"], k.ORG_APPROVALS_RELEASE_DECIDE)).fetchone()["id"]
        conn.execute("""UPDATE payment_releases SET status='pending_second_approval',second_approval_request_id=%s
                        WHERE id=%s""", (request, row["id"]))
        audit(conn, uid, "release.second_approval_requested", "payment_release", row["id"], org_id=deal["org_id"],
              deal_id=deal_id)
        return {"release_id": row["id"], "status": "pending_second_approval"}
    conn.execute("UPDATE payment_releases SET status='approved' WHERE id=%s", (row["id"],))
    settle_release(conn, deal, row["id"])
    audit(conn, uid, "release.paid", "payment_release", row["id"], org_id=deal["org_id"], deal_id=deal_id)
    return {"release_id": row["id"], "status": "paid"}


def second_approval(conn, uid, request, approve, step_up_event_id=None):
    """Decide a pending second approval for a release. Called from the approvals queue."""
    found = conn.execute("SELECT deal_id FROM payment_releases WHERE id=%s", (request["subject_id"],)).fetchone()
    if found is None:
        raise missing()
    deal = load_deal(conn, found["deal_id"], lock=True)
    release_row = conn.execute("SELECT * FROM payment_releases WHERE id=%s FOR UPDATE", (request["subject_id"],)).fetchone()
    member = membership(conn, uid, deal["org_id"])
    # step_up_gap only skips the engine's check; the proof is consumed below.
    grant = org_deal_grant(conn, uid, deal, k.ORG_APPROVALS_RELEASE_DECIDE, conditions=("payment_related_only",),
                           step_up_gap=True)
    if grant is not None and not can_view_confidential_contract(conn, uid, deal):
        grant = None
    if grant is None:
        raise missing()
    if member["id"] in (release_row["requested_by_member_id"], release_row["approved_deliverable_by_member_id"]):
        raise conflict("A different person must give the second approval")
    if release_row["status"] != "pending_second_approval":
        raise conflict("This release is not waiting for a second approval")
    if approve:
        if deal["status"] != "active":
            raise conflict("Funds are frozen or the deal is not active")
        if step_up_event_id is None:
            raise HTTPException(403, "A fresh verification for this action is required")
        consume_step_up(conn, uid, step_up_event_id, "release_funds", "deal", deal["id"])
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
    if org_deal_grant(conn, uid, deal, k.ORG_DEALS_DEAL_COMPLETE, conditions=("own_deals",)) is None:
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
