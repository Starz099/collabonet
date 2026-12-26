"""Disputes (evidence, mediator, responses, panel) and two-way deal reviews (sections 15 and 16)."""
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field

from modules.demo.router import require_demo
from modules.rbac import keys as k

from .access import Context, conflict, creator_grant, missing, org_grant
from .common import audit, consume_step_up
from .contract_access import can_view_confidential_contract
from .deals import deal_access, load_deal, org_deal_grant
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1", tags=["disputes and reviews"])
STEP_UP = "A fresh verification for this action is required"
WINDOW_CLOSED = "The evidence window is closed."
MODEL = "collabonet-rules-mediator-v1"
AUTO_LIMIT = Decimal(300000)
RATIONALE = {
    "no_submission": "No submission was made by the deadline. The held amount returns to the brand.",
    "creator_favor": "The creator delivered against the contract and the brand did not complete review. "
                     "Release to the creator.",
    "brand_favor": "The deliverable does not meet the acceptance criteria and rounds were used. Refund the brand.",
    "split": "Both sides share responsibility. A split follows the work delivered.",
}
DISPUTE = """SELECT x.id,x.deal_id,x.status::text AS status,x.reason::text AS reason,
    x.raised_by_party::text AS raised_by_party,x.deliverable_id,x.amount_in_dispute,x.requested_by_user_id,
    x.requested_via_manager_id,u.full_name AS requested_by_name,x.requested_at,x.confirmed_at,x.evidence_closes_at,
    (x.status='evidence_open' AND now()<=x.evidence_closes_at) AS window_open,x.resolved_at
    FROM disputes x JOIN users u ON u.id=x.requested_by_user_id"""


class DisputeInput(Input):
    statement: Note
    step_up_event_id: UUID | None = None


class Evidence(Input):
    statement: Note


class Answer(Input):
    decision: Literal["accept", "reject"]
    step_up_event_id: UUID | None = None
    reason: Note | None = None


class ReviewInput(Input):
    rating: int = Field(ge=1, le=5)
    body: Note
    step_up_event_id: UUID | None = None


# ---------------------------------------------------------------- read models
def latest_assessment(conn, dispute_id):
    return conn.execute("""
        SELECT id,brand_score,creator_score,recommended_outcome::text AS recommended_outcome,recommended_creator_share,
            confidence,auto_eligible,rationale,created_at
        FROM dispute_ai_assessments WHERE dispute_id=%s ORDER BY run_no DESC LIMIT 1
        """, (dispute_id,)).fetchone()


def amounts_hidden(conn, uid, deal, party):
    """True for a brand-side caller who may not see the amounts of a confidential contract."""
    return party == "brand" and not can_view_confidential_contract(conn, uid, deal)


def render(conn, dispute_id, details, hide_amounts=False):
    """The dispute read object. Managers without the dispute-details toggle get no statements or scores."""
    row = conn.execute(DISPUTE + " WHERE x.id=%s", (dispute_id,)).fetchone()
    evidence = conn.execute("""
        SELECT e.id,e.party::text AS party,e.kind::text AS kind,e.statement,e.url,u.full_name AS submitted_by_name,
            (e.submitted_via_manager_id IS NOT NULL) AS via_manager,e.created_at
        FROM dispute_evidence e JOIN users u ON u.id=e.submitted_by_user_id
        WHERE e.dispute_id=%s ORDER BY e.created_at,e.id
        """, (dispute_id,)).fetchall()
    request = conn.execute("""
        SELECT id,status::text AS status,reason FROM approval_requests WHERE subject_type='dispute' AND subject_id=%s
        ORDER BY created_at DESC,id LIMIT 1
        """, (dispute_id,)).fetchone()
    # Until confirmation the opening statement is the reason on the approval request.
    opening = next((e["statement"] for e in evidence if e["party"] == row["raised_by_party"] and e["kind"] == "statement"),
                   request["reason"] if request else None)
    assessment = latest_assessment(conn, dispute_id)
    responses = {"brand": None, "creator": None}
    if assessment:
        for answer in conn.execute("""
                SELECT party::text AS party,decision::text AS decision FROM dispute_party_responses WHERE assessment_id=%s
                """, (assessment["id"],)):
            responses[answer["party"]] = answer["decision"]
    resolution = conn.execute("""
        SELECT outcome::text AS outcome,decided_via::text AS decided_via,creator_share,creator_amount,
            brand_refund_amount,decided_at
        FROM dispute_resolutions WHERE dispute_id=%s
        """, (dispute_id,)).fetchone()
    pending = row["status"] == "pending_confirmation" and request is not None and request["status"] == "pending"
    out = {
        "id": row["id"], "status": row["status"], "reason": row["reason"], "raised_by_party": row["raised_by_party"],
        "deliverable_id": row["deliverable_id"], "amount_in_dispute": row["amount_in_dispute"],
        "summary": opening if details else None, "requested_by_name": row["requested_by_name"],
        "requested_at": row["requested_at"], "confirmed_at": row["confirmed_at"],
        "evidence_closes_at": row["evidence_closes_at"], "resolved_at": row["resolved_at"],
        "approval_request_id": request["id"] if pending else None, "can_view_details": details,
        "evidence": evidence if details else [], "assessment": assessment if details else None,
        "responses": responses, "resolution": resolution,
    }
    if hide_amounts:  # confidential contract: amounts are omitted, not blanked
        out.pop("amount_in_dispute")
        if resolution:
            out["resolution"] = {key: value for key, value in resolution.items()
                                  if key not in ("creator_amount", "brand_refund_amount")}
    return out


def sees_details(conn, uid, deal, manager_id):
    return manager_id is None or creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DISPUTES_DETAILS_VIEW,
                                               deal_id=deal["id"]) is not None


def deal_dispute(conn, uid, deal, party, grant):
    """The deal's latest dispute that was not cancelled, for the deal workspace."""
    row = conn.execute("""
        SELECT id FROM disputes WHERE deal_id=%s AND status<>'cancelled' ORDER BY requested_at DESC,created_at DESC,id
        LIMIT 1
        """, (deal["id"],)).fetchone()
    if row is None:
        return None
    return render(conn, row["id"], party == "brand" or sees_details(conn, uid, deal, grant.get("manager_id")),
                  amounts_hidden(conn, uid, deal, party))


def deal_reviews(conn, deal, party):
    """Both reviews, blind until the cycle is revealed. Brand reviews are signed by the brand and branch."""
    out = {"revealed": False, "closes_at": None, "brand": None, "creator": None}
    cycle = conn.execute("SELECT id,closes_at,revealed_at FROM review_cycles WHERE deal_id=%s", (deal["id"],)).fetchone()
    if cycle is None:
        return out
    out.update(revealed=cycle["revealed_at"] is not None, closes_at=cycle["closes_at"])
    for row in conn.execute("""
            SELECT r.direction::text AS direction,r.overall_rating AS rating,r.body,r.submitted_at,
                CASE WHEN r.direction='brand_to_creator' THEN o.name || COALESCE(', ' || b.name,'')
                     ELSE c.display_name END AS by
            FROM reviews r JOIN organizations o ON o.id=r.org_id JOIN creators c ON c.id=r.creator_id
            LEFT JOIN org_branches b ON b.id=r.branch_id
            WHERE r.cycle_id=%s AND r.status='submitted'
            """, (cycle["id"],)):
        side = "brand" if row["direction"] == "brand_to_creator" else "creator"
        out[side] = ({"submitted": True, "rating": row["rating"], "body": row["body"], "by": row["by"],
                      "submitted_at": row["submitted_at"]} if side == party or out["revealed"] else {"submitted": True})
    return out


# ---------------------------------------------------------------- shared workflow
def load_dispute(conn, deal_id, dispute_id):
    row = conn.execute(DISPUTE + " WHERE x.id=%s AND x.deal_id=%s FOR UPDATE OF x", (dispute_id, deal_id)).fetchone()
    if row is None:
        raise missing()
    return row


def scope(deal, party, manager_id=None):
    """Audit context, so entries land in the brand or creator activity lists."""
    if party == "brand":
        return {"org_id": deal["org_id"]}
    return {"creator_id": deal["creator_id"], "manager_id": manager_id}


def at_stake(conn, deal_id):
    """Money still in live holds: what confirming a dispute freezes."""
    return conn.execute("""
        SELECT COALESCE(sum(h.amount
            - (SELECT COALESCE(sum(r.amount),0) FROM payment_releases r
               WHERE r.hold_id=h.id AND r.status IN ('approved','processing','paid'))
            - (SELECT COALESCE(sum(f.amount),0) FROM payment_refunds f
               WHERE f.hold_id=h.id AND f.status NOT IN ('cancelled','failed'))),0) AS amount
        FROM payment_holds h WHERE h.deal_id=%s AND h.status IN ('held','partially_released')
        """, (deal_id,)).fetchone()["amount"]


def grounds(conn, deal_id):
    """A dispute needs a missed deadline or a deliverable whose included revision rounds are used up."""
    item = conn.execute("""
        SELECT id FROM deliverables WHERE deal_id=%s AND status NOT IN ('approved','rejected') AND due_at<now()
        ORDER BY position LIMIT 1
        """, (deal_id,)).fetchone()
    if item:
        return "deadline_missed", item["id"]
    item = conn.execute("""
        SELECT id FROM deliverables WHERE deal_id=%s AND status='changes_requested' AND revisions_used>=rounds_included
        ORDER BY position LIMIT 1
        """, (deal_id,)).fetchone()
    if item:
        return "revision_rounds_exhausted", item["id"]
    raise conflict("Disputes open only after the included revision rounds are used or a deadline is missed.")


def confirm(conn, uid, dispute_id, proof_id, statement):
    """Confirming freezes the deal and its live holds (fn_dispute_freeze) and opens a 72 hour evidence window."""
    row = conn.execute("SELECT * FROM disputes WHERE id=%s", (dispute_id,)).fetchone()
    amount = at_stake(conn, row["deal_id"])
    conn.execute("""
        UPDATE disputes SET status='evidence_open',confirmed_by_user_id=%s,confirm_step_up_event_id=%s,confirmed_at=now(),
            evidence_opens_at=now(),evidence_closes_at=now()+interval '72 hours',amount_in_dispute=%s
        WHERE id=%s
        """, (uid, proof_id, amount, dispute_id))
    conn.execute("""
        INSERT INTO dispute_evidence(dispute_id,party,kind,submitted_by_user_id,submitted_via_manager_id,statement)
        VALUES (%s,%s,'statement',%s,%s,%s)
        """, (dispute_id, row["raised_by_party"], row["requested_by_user_id"], row["requested_via_manager_id"], statement))


def request_decider(conn, uid, org_id, request):
    """Whoever may raise the dispute outright confirms it. No condition is accepted, so a grant that only lets
    someone request a dispute (request_then_confirm) cannot confirm one."""
    grant = org_grant(conn, uid, org_id, k.ORG_DISPUTES_DISPUTE_RAISE, branch=request["branch_id"], step_up=True)
    if grant is None:
        return None
    return grant


def decide_request(conn, uid, request, approve, step_up_event_id):
    """Approvals queue decision on a dispute request: confirm it (funds freeze) or cancel it."""
    if request_decider(conn, uid, request["org_id"], request) is None:
        raise missing()
    found = conn.execute("SELECT deal_id FROM disputes WHERE id=%s", (request["subject_id"],)).fetchone()
    if found is None:
        raise missing()
    deal = load_deal(conn, found["deal_id"], lock=True)
    dispute = load_dispute(conn, deal["id"], request["subject_id"])
    if dispute["status"] != "pending_confirmation":
        raise conflict("This request was already decided")
    if not approve:
        conn.execute("UPDATE disputes SET status='cancelled',cancelled_at=now() WHERE id=%s", (dispute["id"],))
        audit(conn, uid, "dispute.cancelled", "dispute", dispute["id"], org_id=deal["org_id"], deal_id=deal["id"])
        return
    if step_up_event_id is None:
        raise HTTPException(403, STEP_UP)
    if deal["status"] != "active":
        raise conflict("The deal is no longer active.")
    proof = consume_step_up(conn, uid, step_up_event_id, "dispute_action", "deal", deal["id"])
    confirm(conn, uid, dispute["id"], proof["id"], request["reason"])
    audit(conn, uid, "dispute.raised", "dispute", dispute["id"], org_id=deal["org_id"], deal_id=deal["id"])


def recommend(facts, amount):
    """Rules mediator, a port of aiMediate in apps/web/src/lib/deal.js."""
    def clamp(value, low, high):
        return max(low, min(high, value))

    subs, exhausted, overdue = facts["subs"] > 0, facts["exhausted"], facts["overdue_no_sub"]
    creator = clamp(50 + 22 * subs + 8 * (facts["creator_msgs"] > 1) + 10 * (facts["creator_ev"] > 0)
                    - 28 * overdue, 5, 98)
    brand = clamp(58 + 8 * (facts["brand_msgs"] > 1) + 10 * (facts["brand_ev"] > 0)
                  - 14 * (subs and not exhausted) - 10 * exhausted, 5, 98)
    diff = creator - brand
    if overdue and not subs:
        outcome, share, rationale = "brand_favor", 0, RATIONALE["no_submission"]
    elif diff >= 15:
        outcome, share, rationale = "creator_favor", 100, RATIONALE["creator_favor"]
    elif diff <= -15:
        outcome, share, rationale = "brand_favor", 0, RATIONALE["brand_favor"]
    else:
        outcome, share, rationale = "split", clamp(round(50 + diff), 20, 80), RATIONALE["split"]
    confidence = Decimal("0.850") if abs(diff) >= 15 else Decimal("0.550")
    return {"creator_score": creator, "brand_score": brand, "recommended_outcome": outcome,
            "recommended_creator_share": share, "confidence": confidence, "rationale": rationale,
            "auto_eligible": confidence >= Decimal("0.8") and (amount or 0) < AUTO_LIMIT}


def mediate(conn, deal, dispute):
    facts = conn.execute("""
        SELECT (SELECT count(*) FROM deliverable_submissions s JOIN deliverables d ON d.id=s.deliverable_id
                WHERE d.deal_id=%(deal)s) AS subs,
            EXISTS (SELECT 1 FROM deliverables d WHERE d.deal_id=%(deal)s AND d.status NOT IN ('approved','rejected')
                AND d.due_at<now() AND NOT EXISTS (SELECT 1 FROM deliverable_submissions s WHERE s.deliverable_id=d.id))
                AS overdue_no_sub,
            EXISTS (SELECT 1 FROM deliverables d WHERE d.deal_id=%(deal)s AND d.revisions_used>=d.rounds_included
                AND d.status IN ('changes_requested','disputed')) AS exhausted,
            (SELECT count(*) FROM chat_messages m JOIN chat_participants p ON p.id=m.sender_participant_id
             WHERE m.thread_id=%(thread)s AND p.side='creator' AND m.kind<>'system' AND m.deleted_at IS NULL)
                AS creator_msgs,
            (SELECT count(*) FROM chat_messages m JOIN chat_participants p ON p.id=m.sender_participant_id
             WHERE m.thread_id=%(thread)s AND p.side='brand' AND m.kind<>'system' AND m.deleted_at IS NULL)
                AS brand_msgs,
            (SELECT count(*) FROM dispute_evidence WHERE dispute_id=%(dispute)s AND party='creator') AS creator_ev,
            (SELECT count(*) FROM dispute_evidence WHERE dispute_id=%(dispute)s AND party='brand') AS brand_ev
        """, {"deal": deal["id"], "thread": deal["thread_id"], "dispute": dispute["id"]}).fetchone()
    result = recommend(facts, dispute["amount_in_dispute"])
    return conn.execute("""
        INSERT INTO dispute_ai_assessments(dispute_id,run_no,model,brand_score,creator_score,recommended_outcome,
            recommended_creator_share,confidence,auto_eligible,rationale,inputs)
        SELECT %s,COALESCE(max(run_no),0)+1,%s,%s,%s,%s,%s,%s,%s,%s,%s FROM dispute_ai_assessments WHERE dispute_id=%s
        RETURNING id,recommended_outcome::text AS recommended_outcome,recommended_creator_share,auto_eligible,rationale
        """, (dispute["id"], MODEL, result["brand_score"], result["creator_score"], result["recommended_outcome"],
              result["recommended_creator_share"], result["confidence"], result["auto_eligible"], result["rationale"],
              Jsonb(dict(facts)), dispute["id"])).fetchone()


def resolve(conn, uid, deal, dispute, outcome, share, via, assessment_id, audit_scope):
    """Apply an outcome: pay the creator's share and refund the rest out of the frozen holds, then close the deal."""
    amount = dispute["amount_in_dispute"] or Decimal(0)
    share = Decimal(share)
    to_creator = (amount * share / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    to_brand = amount - to_creator
    conn.execute("""
        INSERT INTO dispute_resolutions(dispute_id,decided_via,assessment_id,outcome,creator_share,creator_amount,
            brand_refund_amount,applied_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,now())
        """, (dispute["id"], via, assessment_id, outcome, share, to_creator, to_brand))
    # A release still waiting for its second approval would spend the frozen hold twice.
    stale = conn.execute("""
        UPDATE payment_releases SET status='cancelled' WHERE deal_id=%s AND status IN ('requested','pending_second_approval')
        RETURNING second_approval_request_id
        """, (deal["id"],)).fetchall()
    requests = [row["second_approval_request_id"] for row in stale if row["second_approval_request_id"]]
    if requests:
        conn.execute("UPDATE approval_requests SET status='cancelled' WHERE id=ANY(%s) AND status='pending'", (requests,))
    payee = conn.execute("SELECT payee_payout_account_id FROM deals WHERE id=%s", (deal["id"],)).fetchone()
    holds = conn.execute("""
        SELECT h.id,h.currency,h.amount
            - (SELECT COALESCE(sum(r.amount),0) FROM payment_releases r WHERE r.hold_id=h.id AND r.status NOT IN ('cancelled','failed'))
            - (SELECT COALESCE(sum(f.amount),0) FROM payment_refunds f WHERE f.hold_id=h.id AND f.status NOT IN ('cancelled','failed'))
            AS remaining
        FROM payment_holds h WHERE h.deal_id=%s AND h.status='frozen' ORDER BY h.created_at,h.id FOR UPDATE OF h
        """, (deal["id"],)).fetchall()
    if sum(hold["remaining"] for hold in holds) != amount:
        raise conflict("The frozen funds no longer match the amount in dispute.")
    creator_left, brand_left = to_creator, to_brand
    for hold in holds:
        paid = min(hold["remaining"], creator_left)
        if paid > 0:
            release = conn.execute("""
                INSERT INTO payment_releases(deal_id,hold_id,release_kind,dispute_id,amount,currency,status,
                    payee_payout_account_id,paid_at)
                VALUES (%s,%s,'dispute_resolution',%s,%s,%s,'paid',%s,now()) RETURNING id
                """, (deal["id"], hold["id"], dispute["id"], paid, hold["currency"],
                      payee["payee_payout_account_id"])).fetchone()["id"]
            conn.execute("""
                INSERT INTO payment_ledger(deal_id,hold_id,release_id,entry_type,direction,amount,currency,note)
                VALUES (%s,%s,%s,'release','out',%s,%s,'Dispute resolution')
                """, (deal["id"], hold["id"], release, paid, hold["currency"]))
        back = min(hold["remaining"] - paid, brand_left)
        if back > 0:
            refund = conn.execute("""
                INSERT INTO payment_refunds(deal_id,hold_id,amount,currency,reason,status,dispute_id,refunded_at)
                VALUES (%s,%s,%s,%s,'dispute_resolved','refunded',%s,now()) RETURNING id
                """, (deal["id"], hold["id"], back, hold["currency"], dispute["id"])).fetchone()["id"]
            conn.execute("""
                INSERT INTO payment_ledger(deal_id,hold_id,refund_id,entry_type,direction,amount,currency,note)
                VALUES (%s,%s,%s,'refund','out',%s,%s,'Dispute resolution')
                """, (deal["id"], hold["id"], refund, back, hold["currency"]))
        creator_left, brand_left = creator_left - paid, brand_left - back
        conn.execute("UPDATE payment_holds SET status=%s WHERE id=%s",
                     ("released" if paid > 0 else "refunded", hold["id"]))
    funding = "released" if to_creator > 0 else "refunded"
    conn.execute("""
        UPDATE milestones m SET status=%s,released_at=CASE WHEN %s THEN now() END
        WHERE m.deal_id=%s AND m.status NOT IN ('released','refunded','cancelled')
          AND NOT EXISTS (SELECT 1 FROM payment_releases r WHERE r.milestone_id=m.id
                          AND r.status IN ('approved','processing','paid'))
        """, (funding, funding == "released", deal["id"]))
    conn.execute("UPDATE deliverables SET status=%s,updated_at=now() WHERE deal_id=%s AND status='disputed'",
                 ("rejected" if outcome == "brand_favor" else "approved", deal["id"]))
    conn.execute("UPDATE deals SET status='completed',funding_status=%s,updated_at=now() WHERE id=%s",
                 (funding, deal["id"]))
    conn.execute("UPDATE disputes SET status='resolved',resolved_at=now() WHERE id=%s", (dispute["id"],))
    audit(conn, uid, "dispute.resolved", "dispute", dispute["id"], deal_id=deal["id"], **audit_scope,
          metadata={"outcome": outcome, "decided_via": via, "creator_amount": str(to_creator),
                    "brand_refund_amount": str(to_brand)})


# ---------------------------------------------------------------- disputes
def raiser(conn, uid, deal):
    """Who opens the dispute, whether it is confirmed at once and whether that needs a fresh verification."""
    grant = org_deal_grant(conn, uid, deal, k.ORG_DISPUTES_DISPUTE_RAISE, conditions=("request_then_confirm",),
                             step_up=True)
    if grant:
        return {"party": "brand", "member_id": grant["member_id"], "direct": grant["condition_key"] is None,
                "proof": True}
    grant = org_deal_grant(conn, uid, deal, k.ORG_DISPUTES_DISPUTE_REQUEST, conditions=("request_only",))
    if grant:
        return {"party": "brand", "member_id": grant["member_id"], "direct": False, "proof": False}
    creator = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DEALS_OVERVIEW_VIEW, deal_id=deal["id"])
    if creator is None:
        raise missing()
    if creator["manager_id"]:
        raise HTTPException(403, "Only the creator raises a dispute. A manager can prepare evidence.")
    return {"party": "creator", "member_id": None, "direct": True, "proof": True}


@router.post("/deals/{deal_id}/disputes", status_code=201)
def raise_dispute(deal_id: UUID, data: DisputeInput, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    actor = raiser(conn, uid, deal)
    if actor["proof"] and data.step_up_event_id is None:
        raise HTTPException(403, STEP_UP)
    if deal["status"] != "active":
        raise conflict("A dispute can be raised on an active deal.")
    if conn.execute("SELECT 1 FROM disputes WHERE deal_id=%s AND status NOT IN ('resolved','cancelled')",
                    (deal_id,)).fetchone():
        raise conflict("This deal already has an open dispute.")
    reason, item = grounds(conn, deal_id)
    proof = consume_step_up(conn, uid, data.step_up_event_id, "dispute_action", "deal", deal_id) if actor["proof"] else None
    dispute_id = conn.execute("""
        INSERT INTO disputes(deal_id,org_id,creator_id,deliverable_id,reason,raised_by_party,requested_by_user_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (deal_id, deal["org_id"], deal["creator_id"], item, reason, actor["party"], uid)).fetchone()["id"]
    if actor["direct"]:
        confirm(conn, uid, dispute_id, proof["id"], data.statement)
    else:
        conn.execute("""
            INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,requested_by_member_id,
                amount,currency,reason,required_permission)
            VALUES (%s,%s,'other','dispute',%s,%s,%s,%s,%s,%s) RETURNING id
            """, (deal["org_id"], deal["branch_id"], dispute_id, actor["member_id"], at_stake(conn, deal_id),
                  deal["currency"], data.statement, k.ORG_DISPUTES_DISPUTE_RAISE))
    audit(conn, uid, "dispute.raised" if actor["direct"] else "dispute.requested", "dispute", dispute_id,
          deal_id=deal_id, **scope(deal, actor["party"]), metadata={"reason": reason})
    return render(conn, dispute_id, True, amounts_hidden(conn, uid, deal, actor["party"]))


def participant(conn, uid, deal, key=k.ORG_DISPUTES_EVIDENCE_UPLOAD):
    """Brand members who work the deal (not view-only), the creator, or a manager who prepares evidence."""
    if org_deal_grant(conn, uid, deal, key, conditions=("own_deals",)):
        return "brand", None
    creator = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DISPUTES_EVIDENCE_PREPARE, deal_id=deal["id"])
    if creator is None:
        raise missing()
    return "creator", creator["manager_id"]


@router.post("/deals/{deal_id}/disputes/{dispute_id}/evidence", status_code=201)
def add_evidence(deal_id: UUID, dispute_id: UUID, data: Evidence, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    party, manager_id = participant(conn, uid, deal, k.ORG_DISPUTES_STATEMENT_WRITE)
    dispute = load_dispute(conn, deal_id, dispute_id)
    if not dispute["window_open"]:
        raise conflict(WINDOW_CLOSED)
    conn.execute("""
        INSERT INTO dispute_evidence(dispute_id,party,kind,submitted_by_user_id,submitted_via_manager_id,statement)
        VALUES (%s,%s,'statement',%s,%s,%s)
        """, (dispute_id, party, uid, manager_id, data.statement))
    audit(conn, uid, "dispute.evidence_added", "dispute", dispute_id, deal_id=deal_id, **scope(deal, party, manager_id))
    return render(conn, dispute_id, party == "brand" or sees_details(conn, uid, deal, manager_id),
                  amounts_hidden(conn, uid, deal, party))


@router.post("/deals/{deal_id}/disputes/{dispute_id}/close-evidence")
def close_evidence(deal_id: UUID, dispute_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    party, manager_id = participant(conn, uid, deal)
    dispute = load_dispute(conn, deal_id, dispute_id)
    if dispute["status"] != "evidence_open":
        raise conflict(WINDOW_CLOSED)
    conn.execute("UPDATE disputes SET status='ai_review' WHERE id=%s", (dispute_id,))
    assessment = mediate(conn, deal, dispute)
    conn.execute("UPDATE disputes SET status=%s WHERE id=%s",
                 ("awaiting_responses" if assessment["auto_eligible"] else "panel_review", dispute_id))
    audit(conn, uid, "dispute.ai_assessed", "dispute", dispute_id, deal_id=deal_id, **scope(deal, party, manager_id),
          metadata={"outcome": assessment["recommended_outcome"], "auto_eligible": assessment["auto_eligible"]})
    return render(conn, dispute_id, party == "brand" or sees_details(conn, uid, deal, manager_id),
                  amounts_hidden(conn, uid, deal, party))


def answerer(conn, uid, deal, dispute):
    grant = org_deal_grant(conn, uid, deal, k.ORG_DISPUTES_OUTCOME_DECIDE, conditions=("within_branch_limit",),
                             limit="budget", step_up=True)
    if grant:
        if grant["condition_key"] == "within_branch_limit":
            limit = grant["approval_limit"] if grant["authority_member_id"] else Decimal(0)
            if limit is not None and (dispute["amount_in_dispute"] or 0) > limit:
                return "brand", "over_limit"
        return "brand", None
    creator = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DEALS_OVERVIEW_VIEW, deal_id=deal["id"])
    if creator is None:
        raise missing()
    if creator["manager_id"]:
        raise HTTPException(403, "Only the creator accepts or rejects the AI outcome.")
    return "creator", None


@router.post("/deals/{deal_id}/disputes/{dispute_id}/responses", status_code=201)
def respond(deal_id: UUID, dispute_id: UUID, data: Answer, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    dispute = load_dispute(conn, deal_id, dispute_id)
    party, problem = answerer(conn, uid, deal, dispute)
    if data.step_up_event_id is None:
        raise HTTPException(403, STEP_UP)
    if dispute["status"] != "awaiting_responses":
        raise conflict("There is no recommendation to answer.")
    if problem == "over_limit":
        raise conflict("This amount is above your approval limit. Someone with approval authority must answer.")
    assessment = latest_assessment(conn, dispute_id)
    answers = {row["party"]: row["decision"] for row in conn.execute("""
        SELECT party::text AS party,decision::text AS decision FROM dispute_party_responses WHERE assessment_id=%s
        """, (assessment["id"],))}
    if party in answers:
        raise conflict("Your side already answered.")
    proof = consume_step_up(conn, uid, data.step_up_event_id, "dispute_action", "dispute", dispute_id)
    conn.execute("""
        INSERT INTO dispute_party_responses(assessment_id,dispute_id,party,decision,decided_by_user_id,step_up_event_id,reason)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        """, (assessment["id"], dispute_id, party, data.decision, uid, proof["id"], data.reason))
    audit(conn, uid, "dispute.responded", "dispute", dispute_id, deal_id=deal_id, **scope(deal, party),
          metadata={"decision": data.decision})
    other = answers.get("creator" if party == "brand" else "brand")
    if data.decision == "reject":
        conn.execute("UPDATE disputes SET status='panel_review' WHERE id=%s", (dispute_id,))
    elif other == "accept":
        resolve(conn, uid, deal, dispute, assessment["recommended_outcome"], assessment["recommended_creator_share"],
                "both_accepted_ai", assessment["id"], scope(deal, party))
    return render(conn, dispute_id, True)


@router.post("/demo/disputes/{dispute_id}/panel-decision", dependencies=[Depends(require_demo)])
def panel_decision(dispute_id: UUID, ctx: Context):
    """Demo stand-in for the staff review panel: the seeded panel reviewer votes the mediator's recommendation."""
    conn, uid = ctx
    found = conn.execute("SELECT deal_id FROM disputes WHERE id=%s", (dispute_id,)).fetchone()
    if found is None:
        raise missing()
    deal = load_deal(conn, found["deal_id"], lock=True)
    party, grant = deal_access(conn, uid, deal)
    dispute = load_dispute(conn, deal["id"], dispute_id)
    if dispute["status"] != "panel_review":
        raise conflict("This dispute is not with the review panel.")
    staff = conn.execute("""
        SELECT user_id FROM platform_staff WHERE staff_role='panel_reviewer' AND active ORDER BY created_at,user_id LIMIT 1
        """).fetchone()
    if staff is None:
        raise conflict("No panel reviewer is available.")
    assessment = latest_assessment(conn, dispute_id) or mediate(conn, deal, dispute)
    conn.execute("""
        INSERT INTO dispute_panel_members(dispute_id,staff_user_id,vote,creator_share,rationale,voted_at)
        VALUES (%s,%s,%s,%s,%s,now())
        ON CONFLICT (dispute_id,staff_user_id) DO UPDATE SET vote=excluded.vote,creator_share=excluded.creator_share,
            rationale=excluded.rationale,voted_at=excluded.voted_at
        """, (dispute_id, staff["user_id"], assessment["recommended_outcome"], assessment["recommended_creator_share"],
              assessment["rationale"]))
    manager_id = grant.get("manager_id") if party == "creator" else None
    resolve(conn, uid, deal, dispute, assessment["recommended_outcome"], assessment["recommended_creator_share"],
            "panel", assessment["id"], scope(deal, party, manager_id))
    return render(conn, dispute_id, party == "brand" or sees_details(conn, uid, deal, manager_id),
                  amounts_hidden(conn, uid, deal, party))


# ---------------------------------------------------------------- reviews
@router.post("/deals/{deal_id}/reviews", status_code=201)
def submit_review(deal_id: UUID, data: ReviewInput, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    member_id = None
    grant = org_deal_grant(conn, uid, deal, k.ORG_REVIEWS_REVIEW_SUBMIT, conditions=("only_if_deal_owner",))
    if grant:
        if grant["condition_key"] == "only_if_deal_owner" and grant["member_id"] != deal["owner_member_id"]:
            raise missing()
        party, direction, member_id = "brand", "brand_to_creator", grant["member_id"]
    else:
        creator = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DEALS_OVERVIEW_VIEW, deal_id=deal_id)
        if creator is None:
            raise missing()
        if creator["manager_id"]:
            raise HTTPException(403, "Only the creator submits the review.")
        if data.step_up_event_id is None:
            raise HTTPException(403, STEP_UP)
        party, direction = "creator", "creator_to_brand"
    if deal["status"] != "completed":
        raise conflict("Reviews open when the deal ends.")
    cycle = conn.execute("SELECT id,closes_at>now() AS open FROM review_cycles WHERE deal_id=%s FOR UPDATE",
                         (deal_id,)).fetchone()
    if cycle and conn.execute("SELECT 1 FROM reviews WHERE cycle_id=%s AND direction=%s",
                              (cycle["id"], direction)).fetchone():
        raise conflict("Your side already submitted a review.")
    if cycle and not cycle["open"]:
        raise conflict("The review window has closed.")
    if party == "creator":
        consume_step_up(conn, uid, data.step_up_event_id, "review_submit", "deal", deal_id)
    if cycle is None:
        cycle = conn.execute("""
            INSERT INTO review_cycles(deal_id,creator_id,org_id,branch_id,opens_at,closes_at)
            SELECT %s,%s,%s,%s,now(),now()+make_interval(days=>COALESCE(
                (SELECT review_window_days FROM org_settings WHERE org_id=%s),14))
            RETURNING id
            """, (deal_id, deal["creator_id"], deal["org_id"], deal["branch_id"], deal["org_id"])).fetchone()
    review_id = conn.execute("""
        INSERT INTO reviews(cycle_id,creator_id,org_id,branch_id,direction,status,author_user_id,author_member_id,
            overall_rating,body,submitted_at)
        VALUES (%s,%s,%s,%s,%s,'submitted',%s,%s,%s,%s,now()) RETURNING id
        """, (cycle["id"], deal["creator_id"], deal["org_id"], deal["branch_id"], direction, uid, member_id,
              data.rating, data.body)).fetchone()["id"]
    conn.execute("SELECT fn_reveal_due_reviews()")
    audit(conn, uid, "review.submitted", "review", review_id, deal_id=deal_id, **scope(deal, party),
          metadata={"rating": data.rating})
    return deal_reviews(conn, deal, party)
