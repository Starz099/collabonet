"""Deal room, creator side: who may do what on the contract (with the delegated signing cap),
earnings history and the creator's invoice list. Options and page sizes come from deal_room_settings."""
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from modules.rbac import keys as k

from .access import Context, creator_grant, missing
from .agency import agency_source, notice
from .deals import load_deal
from .payment_extras import issue_invoice
from .room_access import room_settings

router = APIRouter(prefix="/api/v1", tags=["creator deal room"])
UPCOMING = ("requested", "pending_second_approval", "approved", "processing")
RELEASE = """
SELECT r.id,r.amount,r.currency,r.status::text AS status,r.paid_at,r.created_at,d.id AS deal_id,d.deal_number,
    d.title AS deal_title,o.name AS organization_name,m.title AS milestone_title,
    i.id AS invoice_id,i.invoice_number
FROM payment_releases r JOIN deals d ON d.id=r.deal_id JOIN organizations o ON o.id=d.org_id
LEFT JOIN milestones m ON m.id=r.milestone_id LEFT JOIN payment_invoices i ON i.release_id=r.id"""


def need_creator_key(conn, uid, creator_id, key, deal_id=None):
    if creator_grant(conn, uid, creator_id, key, deal_id=deal_id) is None:
        raise missing()


def paging(settings, limit, offset, name):
    return limit or settings[name], offset


def verdict(allowed, reason=None):
    return {"allowed": allowed, "reason": None if allowed else reason}


@router.get("/deals/{deal_id}/room/creator-context")
def creator_context(deal_id: UUID, ctx: Context):
    """The creator side's authority on the current contract version, with a plain reason for every action that is off.
    A manager signs only inside the cap the creator set; accepting a version stays with the creator."""
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    who = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_CONTRACTS_TERMS_VIEW, deal_id=deal_id)
    if who is None:
        raise missing()
    manager = who["manager_id"] is not None
    version = conn.execute("""
        SELECT id,version_no,status::text AS status,authored_by_party::text AS authored_by_party,total_amount,currency
        FROM contract_versions WHERE id=%s
        """, (deal["current_version_id"],)).fetchone() if deal["current_version_id"] else None
    held = lambda key: creator_grant(conn, uid, deal["creator_id"], key, deal_id=deal_id,  # noqa: E731
                                        step_up_gap=True) is not None
    their_turn = bool(version) and deal["status"] == "negotiating" and version["status"] == "sent" \
        and version["authored_by_party"] == "brand"
    wait = "Wait for the other side's version"
    actions = {
        "counter": verdict(held(k.CREATOR_CONTRACTS_VERSION_PROPOSE) and their_turn,
                           wait if not their_turn else "Your role cannot propose or counter a contract"),
        "request_changes": verdict(held(k.CREATOR_CONTRACTS_CHANGES_REQUEST) and their_turn,
                                   wait if not their_turn else "Your role cannot request changes"),
    }
    accepted = bool(version) and deal["status"] == "negotiating" and version["status"] == "sent" \
        and version["authored_by_party"] == "brand"
    if manager:
        actions["accept"] = verdict(False, "Only the creator accepts a contract version")
    else:
        actions["accept"] = verdict(accepted, wait)
    signing = bool(version) and deal["status"] == "pending_signature" and version["status"] == "accepted"
    delegated = {"enabled": bool(who.get("delegated_signing_enabled")) if manager else None,
                 "cap": who.get("delegated_signing_cap") if manager else None,
                 "currency": who.get("delegated_signing_currency") if manager else None}
    source = agency_source(conn, deal)
    if not signing:
        actions["sign"] = verdict(False, "There is nothing to sign yet")
    elif not manager:
        actions["sign"] = verdict(True)
    elif source is not None:  # an agency sourced this deal: delegated signing is off, whatever the creator set
        actions["sign"] = verdict(False, notice(conn, "delegated_signing_off"))
    elif not held(k.CREATOR_CONTRACTS_SIGNATURE_SIGN_DELEGATED):
        actions["sign"] = verdict(False, "Your role cannot sign for the creator")
    elif who["ask_me_first"]:
        actions["sign"] = verdict(False, "The creator has Ask me first on: the creator signs this")
    elif not delegated["enabled"]:
        actions["sign"] = verdict(False, "The creator has not turned on delegated signing for you")
    elif delegated["currency"] != version["currency"]:
        actions["sign"] = verdict(False, f"Your signing cap is in {delegated['currency']}, this contract is in {version['currency']}")
    elif delegated["cap"] < version["total_amount"]:
        actions["sign"] = verdict(False, f"This contract is above your signing cap of {delegated['cap']} {delegated['currency']}")
    else:
        actions["sign"] = verdict(True)
    return {"role": "manager" if manager else "creator", "ask_me_first": bool(who["ask_me_first"]) if manager else False,
            "delegated_signing": delegated, "version": version, "actions": actions, "agency_source": source,
            "agency_conflict": source["conflict_banner"] if source and source["conflict"] else None}


def visible_deals(conn, uid, creator_id, key):
    """The creator's deals this caller may see money for: a manager can be denied single deals."""
    rows = conn.execute("SELECT id FROM deals WHERE creator_id=%s", (creator_id,)).fetchall()
    return [r["id"] for r in rows if creator_grant(conn, uid, creator_id, key, deal_id=r["id"])]


@router.get("/creators/{creator_id}/earnings")
def earnings(creator_id: UUID, ctx: Context, status: str | None = None, deal_id: UUID | None = None,
             limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0)):
    """Money released to this creator, newest first, with totals per currency. `deal_id` narrows it to one deal."""
    conn, uid = ctx
    need_creator_key(conn, uid, creator_id, k.CREATOR_MONEY_EARNINGS_VIEW, deal_id)
    settings = room_settings(conn)
    options = settings["earnings_status_options"]
    if status is not None and status not in options:
        raise HTTPException(422, "Unknown status filter")
    limit, offset = paging(settings, limit, offset, "earnings_page_size")
    where = "d.creator_id=%(creator)s AND d.id=ANY(%(visible)s) AND (%(deal)s::uuid IS NULL OR d.id=%(deal)s) AND r.status::text<>ALL(%(hidden)s)"
    params = {"visible": visible_deals(conn, uid, creator_id, k.CREATOR_MONEY_EARNINGS_VIEW),
              "creator": creator_id, "deal": deal_id, "hidden": ["cancelled", "failed"],
              "status": status, "upcoming": list(UPCOMING), "limit": limit, "offset": offset}
    rows = conn.execute(f"""{RELEASE} WHERE {where}
        AND (%(status)s::text IS NULL OR (%(status)s='paid' AND r.status='paid')
             OR (%(status)s='upcoming' AND r.status::text=ANY(%(upcoming)s)))
        ORDER BY COALESCE(r.paid_at,r.created_at) DESC,r.id LIMIT %(limit)s OFFSET %(offset)s""", params).fetchall()
    totals = conn.execute(f"""
        SELECT r.currency,COALESCE(sum(r.amount) FILTER (WHERE r.status='paid'),0) AS paid,
               COALESCE(sum(r.amount) FILTER (WHERE r.status::text=ANY(%(upcoming)s)),0) AS upcoming
        FROM payment_releases r JOIN deals d ON d.id=r.deal_id WHERE {where} GROUP BY r.currency ORDER BY r.currency
        """, params).fetchall()
    return {"releases": rows, "totals": totals, "status_options": options, "limit": limit, "offset": offset}


@router.get("/creators/{creator_id}/invoices")
def creator_invoices(creator_id: UUID, ctx: Context, deal_id: UUID | None = None,
                     limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0)):
    """Receipts for money paid to this creator, across deals. The PDF is the deal's own invoice download."""
    conn, uid = ctx
    need_creator_key(conn, uid, creator_id, k.CREATOR_MONEY_INVOICES_DOWNLOAD, deal_id)
    limit, offset = paging(room_settings(conn), limit, offset, "earnings_page_size")
    visible = visible_deals(conn, uid, creator_id, k.CREATOR_MONEY_INVOICES_DOWNLOAD)
    # Receipts are created the first time they are listed, from releases the ledger already marks paid.
    for row in conn.execute("""
            SELECT r.id,r.deal_id,r.amount,r.currency FROM payment_releases r JOIN deals d ON d.id=r.deal_id
            WHERE d.creator_id=%s AND d.id=ANY(%s) AND r.status='paid' AND (%s::uuid IS NULL OR d.id=%s)
            """, (creator_id, visible, deal_id, deal_id)).fetchall():
        issue_invoice(conn, row["deal_id"], release_id=row["id"], kind="release_receipt", amount=row["amount"],
                      currency=row["currency"])
    rows = conn.execute("""
        SELECT i.id,i.invoice_number,i.kind,i.amount,i.currency,i.issued_at,i.deal_id,d.deal_number,d.title AS deal_title,
            o.name AS organization_name
        FROM payment_invoices i JOIN deals d ON d.id=i.deal_id JOIN organizations o ON o.id=d.org_id
        WHERE d.creator_id=%s AND d.id=ANY(%s) AND i.kind='release_receipt' AND (%s::uuid IS NULL OR d.id=%s)
        ORDER BY i.issued_at DESC,i.invoice_number LIMIT %s OFFSET %s
        """, (creator_id, visible, deal_id, deal_id, limit, offset)).fetchall()
    return {"invoices": rows, "limit": limit, "offset": offset}

