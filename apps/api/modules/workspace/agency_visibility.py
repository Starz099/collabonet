"""What an agency sees of its creators (collabonet-flow-v3 section 15A.6).

The creator turns four switches on or off per representation (all off at first). The agency reads shared invites and
deals through its own endpoints and response shapes below, never through the creator or brand endpoints.

Chat, payout, tax, identity and private notes are not selected by any query here, whatever the switches say. A
confidential contract (contract_versions.is_confidential) hides terms and amounts from agencies that did not source it.
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException

from modules.notify import holders, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_creator
from .agency import expire_stale
from .common import audit
from .contract_access import CONFIDENTIAL
from .schemas import Input

router = APIRouter(prefix="/api/v1", tags=["agency visibility"])


class Visibility(Input):
    share_opportunities: bool | None = None
    share_deal_status: bool | None = None
    share_deal_terms: bool | None = None
    share_amounts: bool | None = None


def switch_rows(conn):
    return conn.execute("SELECT * FROM agency_visibility_switches ORDER BY sort_order").fetchall()


def active_rep(conn, creator_id):
    return conn.execute("""
        SELECT r.id, r.agency_org_id, o.name AS agency_name, r.share_opportunities, r.share_deal_status,
               r.share_deal_terms, r.share_amounts, r.visibility_changed_at
        FROM agency_representations r JOIN organizations o ON o.id=r.agency_org_id
        WHERE r.creator_id=%s AND r.status='active'
        """, (creator_id,)).fetchone()


# ---------------------------------------------------------------- the creator's switches
def visibility_payload(conn, creator_id):
    rep = active_rep(conn, creator_id)
    switches = [{"key": s["key"], "label": s["label"], "shows": s["shows"], "never_includes": s["never_includes"],
                 "requires_key": s["requires_key"], "enabled": bool(rep and rep[s["key"]])}
                for s in switch_rows(conn)]
    # Contracts the brand marked confidential stay hidden from an agency that did not source them: the creator is told.
    confidential = conn.execute(f"""
        SELECT d.id, d.title, o.name AS brand_name FROM deals d JOIN organizations o ON o.id=d.org_id
        WHERE d.creator_id=%s AND d.status<>'draft' AND {CONFIDENTIAL}
          AND NOT EXISTS (SELECT 1 FROM agency_mandates m WHERE m.id=d.source_mandate_id AND m.agency_org_id=%s)
        ORDER BY d.created_at DESC
        """, (creator_id, rep["agency_org_id"])).fetchall() if rep else []
    return {"representation_id": rep["id"] if rep else None, "agency_name": rep["agency_name"] if rep else None,
            "changed_at": rep["visibility_changed_at"] if rep else None, "switches": switches,
            "confidential_deals": confidential}


@router.get("/creators/{creator_id}/agency-visibility")
def get_visibility(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_VISIBILITY_EDIT)
    expire_stale(conn)
    return visibility_payload(conn, creator_id)


@router.put("/creators/{creator_id}/agency-visibility")
def set_visibility(creator_id: UUID, data: Visibility, ctx: Context):
    """Turn switches on or off. Takes effect on the next agency request. Turning a parent off turns its children off."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_VISIBILITY_EDIT)
    rep = conn.execute("""
        SELECT id, agency_org_id, share_opportunities, share_deal_status, share_deal_terms, share_amounts
        FROM agency_representations WHERE creator_id=%s AND status='active' FOR UPDATE
        """, (creator_id,)).fetchone()
    if rep is None:
        raise conflict("You do not work with an agency, so there is nothing to share.")
    rows = {s["key"]: s for s in switch_rows(conn)}
    before = {key: rep[key] for key in rows}
    after = {**before, **data.model_dump(exclude_unset=True, exclude_none=True)}
    for key in rows:  # parents first, in catalog order
        parent = rows[key]["requires_key"]
        if parent and not after[parent]:
            if after[key] and data.model_dump(exclude_unset=True).get(key) is True:
                raise HTTPException(422, f"Turn on {rows[parent]['label']} before {rows[key]['label']}.")
            after[key] = False
    if after == before:
        return visibility_payload(conn, creator_id)
    conn.execute("""
        UPDATE agency_representations SET share_opportunities=%(share_opportunities)s,
            share_deal_status=%(share_deal_status)s, share_deal_terms=%(share_deal_terms)s,
            share_amounts=%(share_amounts)s, visibility_changed_at=now(), updated_at=now() WHERE id=%(id)s
        """, {**after, "id": rep["id"]})
    changed = [rows[key]["label"] for key in rows if after[key] != before[key]]
    creator_name = conn.execute("SELECT display_name FROM creators WHERE id=%s", (creator_id,)).fetchone()[
        "display_name"]
    notify(conn, holders(conn, rep["agency_org_id"], k.ORG_TALENT_REQUESTS_VIEW), "agency.visibility_changed",
           f"{creator_name} changed what you can see", body="Changed: " + ", ".join(changed) + ".",
           org_id=rep["agency_org_id"], entity_type="agency_representation", entity_id=rep["id"],
           deep_link="/agency/talent", reason="talent_requests")
    audit(conn, uid, "representation.visibility_changed", "agency_representation", rep["id"], creator_id=creator_id,
          metadata={"before": before, "after": after})
    return visibility_payload(conn, creator_id)


# ---------------------------------------------------------------- the agency's reads
def shared_rep(conn, uid, org_id, creator_id, switch_key):
    """The active representation and the caller's grant for one switch. 404 when either is missing."""
    rep = conn.execute("""
        SELECT r.id, r.creator_id, r.staffer_member_id, r.share_opportunities, r.share_deal_status,
               r.share_deal_terms, r.share_amounts, sm.home_branch_id, c.display_name AS creator_name
        FROM agency_representations r JOIN org_members sm ON sm.id=r.staffer_member_id
        JOIN creators c ON c.id=r.creator_id
        WHERE r.agency_org_id=%s AND r.creator_id=%s AND r.status='active'
        """, (org_id, creator_id)).fetchone()
    if rep is None:
        raise missing()
    key = conn.execute("SELECT permission_key FROM agency_visibility_switches WHERE key=%s", (switch_key,)).fetchone()
    if org_grant(conn, uid, org_id, key["permission_key"], branch=rep["home_branch_id"],
                 owners=(rep["staffer_member_id"],)) is None:
        raise missing()
    return rep


def has_key(conn, uid, org_id, rep, switch_key):
    """The caller holds the key that opens this switch for this creator's staffer."""
    key = conn.execute("SELECT permission_key FROM agency_visibility_switches WHERE key=%s", (switch_key,)).fetchone()
    return org_grant(conn, uid, org_id, key["permission_key"], branch=rep["home_branch_id"],
                     owners=(rep["staffer_member_id"],)) is not None


def switches_state(rep):
    return {key: bool(rep[key]) for key in ("share_opportunities", "share_deal_status", "share_deal_terms",
                                            "share_amounts")}


@router.get("/organizations/{org_id}/talent/{creator_id}/opportunities")
def talent_opportunities(org_id: UUID, creator_id: UUID, ctx: Context):
    """Invites the creator received and applications they sent. Never the message or pitch text."""
    conn, uid = ctx
    rep = shared_rep(conn, uid, org_id, creator_id, "share_opportunities")
    base = {"creator_id": creator_id, "creator_name": rep["creator_name"], "switches": switches_state(rep)}
    if not rep["share_opportunities"]:
        return {**base, "shared": False, "invites": [], "applications": []}
    invites = conn.execute("""
        SELECT i.id, i.target::text AS target, o.name AS brand_name, COALESCE(b.title, e.title) AS subject,
               i.status::text AS status, i.sent_at, i.expires_at, i.responded_at
        FROM invitations i JOIN organizations o ON o.id=i.org_id
        LEFT JOIN briefs b ON b.org_id=i.org_id AND b.id=i.brief_id
        LEFT JOIN events e ON e.org_id=i.org_id AND e.id=i.event_id
        WHERE i.creator_id=%s AND i.status<>'held' ORDER BY COALESCE(i.sent_at, i.created_at) DESC, i.id
        """, (creator_id,)).fetchall()
    applications = conn.execute("""
        SELECT a.id, o.name AS brand_name, b.title AS subject, a.status::text AS status, a.created_at AS applied_at,
               a.decided_at, a.withdrawn_at
        FROM applications a JOIN organizations o ON o.id=a.org_id
        JOIN briefs b ON b.org_id=a.org_id AND b.id=a.brief_id
        WHERE a.creator_id=%s ORDER BY a.created_at DESC, a.id
        """, (creator_id,)).fetchall()
    return {**base, "shared": True, "invites": invites, "applications": applications}


DEAL_STATUS = f"""
SELECT d.id, d.deal_number, d.title, d.status::text AS status, o.name AS brand_name, d.created_at, d.activated_at,
       d.completed_at, d.cancelled_at, d.currency::text AS currency, d.total_amount, d.funding_status::text AS funding,
       COALESCE(d.signed_version_id, d.current_version_id) AS version_id,
       (SELECT min(x.due_at) FROM deliverables x WHERE x.deal_id=d.id AND x.status NOT IN ('approved','rejected'))
           AS next_due_at,
       (SELECT max(x.due_at) FROM deliverables x WHERE x.deal_id=d.id) AS final_due_at,
       {CONFIDENTIAL} AS confidential, (SELECT m.agency_org_id FROM agency_mandates m WHERE m.id=d.source_mandate_id) AS sourced_by
FROM deals d JOIN organizations o ON o.id=d.org_id
WHERE d.creator_id=%s AND d.status<>'draft' ORDER BY d.created_at DESC, d.id"""


def terms_of(conn, version_id):
    terms = conn.execute("""
        SELECT version_no, starts_on, ends_on, revision_rounds_included, response_window_hours, usage_rights_text,
               dispute_clause_text, ai_mediation_clause FROM contract_versions WHERE id=%s
        """, (version_id,)).fetchone()
    if terms is None:
        return None
    terms["deliverables"] = conn.execute("""
        SELECT title, description, platform::text AS platform, quantity, due_at, acceptance_criteria
        FROM contract_deliverables WHERE version_id=%s ORDER BY position
        """, (version_id,)).fetchall()
    return terms


def amounts_of(conn, deal):
    return {"currency": deal["currency"], "total_amount": deal["total_amount"], "funding_status": deal["funding"],
            "milestones": conn.execute("""
                SELECT title, amount, due_at, status::text AS status, released_at FROM milestones
                WHERE deal_id=%s ORDER BY position
                """, (deal["id"],)).fetchall()}


@router.get("/organizations/{org_id}/talent/{creator_id}/deals")
def talent_deals(org_id: UUID, creator_id: UUID, ctx: Context):
    """The creator's deals as far as the creator shares them and the caller's keys allow. Each deal says which
    parts are hidden and why. Files, chat, payout, tax and identity never appear."""
    conn, uid = ctx
    rep = shared_rep(conn, uid, org_id, creator_id, "share_deal_status")
    base = {"creator_id": creator_id, "creator_name": rep["creator_name"], "switches": switches_state(rep)}
    if not rep["share_deal_status"]:
        return {**base, "shared": False, "deals": []}
    show = {part: has_key(conn, uid, org_id, rep, switch) and rep[switch]
            for part, switch in (("terms", "share_deal_terms"), ("amounts", "share_amounts"))}
    deals = []
    for deal in conn.execute(DEAL_STATUS, (creator_id,)).fetchall():
        item = {key: deal[key] for key in ("id", "deal_number", "title", "status", "brand_name", "created_at",
                                           "activated_at", "completed_at", "cancelled_at", "next_due_at",
                                           "final_due_at")}
        item["confidential"] = deal["confidential"]
        hidden = {}
        confidential = deal["confidential"] and deal["sourced_by"] != org_id  # the sourcing agency may read its own deal
        for part, switch in (("terms", "share_deal_terms"), ("amounts", "share_amounts")):
            if show[part] and not confidential:
                item[part] = ((terms_of(conn, deal["version_id"]) if deal["version_id"] else None) if part == "terms"
                              else amounts_of(conn, deal))
            else:
                hidden[part] = ("confidential" if show[part] else "not_shared" if not rep[switch] else "no_access")
        item["hidden"] = hidden
        deals.append(item)
    return {**base, "shared": True, "deals": deals}



