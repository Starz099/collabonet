"""Ledger, refunds, second approval of releases and invoices. Payments are records: no provider is called."""
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import Field

from modules.notify import holders, notify
from modules.rbac import keys as k

from .approval_policy import effective_policy, may_decide
from .access import Context, conflict, missing
from .common import audit, consume_step_up, membership
from .deals import load_deal
from .payments import ledger_totals, settle_release
from .pdf import build
from .room_access import creator_action, need_org, org_action, room_settings
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/deals/{deal_id}/payments", tags=["payments"])
LIVE_REFUND = ("requested", "approved", "processing", "refunded")
Money = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class RefundRequest(Input):
    hold_id: UUID
    amount: Money
    reason: str
    note: Note | None = None


class RefundDecision(Input):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: Note | None = None
    step_up_event_id: UUID | None = None


class SecondApproval(Input):
    decision: str = Field(pattern="^(approved|rejected)$")
    note: Note | None = None
    step_up_event_id: UUID | None = None


def hold_balance(conn, hold_id, *, lock=False):
    """Amount of a hold that is neither released nor in a refund."""
    row = conn.execute("""
        SELECT h.id,h.amount,h.currency,h.status::text AS status,
          (SELECT COALESCE(sum(amount),0) FROM payment_releases WHERE hold_id=h.id AND status NOT IN ('cancelled','failed')) AS released,
          (SELECT COALESCE(sum(amount),0) FROM payment_refunds WHERE hold_id=h.id AND status::text=ANY(%s)) AS refunded
        FROM payment_holds h WHERE h.id=%s
        """ + (" FOR UPDATE OF h" if lock else ""), (list(LIVE_REFUND), hold_id)).fetchone()
    if row is not None:
        row["refundable"] = row["amount"] - row["released"] - row["refunded"]
    return row


@router.get("/ledger")
def ledger(deal_id: UUID, ctx: Context, limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    need_org(conn, uid, deal, "ledger_view")
    limit = limit or room_settings(conn)["activity_page_size"]
    entries = conn.execute("""
        SELECT id,entry_type::text AS entry_type,direction,amount,currency,hold_id,release_id,refund_id,note,created_at
        FROM payment_ledger WHERE deal_id=%s ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s
        """, (deal_id, limit, offset)).fetchall()
    return {"entries": entries, "totals": ledger_totals(conn, deal_id), "currency": deal["currency"]}


REFUND = """SELECT r.id,r.hold_id,r.amount,r.currency,r.reason::text AS reason,r.status::text AS status,r.request_note,
    r.decision_note,r.decided_at,r.refunded_at,r.created_at,ru.full_name AS requested_by_name,au.full_name AS approved_by_name,
    r.requested_by_member_id
    FROM payment_refunds r LEFT JOIN org_members rm ON rm.id=r.requested_by_member_id LEFT JOIN users ru ON ru.id=rm.user_id
    LEFT JOIN org_members am ON am.id=r.approved_by_member_id LEFT JOIN users au ON au.id=am.user_id"""


@router.get("/refunds")
def refunds(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    need_org(conn, uid, deal, "payments_amounts_view")
    rows = conn.execute(REFUND + " WHERE r.deal_id=%s ORDER BY r.created_at DESC,r.id", (deal_id,)).fetchall()
    holds = [hold_balance(conn, h["id"]) for h in conn.execute(
        "SELECT id FROM payment_holds WHERE deal_id=%s AND status IN ('held','partially_released') ORDER BY created_at",
        (deal_id,)).fetchall()]
    return {"refunds": rows, "holds": [{"id": h["id"], "amount": h["amount"], "refundable": h["refundable"],
                                         "currency": h["currency"]} for h in holds]}


@router.post("/refunds", status_code=201)
def request_refund(deal_id: UUID, data: RefundRequest, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = need_org(conn, uid, deal, "refund_request")
    if data.reason not in room_settings(conn)["refund_request_reasons"]:
        raise HTTPException(422, "This refund reason is not available")
    if deal["status"] in ("disputed",) or deal["funding_status"] == "frozen":
        raise conflict("Funds are frozen while a dispute is open")
    hold = hold_balance(conn, data.hold_id, lock=True)
    if hold is None or conn.execute("SELECT 1 FROM payment_holds WHERE id=%s AND deal_id=%s", (data.hold_id, deal_id)).fetchone() is None:
        raise missing()
    if hold["status"] not in ("held", "partially_released"):
        raise conflict("This hold cannot be refunded")
    if data.amount > hold["refundable"]:
        raise conflict(f"At most {hold['refundable']} {hold['currency']} can be refunded from this hold")
    row = conn.execute("""
        INSERT INTO payment_refunds(deal_id,hold_id,amount,currency,reason,requested_by_member_id,request_note)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (deal_id, data.hold_id, data.amount, hold["currency"], data.reason, grant["member_id"], data.note)).fetchone()
    approvers = [u for u in holders(conn, deal["org_id"], k.ORG_PAYMENTS_REFUND_APPROVE, branch=deal["branch_id"]) if u != uid]
    notify(conn, approvers, "refund.requested", "A refund needs your approval", body=deal["title"], org_id=deal["org_id"],
           entity_type="payment_refund", entity_id=row["id"], deal_id=deal_id, deep_link=f"/brand/deals/{deal_id}")
    audit(conn, uid, "refund.requested", "payment_refund", row["id"], org_id=deal["org_id"], deal_id=deal_id,
          metadata={"amount": str(data.amount), "reason": data.reason})
    return conn.execute(REFUND + " WHERE r.id=%s", (row["id"],)).fetchone()


def issue_invoice(conn, deal_id, *, release_id=None, refund_id=None, kind, amount, currency):
    conn.execute("""
        INSERT INTO payment_invoices(invoice_number,deal_id,release_id,refund_id,kind,amount,currency)
        SELECT s.invoice_prefix || '-' || lpad(nextval('payment_invoice_seq')::text, 7, '0'),%s,%s,%s,%s,%s,%s
        FROM deal_room_settings s WHERE s.singleton AND NOT EXISTS (
            SELECT 1 FROM payment_invoices WHERE release_id=%s OR refund_id=%s)
        ON CONFLICT DO NOTHING
        """, (deal_id, release_id, refund_id, kind, amount, currency, release_id, refund_id))


@router.post("/refunds/{refund_id}/decision")
def decide_refund(deal_id: UUID, refund_id: UUID, data: RefundDecision, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = need_org(conn, uid, deal, "refund_approve")
    refund = conn.execute("SELECT * FROM payment_refunds WHERE id=%s AND deal_id=%s FOR UPDATE",
                          (refund_id, deal_id)).fetchone()
    if refund is None:
        raise missing()
    if refund["status"] != "requested":
        raise conflict("This refund was already decided")
    if refund["requested_by_member_id"] == grant["member_id"]:
        raise conflict("A different person must approve this refund")
    if data.decision == "rejected":
        conn.execute("""
            UPDATE payment_refunds SET status='cancelled',approved_by_member_id=%s,decision_note=%s,decided_at=now()
            WHERE id=%s
            """, (grant["member_id"], data.note, refund_id))
    else:
        if data.step_up_event_id is None:
            raise HTTPException(403, "A fresh verification for this action is required")
        if deal["funding_status"] == "frozen":
            raise conflict("Funds are frozen while a dispute is open")
        hold = hold_balance(conn, refund["hold_id"], lock=True)
        if hold["refundable"] < 0:
            raise conflict("The hold no longer covers this refund")
        consume_step_up(conn, uid, data.step_up_event_id, "refund_approve", "deal", deal_id)
        conn.execute("""
            UPDATE payment_refunds SET status='refunded',approved_by_member_id=%s,decision_note=%s,decided_at=now(),
                refunded_at=now(),provider_ref='record-only' WHERE id=%s
            """, (grant["member_id"], data.note, refund_id))
        conn.execute("""
            INSERT INTO payment_ledger(deal_id,hold_id,refund_id,entry_type,direction,amount,currency,note)
            VALUES (%s,%s,%s,'refund','out',%s,%s,'Recorded refund')
            """, (deal_id, refund["hold_id"], refund_id, refund["amount"], refund["currency"]))
        issue_invoice(conn, deal_id, refund_id=refund_id, kind="refund_receipt", amount=refund["amount"],
                      currency=refund["currency"])
        roll_up_after_refund(conn, deal, refund["hold_id"])
    requester = conn.execute("SELECT user_id FROM org_members WHERE id=%s", (refund["requested_by_member_id"],)).fetchone()
    notify(conn, [requester["user_id"]] if requester else [], "refund.decided", f"Your refund was {data.decision}",
           body=deal["title"], org_id=deal["org_id"], entity_type="payment_refund", entity_id=refund_id,
           deal_id=deal_id, deep_link=f"/brand/deals/{deal_id}")
    audit(conn, uid, f"refund.{data.decision}", "payment_refund", refund_id, org_id=deal["org_id"], deal_id=deal_id)
    return conn.execute(REFUND + " WHERE r.id=%s", (refund_id,)).fetchone()


def roll_up_after_refund(conn, deal, hold_id):
    hold = hold_balance(conn, hold_id)
    if hold["refundable"] <= 0:
        status = "refunded" if hold["released"] == 0 else "released"
        conn.execute("UPDATE payment_holds SET status=%s,updated_at=now() WHERE id=%s", (status, hold_id))
    totals = conn.execute("""
        SELECT d.total_amount,d.funding_status::text AS funding_status,
          (SELECT COALESCE(sum(amount),0) FROM payment_holds WHERE deal_id=d.id AND status NOT IN ('failed','cancelled')) AS held,
          (SELECT COALESCE(sum(amount),0) FROM payment_holds WHERE deal_id=d.id AND status='refunded') AS refunded_holds,
          (SELECT COALESCE(sum(amount),0) FROM payment_releases WHERE deal_id=d.id AND status IN ('approved','processing','paid')) AS released
        FROM deals d WHERE d.id=%s
        """, (deal["id"],)).fetchone()
    if totals["held"] == totals["total_amount"] and totals["refunded_holds"] == totals["held"] \
            and totals["funding_status"] in ("held", "partially_released", "frozen"):
        conn.execute("UPDATE deals SET funding_status='refunded',updated_at=now() WHERE id=%s", (deal["id"],))


@router.post("/releases/{release_id}/second-approval")
def second_approve(deal_id: UUID, release_id: UUID, data: SecondApproval, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = need_org(conn, uid, deal, "release_second_approve")
    member = membership(conn, uid, deal["org_id"])
    release = conn.execute("SELECT * FROM payment_releases WHERE id=%s AND deal_id=%s FOR UPDATE",
                           (release_id, deal_id)).fetchone()
    if release is None:
        raise missing()
    if release["status"] != "pending_second_approval":
        raise conflict("This release is not waiting for a second approval")
    if member["id"] in (release["requested_by_member_id"], release["approved_deliverable_by_member_id"]):
        raise conflict("A different person must give the second approval")
    if not may_decide(effective_policy(conn, deal["org_id"], "release_second_approval"), grant, release["amount"]):
        raise missing()
    if data.decision == "approved":
        if data.step_up_event_id is None:
            raise HTTPException(403, "A fresh verification for this action is required")
        if deal["status"] != "active":
            raise conflict("Funds are frozen or the deal is not active")
        consume_step_up(conn, uid, data.step_up_event_id, "release_funds", "deal", deal_id)
        conn.execute("""
            UPDATE payment_releases SET second_approver_member_id=%s,second_approved_at=now(),status='approved'
            WHERE id=%s
            """, (member["id"], release_id))
        settle_release(conn, deal, release_id)
    else:
        conn.execute("UPDATE payment_releases SET status='cancelled' WHERE id=%s", (release_id,))
    if release["second_approval_request_id"]:
        conn.execute("""
            UPDATE approval_requests SET status=%s,decided_by_member_id=%s,decided_at=now(),decision_note=%s
            WHERE id=%s AND status='pending'
            """, (data.decision, member["id"], data.note, release["second_approval_request_id"]))
    requester = conn.execute("SELECT user_id FROM org_members WHERE id=%s", (release["requested_by_member_id"],)).fetchone()
    notify(conn, [requester["user_id"]] if requester else [], "release.second_approval_decided",
           f"The second approval was {data.decision}", body=deal["title"], org_id=deal["org_id"],
           entity_type="payment_release", entity_id=release_id, deal_id=deal_id, deep_link=f"/brand/deals/{deal_id}")
    audit(conn, uid, f"release.second_approval_{data.decision}", "payment_release", release_id, org_id=deal["org_id"],
          deal_id=deal_id)
    return conn.execute("SELECT id,status::text AS status,second_approved_at,paid_at FROM payment_releases WHERE id=%s",
                        (release_id,)).fetchone()


def invoice_access(conn, uid, deal):
    """'brand' sees every receipt, 'creator' sees only the ones for money paid to them."""
    if org_action(conn, uid, deal, "invoices_download") is not None:
        return "brand"
    if creator_action(conn, uid, deal, "invoices_download") is not None:
        return "creator"
    raise missing()


@router.get("/invoices")
def invoices(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party = invoice_access(conn, uid, deal)
    # Receipts are created the first time they are listed, from what the ledger already recorded.
    for row in conn.execute("SELECT id,amount,currency FROM payment_releases WHERE deal_id=%s AND status='paid'",
                            (deal_id,)).fetchall():
        issue_invoice(conn, deal_id, release_id=row["id"], kind="release_receipt", amount=row["amount"],
                      currency=row["currency"])
    rows = conn.execute("""
        SELECT id,invoice_number,kind,amount,currency,issued_at,release_id,refund_id FROM payment_invoices
        WHERE deal_id=%s AND (%s OR kind='release_receipt') ORDER BY issued_at DESC,invoice_number
        """, (deal_id, party == "brand")).fetchall()
    return {"invoices": rows}


@router.get("/invoices/{invoice_id}/pdf")
def invoice_pdf(deal_id: UUID, invoice_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party = invoice_access(conn, uid, deal)
    row = conn.execute("""
        SELECT i.*,o.name AS organization_name,c.display_name AS creator_name FROM payment_invoices i
        JOIN deals d ON d.id=i.deal_id JOIN organizations o ON o.id=d.org_id JOIN creators c ON c.id=d.creator_id
        WHERE i.id=%s AND i.deal_id=%s AND (%s OR i.kind='release_receipt')
        """, (invoice_id, deal_id, party == "brand")).fetchone()
    if row is None:
        raise missing()
    title = "Payment receipt" if row["kind"] == "release_receipt" else "Refund receipt"
    body = build([("h1", title), ("body", f"Number: {row['invoice_number']}"),
                  ("body", f"Issued: {row['issued_at']:%Y-%m-%d}"),
                  ("body", f"Deal: {deal['deal_number']}, {deal['title']}"),
                  ("body", f"Company: {row['organization_name']}"), ("body", f"Creator: {row['creator_name']}"),
                  ("h2", f"Amount: {row['amount']} {row['currency']}"),
                  ("body", "This receipt records a payment held and released through CollaboNet. "
                           "It is a record, not a tax invoice.")])
    return Response(body, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{row["invoice_number"]}.pdf"', "Cache-Control": "private, no-store"})
