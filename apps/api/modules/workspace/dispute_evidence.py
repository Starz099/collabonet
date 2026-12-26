"""Dispute evidence files and links, and the dispute pack PDF (flow v3 sections 10.13 and 19.8)."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import StringConstraints

from modules.notify import holders, notify
from modules.rbac import keys as k

from . import pdf, uploads
from .access import Context, conflict, creator_grant, missing
from .common import audit, consume_step_up
from .contract_access import can_view_confidential_contract
from .deals import load_deal, org_deal_grant
from .disputes import (
    STEP_UP,
    WINDOW_CLOSED,
    latest_assessment,
    load_dispute,
    participant,
    scope,
)
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1", tags=["dispute evidence"])
PURPOSE = "dispute_evidence"
Url = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000, pattern=r"^https?://[^\s\x00]+$")]


class FileEvidence(Input):
    file_id: UUID
    note: Note | None = None


class LinkEvidence(Input):
    url: Url
    note: Note | None = None


class Pack(Input):
    step_up_event_id: UUID | None = None


def viewer(conn, uid, deal):
    """The caller's side, if their role may read dispute details."""
    if org_deal_grant(conn, uid, deal, k.ORG_DISPUTES_DETAILS_VIEW, conditions=("own_deals", "view_only")):
        return "brand", None
    creator = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DISPUTES_DETAILS_VIEW, deal_id=deal["id"])
    if creator is None:
        raise missing()
    return "creator", creator["manager_id"]


def tell_other_side(conn, deal, party, action, dispute_id):
    title = f"New {action} in a dispute on {deal['title']}"
    if party == "brand":
        owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (deal["creator_id"],)).fetchone()
        notify(conn, [owner["owner_user_id"]], "dispute.evidence_added", title, creator_id=deal["creator_id"],
               entity_type="dispute", entity_id=dispute_id, deal_id=deal["id"],
               deep_link=f"/creator/deals/{deal['id']}", reason="deal_party")
    else:
        notify(conn, holders(conn, deal["org_id"], k.ORG_DISPUTES_DETAILS_VIEW, branch=deal["branch_id"],
                             owners=(deal["owner_member_id"], deal["backup_owner_member_id"])),
               "dispute.evidence_added", title, org_id=deal["org_id"], entity_type="dispute", entity_id=dispute_id,
               deal_id=deal["id"], deep_link=f"/brand/deals/{deal['id']}", reason="deal_party")


def open_dispute(conn, deal_id, dispute_id):
    dispute = load_dispute(conn, deal_id, dispute_id)
    if not dispute["window_open"]:
        raise conflict(WINDOW_CLOSED)
    return dispute


@router.get("/upload-rules/{purpose}")
def upload_rules(purpose: str, ctx: Context):
    return uploads.purpose_rules(ctx[0], purpose)


EVIDENCE = """
SELECT e.id,e.party::text AS party,e.kind::text AS kind,e.statement,e.url,e.note,e.file_id,f.original_name AS file_name,
    f.mime_type,f.size_bytes,f.scan_status::text AS scan_status,u.full_name AS submitted_by_name,
    (e.submitted_via_manager_id IS NOT NULL) AS via_manager,e.created_at
FROM dispute_evidence e JOIN users u ON u.id=e.submitted_by_user_id LEFT JOIN files f ON f.id=e.file_id"""


@router.get("/deals/{deal_id}/disputes/{dispute_id}/evidence")
def list_evidence(deal_id: UUID, dispute_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    viewer(conn, uid, deal)
    load_dispute(conn, deal_id, dispute_id)
    return {"evidence": conn.execute(EVIDENCE + " WHERE e.dispute_id=%s ORDER BY e.created_at,e.id",
                                     (dispute_id,)).fetchall(),
            "rules": uploads.purpose_rules(conn, PURPOSE)}


@router.post("/deals/{deal_id}/disputes/{dispute_id}/evidence/uploads", status_code=201)
def prepare_upload(deal_id: UUID, dispute_id: UUID, data: uploads.UploadRequest, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    participant(conn, uid, deal)
    open_dispute(conn, deal_id, dispute_id)
    return uploads.prepare(conn, uid, PURPOSE, data, dispute_id=dispute_id)


@router.post("/deals/{deal_id}/disputes/{dispute_id}/evidence/uploads/{file_id}/complete")
def complete_upload(deal_id: UUID, dispute_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    participant(conn, uid, deal)
    load_dispute(conn, deal_id, dispute_id)
    return uploads.complete(conn, uid, file_id, PURPOSE, dispute_id=dispute_id)


@router.post("/deals/{deal_id}/disputes/{dispute_id}/evidence/files", status_code=201)
def add_file(deal_id: UUID, dispute_id: UUID, data: FileEvidence, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    party, manager_id = participant(conn, uid, deal)
    open_dispute(conn, deal_id, dispute_id)
    uploads.consume(conn, uid, data.file_id, PURPOSE, dispute_id=dispute_id)
    evidence_id = conn.execute("""
        INSERT INTO dispute_evidence(dispute_id,party,kind,submitted_by_user_id,submitted_via_manager_id,file_id,note)
        VALUES (%s,%s,'file',%s,%s,%s,%s) RETURNING id
        """, (dispute_id, party, uid, manager_id, data.file_id, data.note)).fetchone()["id"]
    audit(conn, uid, "dispute.evidence_added", "dispute", dispute_id, deal_id=deal_id, **scope(deal, party, manager_id),
          metadata={"kind": "file"})
    tell_other_side(conn, deal, party, "file", dispute_id)
    return conn.execute(EVIDENCE + " WHERE e.id=%s", (evidence_id,)).fetchone()


@router.post("/deals/{deal_id}/disputes/{dispute_id}/evidence/links", status_code=201)
def add_link(deal_id: UUID, dispute_id: UUID, data: LinkEvidence, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    party, manager_id = participant(conn, uid, deal)
    open_dispute(conn, deal_id, dispute_id)
    evidence_id = conn.execute("""
        INSERT INTO dispute_evidence(dispute_id,party,kind,submitted_by_user_id,submitted_via_manager_id,url,note)
        VALUES (%s,%s,'link',%s,%s,%s,%s) RETURNING id
        """, (dispute_id, party, uid, manager_id, data.url, data.note)).fetchone()["id"]
    audit(conn, uid, "dispute.evidence_added", "dispute", dispute_id, deal_id=deal_id, **scope(deal, party, manager_id),
          metadata={"kind": "link"})
    tell_other_side(conn, deal, party, "link", dispute_id)
    return conn.execute(EVIDENCE + " WHERE e.id=%s", (evidence_id,)).fetchone()


@router.get("/deals/{deal_id}/disputes/{dispute_id}/evidence/{evidence_id}/download")
def download_evidence(deal_id: UUID, dispute_id: UUID, evidence_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    viewer(conn, uid, deal)
    load_dispute(conn, deal_id, dispute_id)
    row = conn.execute("SELECT file_id FROM dispute_evidence WHERE id=%s AND dispute_id=%s AND file_id IS NOT NULL",
                       (evidence_id, dispute_id)).fetchone()
    if row is None:
        raise missing()
    return uploads.download_url(conn, row["file_id"])


# ---------------------------------------------------------------- dispute pack
def pack_actor(conn, uid, deal, dispute_id, proof):
    """Brand members with pack export on this deal, or the creator side. R3: a fresh verification is required."""
    brand = org_deal_grant(conn, uid, deal, k.ORG_DISPUTES_PACK_EXPORT, step_up=True, conditions=("own_deals",))
    if brand and org_deal_grant(conn, uid, deal, k.ORG_DISPUTES_DETAILS_VIEW, conditions=("own_deals", "view_only")):
        party, manager_id = "brand", None
    else:
        creator = creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DISPUTES_PACK_EXPORT, deal_id=deal["id"],
                                step_up=True)
        if creator is None or creator_grant(conn, uid, deal["creator_id"], k.CREATOR_DISPUTES_DETAILS_VIEW,
                                            deal_id=deal["id"]) is None:
            raise missing()
        party, manager_id = "creator", creator["manager_id"]
    if proof is None:
        raise HTTPException(403, STEP_UP)
    consume_step_up(conn, uid, proof, "dispute_action", "dispute", dispute_id)
    return party, manager_id


def money(value, currency):
    return "not set" if value is None else f"{currency} {value:,.2f}"


def pack_blocks(conn, deal, dispute, hide_amounts=False):
    """hide_amounts: a brand-side caller without access to a confidential contract gets no amount lines."""
    dispute_id = dispute["id"]
    names = conn.execute("""
        SELECT o.name AS org,c.display_name AS creator FROM deals d JOIN organizations o ON o.id=d.org_id
        JOIN creators c ON c.id=d.creator_id WHERE d.id=%s
        """, (deal["id"],)).fetchone()
    blocks = [("h1", "Dispute pack"),
              ("body", f"Deal {deal['deal_number']}: {deal['title']}\nCompany: {names['org']}\nCreator: {names['creator']}"),
              ("h2", "Dispute"),
              ("body", (f"Status: {dispute['status']}\nReason: {dispute['reason']}\nRaised by: {dispute['raised_by_party']} "
                       f"({dispute['requested_by_name']}) on {dispute['requested_at']:%Y-%m-%d %H:%M} UTC\n"
                       + ("" if hide_amounts else f"Amount in dispute: {money(dispute['amount_in_dispute'], deal['currency'])}\n")
                       + f"Evidence window closes: {dispute['evidence_closes_at'] or 'not open'}"))]
    blocks.append(("h2", "Evidence and statements"))
    rows = conn.execute(EVIDENCE + " WHERE e.dispute_id=%s ORDER BY e.created_at,e.id", (dispute_id,)).fetchall()
    for i, row in enumerate(rows, 1):
        head = f"{i}. {row['party']} side, {row['kind']}, by {row['submitted_by_name']}, {row['created_at']:%Y-%m-%d %H:%M} UTC"
        detail = {"statement": row["statement"], "link": row["url"],
                  "file": f"File {row['file_name']} ({row['mime_type']}, {row['size_bytes']} bytes)"}.get(row["kind"], "")
        blocks.append(("body", head + "\n" + (detail or "") + (f"\nNote: {row['note']}" if row["note"] else "")))
    if not rows:
        blocks.append(("body", "No evidence was submitted."))
    assessment = latest_assessment(conn, dispute_id)
    if assessment:
        blocks += [("h2", "Mediator assessment"),
                   ("body", (f"Recommended outcome: {assessment['recommended_outcome']}\n"
                            f"Brand score: {assessment['brand_score']}   Creator score: {assessment['creator_score']}\n"
                            f"Confidence: {assessment['confidence']}\n{assessment['rationale']}"))]
    resolution = conn.execute("""
        SELECT outcome::text AS outcome,decided_via::text AS decided_via,creator_amount,brand_refund_amount,decided_at
        FROM dispute_resolutions WHERE dispute_id=%s
        """, (dispute_id,)).fetchone()
    if resolution:
        blocks += [("h2", "Resolution"),
                   ("body", (f"Outcome: {resolution['outcome']} (decided by {resolution['decided_via']})\n"
                            + ("" if hide_amounts else f"To creator: {money(resolution['creator_amount'], deal['currency'])}\n"
                               f"Refund to company: {money(resolution['brand_refund_amount'], deal['currency'])}\n")
                            + f"Decided: {resolution['decided_at']:%Y-%m-%d %H:%M} UTC"))]
    return blocks


@router.post("/deals/{deal_id}/disputes/{dispute_id}/pack")
def export_pack(deal_id: UUID, dispute_id: UUID, data: Pack, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    dispute = load_dispute(conn, deal_id, dispute_id)
    party, manager_id = pack_actor(conn, uid, deal, dispute_id, data.step_up_event_id)
    document = pdf.build(pack_blocks(conn, deal, dispute, party == "brand" and not can_view_confidential_contract(conn, uid, deal)))
    audit(conn, uid, "dispute.pack_exported", "dispute", dispute_id, deal_id=deal_id, **scope(deal, party, manager_id))
    return Response(document, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="dispute-pack-{deal["deal_number"]}.pdf"',
        "Cache-Control": "no-store"})
