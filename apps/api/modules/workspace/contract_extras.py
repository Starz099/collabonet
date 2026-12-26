"""Contract extras: resolve change requests and download the signed PDF."""
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response

from modules.rbac import keys as k

from .access import Context, conflict, missing
from .common import audit
from .contracts import load_version, render_version
from .deals import deal_access, load_deal
from .pdf import build
from .room_access import creator_action, org_action
from .schemas import Input

router = APIRouter(prefix="/api/v1/deals/{deal_id}/contracts", tags=["contracts"])


class Resolve(Input):
    resolved_in_version_id: UUID


def terms_blocks(terms, signatures):
    blocks = [("h1", terms["title"])]
    if terms.get("is_confidential"):
        blocks.append(("h2", "CONFIDENTIAL"))
    blocks.append(("body", f"Contract version {terms['version_no']}. Total {terms['total_amount']} {terms['currency']}."))
    dates = " to ".join(str(terms[x]) for x in ("starts_on", "ends_on") if terms.get(x))
    if dates:
        blocks.append(("body", f"Contract period: {dates}"))
    blocks.append(("h2", "Milestones"))
    blocks += [("body", f"{m['position']}. {m['title']}: {m['amount']} {terms['currency']}") for m in terms["milestones"]]
    blocks.append(("h2", "Deliverables"))
    for d in terms["deliverables"]:
        blocks.append(("body", f"{d['position']}. {d['title']} (x{d['quantity']}). Accepted when: {d['acceptance_criteria']}"))
    blocks.append(("h2", "Terms"))
    blocks.append(("body", f"Revision rounds included: {terms['revision_rounds_included']}"))
    blocks.append(("body", f"Response window: {terms['response_window_hours']} hours"))
    if terms.get("usage_rights_text"):
        blocks.append(("body", f"Usage rights: {terms['usage_rights_text']}"))
    if terms.get("exclusivity_text") or terms.get("exclusivity_days"):
        blocks.append(("body", f"Exclusivity ({terms.get('exclusivity_days') or 'no'} days): {terms.get('exclusivity_text') or ''}"))
    if terms.get("disclosure_required"):
        blocks.append(("body", f"Paid-content disclosure required. {terms.get('disclosure_text') or ''}"))
    if terms.get("cancellation_fee_percent") or terms.get("cancellation_terms_text"):
        blocks.append(("body", f"Cancellation fee: {terms.get('cancellation_fee_percent') or 0}%. "
                               f"{terms.get('cancellation_terms_text') or ''}"))
    if terms.get("dispute_clause_text"):
        blocks.append(("body", f"Disputes: {terms['dispute_clause_text']}"))
    for clause in terms["clauses"]:
        blocks.append(("body", f"{clause['title']}: {clause['body']}"))
    blocks.append(("h2", "Signatures"))
    blocks += [("body", f"{s['party']} ({s['capacity']}), signed {s['signed_at']}") for s in signatures]
    return blocks


@router.get("/{version_id}/pdf")
def signed_pdf(deal_id: UUID, version_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, _ = deal_access(conn, uid, deal, k.CREATOR_CONTRACTS_TERMS_VIEW, k.ORG_CONTRACTS_TERMS_VIEW)
    allowed = org_action(conn, uid, deal, "snapshot_download") if party == "brand" else creator_action(
        conn, uid, deal, "snapshot_download")
    if allowed is None:
        raise missing()
    snapshot = conn.execute("""
        SELECT snapshot FROM contract_snapshots WHERE deal_id=%s AND version_id=%s
        """, (deal_id, version_id)).fetchone()
    if snapshot is None:
        raise HTTPException(404, "Only a fully signed contract has a PDF")
    snapshot = snapshot["snapshot"]
    audit(conn, uid, "contract.pdf_downloaded", "contract_version", version_id, org_id=deal["org_id"] if party == "brand" else None,
          creator_id=deal["creator_id"] if party == "creator" else None, deal_id=deal_id)
    body = build(terms_blocks(snapshot["terms"], snapshot["signatures"]))
    return Response(body, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="{deal["deal_number"]}-v{snapshot["terms"]["version_no"]}.pdf"',
        "Cache-Control": "private, no-store"})


@router.post("/{version_id}/change-requests/{request_id}/resolve")
def resolve_change_request(deal_id: UUID, version_id: UUID, request_id: UUID, data: Resolve, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    version = load_version(conn, deal, version_id)
    # The party that authored the version resolves the requests made against it.
    if version["authored_by_party"] == "brand":
        grant = org_action(conn, uid, deal, "changes_resolve")
    else:
        grant = creator_action(conn, uid, deal, "changes_resolve")
    if grant is None:
        raise missing()
    request = conn.execute("""
        SELECT id,status::text AS status FROM contract_change_requests WHERE id=%s AND version_id=%s FOR UPDATE
        """, (request_id, version_id)).fetchone()
    if request is None:
        raise missing()
    if request["status"] != "open":
        raise conflict("This change request is already closed")
    later = conn.execute("""
        SELECT id FROM contract_versions WHERE id=%s AND deal_id=%s AND version_no>%s AND status<>'withdrawn'
        """, (data.resolved_in_version_id, deal_id, version["version_no"])).fetchone()
    if later is None:
        raise conflict("Resolve a change request in a later version of this contract")
    conn.execute("""
        UPDATE contract_change_requests SET status='resolved',resolved_in_version_id=%s,resolved_by_user_id=%s,
            resolved_at=now() WHERE id=%s
        """, (data.resolved_in_version_id, uid, request_id))
    conn.execute("UPDATE contract_change_request_items SET is_resolved=true WHERE change_request_id=%s", (request_id,))
    audit(conn, uid, "contract.change_resolved", "contract_change_request", request_id,
          org_id=deal["org_id"] if version["authored_by_party"] == "brand" else None,
          creator_id=deal["creator_id"] if version["authored_by_party"] == "creator" else None, deal_id=deal_id)
    return render_version(conn, version_id)
