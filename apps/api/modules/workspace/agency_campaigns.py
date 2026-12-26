"""Agency campaigns (collabonet-flow-v3 sections 15A.4, 15A.7 to 15A.10): once a brand awarded a mandate, the agency
finds creators, invites them with every fee shown, the creator agrees, the agency proposes them to the brand, and the brand
approves, which creates the claim, the chat thread and the deal.

Only the creator can agree to be put forward. The brand signs and pays the creator; the agency is named as the source with
its fee terms (fee payment itself is outside the platform).
"""
import json
from decimal import Decimal
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from pydantic import Field

from modules.notify import holders, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_creator, require_org
from .agency import expire_stale, rule, verified_agency
from .agency_pitches import PITCH, agency_pitch, clean
from .agency_visibility import amounts_of, terms_of
from .campaigns import BRIEF, for_creator
from .collisions import check_manager_lock
from .common import audit, consume_step_up, engage_relationship, membership
from .outreach import lock_pair
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1", tags=["agency campaigns"])
LIVE = ("invited", "consented", "proposed")

SLOT = """
SELECT s.id, s.mandate_id, s.brief_id, s.creator_id, c.display_name AS creator_name, c.handle::text AS creator_handle,
    c.headline AS creator_headline, c.city AS creator_city, s.relationship, s.status, s.proposed_rate, s.currency::text AS currency,
    s.invite_message, s.invited_at, s.expires_at, s.consented_at, s.consented_fee_version, s.proposed_at, s.decided_at,
    s.decision_reason, s.deal_id, d.status::text AS deal_status, m.fee_version,
    CASE WHEN s.status='approved' THEN 'approved_' || d.status::text
         WHEN s.status='proposed' AND s.awaiting_review_reason IS NOT NULL THEN 'awaiting_review'
         ELSE s.status END AS stage,
    REPLACE(st.label, '{name}', c.display_name) AS stage_label,
    COALESCE((SELECT array_agg(g.name ORDER BY g.name) FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
               WHERE cg.creator_id=c.id), '{}') AS genres
FROM mandate_creators s JOIN creators c ON c.id=s.creator_id JOIN agency_mandates m ON m.id=s.mandate_id
LEFT JOIN deals d ON d.id=s.deal_id
JOIN agency_slot_stages st ON st.key = CASE WHEN s.status='approved' THEN 'approved_' || d.status::text
         WHEN s.status='proposed' AND s.awaiting_review_reason IS NOT NULL THEN 'awaiting_review' ELSE s.status END"""


class InviteCreator(Input):
    creator_id: UUID
    proposed_rate: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    message: Note | None = None


class Agree(Input):
    fee_version: int = Field(ge=1)
    step_up_event_id: UUID


class Reason(Input):
    reason: Note | None = None


class ProposalDecision(Input):
    decision: Literal["approve", "reject"]
    reason: Note | None = None


class Openness(Input):
    open_to_campaign_invites: bool


# ---------------------------------------------------------------- shared rules
def active_mandate(conn, org_id, mandate_id, *, lock=False):
    """An awarded campaign of this agency whose brief is still open, with the brief currency. 404 or 409 otherwise."""
    if lock:
        conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND agency_org_id=%s FOR UPDATE", (mandate_id, org_id))
    row = agency_pitch(conn, org_id, mandate_id)
    if row["status"] != "active":
        raise conflict("This campaign is not active.")
    return row


def eligibility(conn, org_id, mandate, creator_id):
    """How a creator may join this campaign: 'represented' or 'campaign_only'. Anything else is one plain refusal.

    Refused without saying why: a creator with another agency, one who has not allowed campaign invites, and one who is
    already on a route to this brief (R11). The agency learns only "Not available for this brief" (15A.8)."""
    unavailable = conflict("Not available for this brief")
    creator = conn.execute("""
        SELECT c.id, c.open_to_campaign_invites FROM creators c
        JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE c.id=%s AND c.status='active'
        """, (creator_id,)).fetchone()
    if creator is None:
        raise missing()
    active = conn.execute("SELECT agency_org_id FROM agency_representations WHERE creator_id=%s AND status='active'",
                          (creator_id,)).fetchone()
    if active is not None and active["agency_org_id"] != org_id:
        raise unavailable
    if active is None and not creator["open_to_campaign_invites"]:
        raise unavailable
    brief_id = mandate["brief_id"]
    if conn.execute("""
        SELECT 1 FROM applications WHERE brief_id=%(b)s AND creator_id=%(c)s AND status IN ('applied','accepted')
        UNION ALL SELECT 1 FROM invitations WHERE brief_id=%(b)s AND creator_id=%(c)s
            AND (status IN ('accepted','held') OR status='invited' AND expires_at>now())
        UNION ALL SELECT 1 FROM mandate_creators WHERE brief_id=%(b)s AND creator_id=%(c)s
            AND status IN ('consented','proposed','approved')
        UNION ALL SELECT 1 FROM mandate_creators WHERE mandate_id=%(m)s AND creator_id=%(c)s AND status=ANY(%(live)s)
        UNION ALL SELECT 1 FROM deals WHERE source_brief_id=%(b)s AND creator_id=%(c)s AND status<>'cancelled'
        """, {"b": brief_id, "c": creator_id, "m": mandate["id"], "live": list(LIVE)}).fetchone():
        raise unavailable
    return "represented" if active is not None else "campaign_only"


def slot_for_agency(conn, org_id, mandate_id, slot_id):
    row = conn.execute(SLOT + " WHERE s.id=%s AND s.mandate_id=%s", (slot_id, mandate_id)).fetchone()
    if row is None:
        raise missing()
    agency_pitch(conn, org_id, mandate_id)
    return row


def fee_of(mandate, rate=None):
    """Every fee connected to a deal, as the creator and the brand both see it."""
    percent = mandate["creator_fee_percent"]
    amount = (Decimal(rate) * Decimal(percent) / 100).quantize(Decimal("0.01")) if rate is not None and percent else None
    return {"payer": mandate["fee_payer"], "creator_percent": percent, "creator_amount": amount,
            "brand_terms": mandate["brand_fee_terms"], "version": mandate["fee_version"]}


# ---------------------------------------------------------------- agency: campaigns and their creators
@router.get("/organizations/{org_id}/campaigns")
def campaigns(org_id: UUID, ctx: Context, status: str | None = Query(None, pattern=r"^(active|completed|ended)$")):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_LIST_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute(PITCH + """
        WHERE m.agency_org_id=%s AND m.status IN ('active','completed','ended') AND (%s::text IS NULL OR m.status=%s)
        ORDER BY (m.status='active') DESC, m.updated_at DESC, m.id
        """, (org_id, status, status)).fetchall()
    show_fee = org_grant(conn, uid, org_id, k.ORG_CAMPAIGNS_FEE_VIEW, collection=True) is not None
    for row in rows:
        if not show_fee:
            for key in ("fee_payer", "brand_fee_terms", "creator_fee_percent", "pending_fee_change"):
                row[key] = None
    return {"campaigns": clean(rows)}


@router.get("/organizations/{org_id}/campaigns/{mandate_id}")
def campaign(org_id: UUID, mandate_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_LIST_VIEW, collection=True)
    expire_stale(conn)
    mandate = agency_pitch(conn, org_id, mandate_id)
    if mandate["status"] not in ("active", "completed", "ended"):
        raise missing()
    can_fee = org_grant(conn, uid, org_id, k.ORG_CAMPAIGNS_FEE_VIEW, collection=True) is not None
    brief = for_creator(conn.execute(BRIEF + " WHERE b.id=%s", (mandate["brief_id"],)).fetchone())
    slots = conn.execute(SLOT + " WHERE s.mandate_id=%s ORDER BY s.invited_at, s.id", (mandate_id,)).fetchall()
    if not can_fee:
        for key in ("fee_payer", "brand_fee_terms", "creator_fee_percent", "pending_fee_change"):
            mandate[key] = None
    return {"campaign": clean(mandate), "brief": brief, "slots": slots, "can_fee": can_fee}


@router.get("/organizations/{org_id}/campaigns/{mandate_id}/creator-search")
def creator_search(org_id: UUID, mandate_id: UUID, ctx: Context, q: str | None = Query(None, max_length=80),
                   limit: int = Query(30, ge=1, le=100)):
    """Creators this agency may invite to this campaign: its own, or ones who allow campaign invites and have no agency.
    Everyone else is simply not listed."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_CREATORS_SEARCH, collection=True)
    verified_agency(conn, org_id)
    mandate = active_mandate(conn, org_id, mandate_id)
    rows = conn.execute("""
        SELECT c.id, c.display_name, c.handle::text AS handle, c.headline, c.city,
            CASE WHEN r.id IS NOT NULL THEN 'represented' ELSE 'campaign_only' END AS relationship,
            COALESCE((SELECT array_agg(g.name ORDER BY g.name) FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
                       WHERE cg.creator_id=c.id), '{}') AS genres,
            COALESCE((SELECT array_agg(g.name ORDER BY g.name) FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
                       JOIN brief_genres bg ON bg.genre_id=g.id AND bg.brief_id=%(brief)s WHERE cg.creator_id=c.id),
                     '{}') AS matched_genres
        FROM creators c JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL
        LEFT JOIN agency_representations r ON r.creator_id=c.id AND r.agency_org_id=%(org)s AND r.status='active'
        WHERE c.status='active'
          AND (r.id IS NOT NULL OR (c.open_to_campaign_invites AND NOT EXISTS (
                SELECT 1 FROM agency_representations x WHERE x.creator_id=c.id AND x.status='active')))
          AND (%(q)s::text IS NULL OR c.display_name ILIKE '%%' || %(q)s || '%%' OR c.handle::text ILIKE '%%' || %(q)s || '%%')
          AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.brief_id=%(brief)s AND a.creator_id=c.id
                            AND a.status IN ('applied','accepted'))
          AND NOT EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id=%(brief)s AND i.creator_id=c.id
                            AND (i.status IN ('accepted','held') OR i.status='invited' AND i.expires_at>now()))
          AND NOT EXISTS (SELECT 1 FROM mandate_creators s WHERE s.brief_id=%(brief)s AND s.creator_id=c.id
                            AND (s.status IN ('consented','proposed','approved')
                                 OR s.mandate_id=%(mandate)s AND s.status='invited'))
          AND NOT EXISTS (SELECT 1 FROM deals d WHERE d.source_brief_id=%(brief)s AND d.creator_id=c.id
                            AND d.status<>'cancelled')
        ORDER BY (r.id IS NOT NULL) DESC, c.display_name, c.id LIMIT %(limit)s
        """, {"org": org_id, "brief": mandate["brief_id"], "mandate": mandate_id, "q": q, "limit": limit}).fetchall()
    return {"creators": rows}


@router.post("/organizations/{org_id}/campaigns/{mandate_id}/creators", status_code=201)
def invite_creator(org_id: UUID, mandate_id: UUID, data: InviteCreator, ctx: Context):
    """Ask a creator to be put forward, showing brief, rate and every fee. The creator has to agree."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_CREATORS_INVITE, collection=True)
    verified_agency(conn, org_id)
    member = membership(conn, uid, org_id)
    mandate = active_mandate(conn, org_id, mandate_id, lock=True)
    if conn.execute("SELECT status::text AS s FROM briefs WHERE id=%s", (mandate["brief_id"],)).fetchone()["s"] != "open":
        raise conflict("Brief filled")
    lock_pair(conn, mandate["brand_org_id"], data.creator_id)
    relationship = eligibility(conn, org_id, mandate, data.creator_id)
    slot_id = conn.execute("""
        INSERT INTO mandate_creators(mandate_id, brief_id, creator_id, relationship, status, proposed_rate, currency,
            invite_message, invited_by_member_id, expires_at)
        VALUES (%s,%s,%s,%s,'invited',%s,%s,%s,%s, now() + make_interval(days => %s)) RETURNING id
        """, (mandate_id, mandate["brief_id"], data.creator_id, relationship, data.proposed_rate, mandate["currency"],
              data.message, member["id"], rule(conn, "campaign_invite_expiry_days"))).fetchone()["id"]
    owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (data.creator_id,)).fetchone()
    notify(conn, [owner["owner_user_id"]], "agency.campaign_invite",
           f"{mandate['agency_name']} wants to put you forward for {mandate['brief_title']}",
           body=f"Brand: {mandate['brand_name']}. Review every fee before you decide.", creator_id=data.creator_id,
           entity_type="mandate_creator", entity_id=slot_id, deep_link="/creator/agency", reason="agency")
    audit(conn, uid, "campaign.creator_invited", "mandate_creator", slot_id, org_id=org_id,
          metadata={"creator_id": str(data.creator_id), "mandate_id": str(mandate_id), "relationship": relationship})
    return slot_for_agency(conn, org_id, mandate_id, slot_id)


@router.post("/organizations/{org_id}/campaigns/{mandate_id}/creators/{slot_id}/propose")
def propose_creator(org_id: UUID, mandate_id: UUID, slot_id: UUID, ctx: Context):
    """Send a creator who agreed to the brand. This opens no chat; chat opens only when the brand approves."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_CREATORS_PROPOSE, collection=True)
    mandate = active_mandate(conn, org_id, mandate_id, lock=True)
    slot = slot_for_agency(conn, org_id, mandate_id, slot_id)
    if slot["status"] != "consented":
        raise conflict("The creator has to agree before you can propose them to the brand.")
    if slot["consented_fee_version"] != mandate["fee_version"]:
        raise conflict("The fee terms changed after the creator agreed. They have to agree again.")
    conn.execute("UPDATE mandate_creators SET status='proposed', proposed_at=now(), updated_at=now() WHERE id=%s",
                 (slot_id,))
    brief = conn.execute("SELECT branch_id, owner_member_id FROM briefs WHERE id=%s", (mandate["brief_id"],)).fetchone()
    owner = conn.execute("SELECT user_id FROM org_members WHERE id=%s", (brief["owner_member_id"],)).fetchone()
    notify(conn, [owner["user_id"], *holders(conn, mandate["brand_org_id"], k.ORG_AGENCIES_CREATORS_VIEW,
                                             branch=brief["branch_id"], owners=(brief["owner_member_id"],))],
           "agency.creator_proposed", f"{mandate['agency_name']} proposes {slot['creator_name']}",
           body=mandate["brief_title"], org_id=mandate["brand_org_id"], entity_type="mandate_creator", entity_id=slot_id,
           deep_link="/brand/agencies?tab=proposals", reason="brief_owner")
    audit(conn, uid, "campaign.creator_proposed", "mandate_creator", slot_id, org_id=org_id)
    return slot_for_agency(conn, org_id, mandate_id, slot_id)


@router.post("/organizations/{org_id}/campaigns/{mandate_id}/creators/{slot_id}/remove")
def remove_creator(org_id: UUID, mandate_id: UUID, slot_id: UUID, ctx: Context):
    """Take a creator out before the brand approves. After approval a deal exists and only the brand can end it."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_CREATORS_REMOVE, collection=True)
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND agency_org_id=%s FOR UPDATE", (mandate_id, org_id))
    slot = slot_for_agency(conn, org_id, mandate_id, slot_id)
    if slot["status"] not in LIVE:
        raise conflict("This creator can no longer be removed here. A signed or approved deal stays with the brand.")
    conn.execute("""
        UPDATE mandate_creators SET status='withdrawn', decided_at=now(), decision_reason='Removed by the agency',
            updated_at=now() WHERE id=%s
        """, (slot_id,))
    owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (slot["creator_id"],)).fetchone()
    notify(conn, [owner["owner_user_id"]], "agency.slot_removed", "You are no longer part of a campaign",
           creator_id=slot["creator_id"], entity_type="mandate_creator", entity_id=slot_id, deep_link="/creator/agency",
           reason="agency")
    audit(conn, uid, "campaign.creator_removed", "mandate_creator", slot_id, org_id=org_id)
    return slot_for_agency(conn, org_id, mandate_id, slot_id)


@router.get("/organizations/{org_id}/campaigns/{mandate_id}/deals")
def campaign_deals(org_id: UUID, mandate_id: UUID, ctx: Context):
    """Deals this agency sourced: terms, status, deliverables and amounts while the campaign and representation are live,
    then status and fee only. Chat, files and payout details are never part of this response."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_DEALS_VIEW, collection=True)
    mandate = agency_pitch(conn, org_id, mandate_id)
    if mandate["status"] not in ("active", "completed", "ended"):
        raise missing()
    rows = conn.execute("""
        SELECT s.id AS slot_id, s.creator_id, c.display_name AS creator_name, s.relationship, d.id, d.deal_number,
               d.title, d.status::text AS status, d.currency::text AS currency, d.total_amount,
               d.funding_status::text AS funding, d.created_at, d.activated_at, d.completed_at,
               COALESCE(d.signed_version_id, d.current_version_id) AS version_id,
               (SELECT min(x.due_at) FROM deliverables x WHERE x.deal_id=d.id AND x.status NOT IN ('approved','rejected'))
                   AS next_due_at,
               EXISTS (SELECT 1 FROM agency_representations r WHERE r.creator_id=s.creator_id AND r.agency_org_id=%s
                       AND r.status='active') AS represented_now
        FROM mandate_creators s JOIN deals d ON d.id=s.deal_id JOIN creators c ON c.id=s.creator_id
        WHERE s.mandate_id=%s AND s.status='approved' ORDER BY d.created_at, d.id
        """, (org_id, mandate_id)).fetchall()
    live = mandate["status"] in ("active", "completed")
    deals = []
    for row in rows:
        full = live and (row["relationship"] == "campaign_only" or row["represented_now"])
        item = {key: row[key] for key in ("slot_id", "creator_id", "creator_name", "relationship", "id", "deal_number",
                                          "title", "status", "created_at", "activated_at", "completed_at", "next_due_at")}
        item["fee"] = fee_of(mandate, None)
        item["access"] = "full" if full else "status_and_fee"
        if full:
            item["terms"] = terms_of(conn, row["version_id"]) if row["version_id"] else None
            item["amounts"] = amounts_of(conn, row)
        deals.append(item)
    return {"campaign_status": mandate["status"], "deals": deals}


# ---------------------------------------------------------------- creator side
CREATOR_FROM = """
SELECT s.id, s.mandate_id, s.brief_id, s.relationship, s.status, s.proposed_rate, s.currency::text AS currency,
    s.invite_message, s.invited_at, s.expires_at, s.consented_at, s.decided_at, s.decision_reason, s.deal_id,
    s.consented_fee_version, m.fee_version, m.fee_payer, m.brand_fee_terms, m.creator_fee_percent, m.timeline,
    m.agency_org_id, ao.name AS agency_name, m.brand_org_id, bo.name AS brand_name, b.title AS brief_title,
    b.deadline AS brief_deadline, m.status AS mandate_status, d.status::text AS deal_status
FROM mandate_creators s JOIN agency_mandates m ON m.id=s.mandate_id JOIN briefs b ON b.id=s.brief_id
JOIN organizations ao ON ao.id=m.agency_org_id JOIN organizations bo ON bo.id=m.brand_org_id
LEFT JOIN deals d ON d.id=s.deal_id"""


def creator_slot_view(row):
    mandate = {"fee_payer": row.pop("fee_payer"), "brand_fee_terms": row.pop("brand_fee_terms"),
               "creator_fee_percent": row.pop("creator_fee_percent"), "fee_version": row["fee_version"]}
    row["fee"] = fee_of(mandate, row["proposed_rate"])
    row["needs_agreement_again"] = row["status"] in ("consented", "proposed") and \
        row["consented_fee_version"] != row["fee_version"]
    # What the agency will see of this deal once it exists, and for how long (21.5A).
    row["agency_sees"] = {"while_active": ["status", "terms", "deliverables", "amounts"],
                          "after_end": ["status", "fee"], "never": ["chat", "payout", "tax", "identity"]}
    return row


def creator_slot(conn, creator_id, slot_id):
    row = conn.execute(CREATOR_FROM + " WHERE s.id=%s AND s.creator_id=%s", (slot_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    return row


@router.get("/creators/{creator_id}/campaign-invites")
def campaign_invites(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_CAMPAIGNS_VIEW)
    expire_stale(conn)
    rows = conn.execute(CREATOR_FROM + """
        WHERE s.creator_id=%s ORDER BY (s.status='invited') DESC, s.invited_at DESC, s.id
        """, (creator_id,)).fetchall()
    openness = conn.execute("SELECT open_to_campaign_invites FROM creators WHERE id=%s", (creator_id,)).fetchone()
    return {"open_to_campaign_invites": openness["open_to_campaign_invites"],
            "invites": [creator_slot_view(r) for r in rows]}


@router.put("/creators/{creator_id}/campaign-openness")
def set_campaign_openness(creator_id: UUID, data: Openness, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_CAMPAIGN_OPENNESS_TOGGLE)
    conn.execute("UPDATE creators SET open_to_campaign_invites=%s, updated_at=now() WHERE id=%s",
                 (data.open_to_campaign_invites, creator_id))
    audit(conn, uid, "representation.campaign_openness_changed", "creator", creator_id, creator_id=creator_id,
          metadata={"open_to_campaign_invites": data.open_to_campaign_invites})
    return {"open_to_campaign_invites": data.open_to_campaign_invites}


def locked_slot(conn, creator_id, slot_id):
    conn.execute("SELECT id FROM mandate_creators WHERE id=%s AND creator_id=%s FOR UPDATE", (slot_id, creator_id))
    expire_stale(conn)
    return creator_slot(conn, creator_id, slot_id)


@router.post("/creators/{creator_id}/campaign-invites/{slot_id}/agree")
def agree(creator_id: UUID, slot_id: UUID, data: Agree, ctx: Context):
    """Only the creator can agree to be put forward (D21), after seeing every fee. The first creator consent for a brief wins."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_CAMPAIGNS_DECIDE, step_up=True)
    if not actor["owner"]:
        raise HTTPException(403, "Only the creator can agree to be put forward")
    slot = locked_slot(conn, creator_id, slot_id)
    if slot["status"] != "invited":
        raise conflict("This invite was already answered, withdrawn or has expired.")
    if slot["mandate_status"] != "active":
        raise conflict("This campaign has ended.")
    if slot["fee_version"] != data.fee_version:
        raise conflict("The fee terms changed. Review them and agree again.")
    mandate = agency_pitch(conn, slot["agency_org_id"], slot["mandate_id"])
    if conn.execute("SELECT status::text AS s FROM briefs WHERE id=%s", (slot["brief_id"],)).fetchone()["s"] != "open":
        raise conflict("Brief filled")
    active = conn.execute("SELECT agency_org_id FROM agency_representations WHERE creator_id=%s AND status='active'",
                          (creator_id,)).fetchone()
    if active is not None and active["agency_org_id"] != slot["agency_org_id"]:
        raise conflict("Not available for this brief")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "creator", creator_id)
    terms = creator_slot_view(dict(slot))
    snapshot = {key: terms[key] for key in ("agency_name", "brand_name", "brief_title", "proposed_rate", "currency",
                                            "fee", "agency_sees")}
    try:
        with conn.transaction():
            conn.execute("""
                UPDATE mandate_creators SET status='consented', consented_at=now(), consented_by_user_id=%s,
                    consented_fee_version=%s, consented_terms=%s, updated_at=now() WHERE id=%s
                """, (uid, data.fee_version, Jsonb(snapshot, dumps=lambda v: json.dumps(v, default=str)),
                      slot_id))
    except psycopg.errors.UniqueViolation:
        raise conflict("Not available for this brief") from None
    # First consent wins: the same creator's other open invites for this brief close.
    for other in conn.execute("""
            UPDATE mandate_creators SET status='withdrawn', decided_at=now(), updated_at=now(),
                decision_reason='The creator agreed to another route for this brief'
            WHERE brief_id=%s AND creator_id=%s AND id<>%s AND status='invited' RETURNING mandate_id
            """, (slot["brief_id"], creator_id, slot_id)).fetchall():
        other_mandate = conn.execute("SELECT agency_org_id FROM agency_mandates WHERE id=%s",
                                     (other["mandate_id"],)).fetchone()
        notify(conn, holders(conn, other_mandate["agency_org_id"], k.ORG_CAMPAIGNS_LIST_VIEW), "agency.invite_closed",
               "A creator is not available for this brief", org_id=other_mandate["agency_org_id"],
               entity_type="agency_mandate", entity_id=other["mandate_id"], deep_link="/agency/campaigns",
               reason="agency_requests")
    creator = conn.execute("SELECT display_name FROM creators WHERE id=%s", (creator_id,)).fetchone()
    notify(conn, holders(conn, slot["agency_org_id"], k.ORG_CAMPAIGNS_CREATORS_PROPOSE), "agency.creator_agreed",
           f"{creator['display_name']} agreed", body=f"They can now be proposed to {mandate['brand_name']}.",
           org_id=slot["agency_org_id"], entity_type="mandate_creator", entity_id=slot_id,
           deep_link="/agency/campaigns", reason="agency_requests")
    audit(conn, uid, "campaign.creator_agreed", "mandate_creator", slot_id, creator_id=creator_id,
          metadata={"fee_version": data.fee_version})
    return creator_slot_view(creator_slot(conn, creator_id, slot_id))


@router.post("/creators/{creator_id}/campaign-invites/{slot_id}/decline")
def decline_invite(creator_id: UUID, slot_id: UUID, data: Reason, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_CAMPAIGNS_DECIDE, step_up_gap=True)
    if not actor["owner"]:
        raise HTTPException(403, "Only the creator can answer this invite")
    slot = locked_slot(conn, creator_id, slot_id)
    if slot["status"] != "invited":
        raise conflict("This invite was already answered, withdrawn or has expired.")
    conn.execute("""UPDATE mandate_creators SET status='declined', decided_at=now(), decision_reason=%s, updated_at=now()
                    WHERE id=%s""", (data.reason, slot_id))
    notify(conn, holders(conn, slot["agency_org_id"], k.ORG_CAMPAIGNS_LIST_VIEW), "agency.creator_declined",
           "A creator declined the campaign invite", body=slot["brief_title"], org_id=slot["agency_org_id"],
           entity_type="mandate_creator", entity_id=slot_id, deep_link="/agency/campaigns", reason="agency_requests")
    audit(conn, uid, "campaign.creator_declined", "mandate_creator", slot_id, creator_id=creator_id)
    return creator_slot_view(creator_slot(conn, creator_id, slot_id))


@router.post("/creators/{creator_id}/campaign-invites/{slot_id}/withdraw")
def withdraw_consent(creator_id: UUID, slot_id: UUID, data: Reason, ctx: Context):
    """Withdraw before the brand approves. After approval the contract terms apply."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_CAMPAIGNS_WITHDRAW)
    if not actor["owner"]:
        raise HTTPException(403, "Only the creator can withdraw")
    slot = locked_slot(conn, creator_id, slot_id)
    if slot["status"] == "approved":
        raise conflict("The brand already approved you. The contract terms apply from here.")
    if slot["status"] not in ("consented", "proposed"):
        raise conflict("There is nothing to withdraw.")
    conn.execute("""UPDATE mandate_creators SET status='withdrawn', decided_at=now(), decision_reason=%s, updated_at=now()
                    WHERE id=%s""", (data.reason or "The creator withdrew", slot_id))
    notify(conn, holders(conn, slot["agency_org_id"], k.ORG_CAMPAIGNS_LIST_VIEW), "agency.creator_withdrew",
           "A creator withdrew from the campaign", body=slot["brief_title"], org_id=slot["agency_org_id"],
           entity_type="mandate_creator", entity_id=slot_id, deep_link="/agency/campaigns", reason="agency_requests")
    if slot["status"] == "proposed":
        notify(conn, holders(conn, slot["brand_org_id"], k.ORG_AGENCIES_CREATORS_VIEW), "agency.proposal_withdrawn",
               "A proposed creator withdrew", body=slot["brief_title"], org_id=slot["brand_org_id"],
               entity_type="mandate_creator", entity_id=slot_id, deep_link="/brand/agencies?tab=proposals",
               reason="brief_owner")
    audit(conn, uid, "campaign.creator_withdrew", "mandate_creator", slot_id, creator_id=creator_id)
    return creator_slot_view(creator_slot(conn, creator_id, slot_id))


# ---------------------------------------------------------------- brand: proposed creators
@router.get("/organizations/{org_id}/proposals")
def proposals(org_id: UUID, ctx: Context, status: str | None = Query(None, pattern=r"^(proposed|approved|rejected)$")):
    """Creators agencies proposed for this brand's briefs, with the fees the creator agreed to."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_CREATORS_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute("""
        SELECT s.id, s.mandate_id, s.brief_id, b.title AS brief_title, b.branch_id AS brief_branch_id,
            b.owner_member_id AS brief_owner_member_id, s.creator_id, c.display_name AS creator_name,
            c.handle::text AS creator_handle, c.headline AS creator_headline, c.city AS creator_city,
            COALESCE((SELECT array_agg(g.name ORDER BY g.name) FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
                       WHERE cg.creator_id=c.id), '{}') AS genres,
            s.relationship, s.status, s.proposed_rate, s.currency::text AS currency, s.proposed_at, s.decided_at,
            s.decision_reason, s.consented_at, s.deal_id, s.awaiting_review_reason IS NOT NULL AS blocked,
            s.awaiting_review_reason AS blocked_reason, m.agency_org_id, ao.name AS agency_name, m.fee_payer,
            m.brand_fee_terms, m.creator_fee_percent, m.fee_version
        FROM mandate_creators s JOIN agency_mandates m ON m.id=s.mandate_id JOIN briefs b ON b.id=s.brief_id
        JOIN creators c ON c.id=s.creator_id JOIN organizations ao ON ao.id=m.agency_org_id
        WHERE m.brand_org_id=%s AND s.status IN ('proposed','approved','rejected')
          AND (%s::text IS NULL OR s.status=%s)
        ORDER BY (s.status='proposed') DESC, s.proposed_at DESC, s.id
        """, (org_id, status, status)).fetchall()
    visible = []
    for row in rows:
        if org_grant(conn, uid, org_id, k.ORG_AGENCIES_CREATORS_VIEW, branch=row["brief_branch_id"],
                     owners=(row["brief_owner_member_id"],)):
            row["fee"] = fee_of({"fee_payer": row.pop("fee_payer"), "brand_fee_terms": row.pop("brand_fee_terms"),
                                 "creator_fee_percent": row.pop("creator_fee_percent"),
                                 "fee_version": row.pop("fee_version")}, row["proposed_rate"])
            row.pop("brief_branch_id"), row.pop("brief_owner_member_id")
            visible.append(row)
    return {"proposals": visible}


def awaiting(conn, slot_id, reason, message):
    """Keep the proposal waiting inside the brand. The agency only ever sees "Awaiting brand review"."""
    conn.execute("UPDATE mandate_creators SET awaiting_review_reason=%s, updated_at=now() WHERE id=%s", (reason, slot_id))
    return JSONResponse(status_code=409, content={"detail": message})


def campaign_thread(conn, org_id, creator_id, member_id, branch_id):
    """The brand-creator thread, opened on approval. Its origin row is added once the slot is approved."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                 (":".join(sorted((str(org_id), str(creator_id)))),))
    thread = conn.execute("""
        INSERT INTO chat_threads(thread_type, org_id, creator_id) VALUES ('brand_creator', %s, %s)
        ON CONFLICT (org_id, creator_id) WHERE thread_type = 'brand_creator' DO UPDATE SET archived_at=NULL RETURNING id
        """, (org_id, creator_id)).fetchone()["id"]
    conn.execute("""
        INSERT INTO chat_participants(thread_id, user_id, side, label)
        SELECT %s, c.owner_user_id, 'creator', 'Creator' FROM creators c WHERE c.id=%s ON CONFLICT DO NOTHING
        """, (thread, creator_id))
    conn.execute("""
        INSERT INTO chat_participants(thread_id, user_id, side, org_member_id, label, branch_id, is_primary_contact)
        SELECT %s, m.user_id, 'brand', m.id, o.name || ', contact ' || u.full_name, %s,
               NOT EXISTS (SELECT 1 FROM chat_participants p WHERE p.thread_id=%s AND p.side='brand'
                           AND p.is_primary_contact AND p.removed_at IS NULL)
        FROM org_members m JOIN users u ON u.id=m.user_id JOIN organizations o ON o.id=m.org_id
        WHERE m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        ON CONFLICT DO NOTHING
        """, (thread, branch_id, thread, member_id))
    return thread


@router.post("/organizations/{org_id}/proposals/{slot_id}/decision")
def decide_proposal(org_id: UUID, slot_id: UUID, data: ProposalDecision, ctx: Context):
    """Approve: claim the creator, open the chat thread and create the deal, sourced by the agency. Reject: the creator and
    the agency are told. A colleague who already owns the creator holds the approval until a handoff or delegation."""
    conn, uid = ctx
    slot = conn.execute("""
        SELECT s.*, m.brand_org_id, m.agency_org_id, m.status AS mandate_status, m.fee_version,
               b.title AS brief_title, b.branch_id AS brief_branch_id, b.owner_member_id AS brief_owner_member_id,
               b.currency::text AS brief_currency, b.status::text AS brief_status, b.required_creator_count,
               ao.name AS agency_name, c.display_name AS creator_name, c.owner_user_id AS creator_user_id
        FROM mandate_creators s JOIN agency_mandates m ON m.id=s.mandate_id JOIN briefs b ON b.id=s.brief_id
        JOIN organizations ao ON ao.id=m.agency_org_id JOIN creators c ON c.id=s.creator_id
        WHERE s.id=%s AND m.brand_org_id=%s FOR UPDATE OF s
        """, (slot_id, org_id)).fetchone()
    if slot is None:
        raise missing()
    require_org(conn, uid, org_id, k.ORG_AGENCIES_CREATORS_DECIDE, branch=slot["brief_branch_id"],
                owners=(slot["brief_owner_member_id"],))
    if slot["status"] != "proposed":
        raise conflict("This creator was already decided on or withdrawn.")
    if slot["mandate_status"] != "active":
        raise conflict("This campaign has ended.")
    agency_users = holders(conn, slot["agency_org_id"], k.ORG_CAMPAIGNS_CREATORS_PROPOSE)
    if data.decision == "reject":
        conn.execute("""
            UPDATE mandate_creators SET status='rejected', decided_at=now(), decided_by_user_id=%s, decision_reason=%s,
                updated_at=now() WHERE id=%s
            """, (uid, data.reason, slot_id))
        notify(conn, agency_users, "agency.creator_rejected", f"{slot['creator_name']} was not selected",
               body=data.reason or slot["brief_title"], org_id=slot["agency_org_id"], entity_type="mandate_creator",
               entity_id=slot_id, deep_link="/agency/campaigns", reason="agency_requests")
        notify(conn, [slot["creator_user_id"]], "agency.not_selected", "You were not selected",
               body=slot["brief_title"], creator_id=slot["creator_id"], entity_type="mandate_creator",
               entity_id=slot_id, deep_link="/creator/agency", reason="agency")
        audit(conn, uid, "campaign.creator_rejected", "mandate_creator", slot_id, org_id=org_id)
        return proposal_row(conn, slot_id)
    if slot["brief_status"] != "open":
        raise conflict("Brief filled")
    filled = conn.execute("""
        SELECT (SELECT count(*) FROM applications WHERE brief_id=%(b)s AND status='accepted')
             + (SELECT count(*) FROM invitations WHERE brief_id=%(b)s AND status='accepted')
             + (SELECT count(*) FROM mandate_creators WHERE brief_id=%(b)s AND status='approved') AS n
        """, {"b": slot["brief_id"]}).fetchone()["n"]
    if filled >= slot["required_creator_count"]:
        raise conflict("Brief filled")
    if conn.execute("SELECT 1 FROM deals WHERE org_id=%s AND creator_id=%s AND source_brief_id=%s AND status<>'cancelled'",
                    (org_id, slot["creator_id"], slot["brief_id"])).fetchone():
        raise conflict("This campaign already has a deal for the creator")
    owner = conn.execute("""
        SELECT m.id, m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (slot["brief_owner_member_id"],)).fetchone()
    if owner is None:
        raise conflict("The brief needs an active owner before a deal can start.")
    member = membership(conn, uid, org_id)
    # R13 and R3: a brand colleague who already talks to this creator, or to their manager, keeps the approval waiting.
    lock_pair(conn, org_id, slot["creator_id"])
    try:
        check_manager_lock(conn, org_id, slot["creator_id"], owner["id"], brief_id=slot["brief_id"])
    except HTTPException as exc:
        return awaiting(conn, slot_id, "manager_contact", exc.detail)
    claim = engage_relationship(conn, org_id, slot["creator_id"], owner["id"], slot["brief_branch_id"],
                                brief_id=slot["brief_id"])
    if not claim["granted"]:
        holder = conn.execute("""
            SELECT u.full_name, b.name AS branch FROM org_members m JOIN users u ON u.id=m.user_id
            LEFT JOIN org_branches b ON b.id=%s WHERE m.id=%s
            """, (claim["owner_branch_id"], claim["owner_member_id"])).fetchone()
        where = f" in {holder['branch']}" if holder and holder["branch"] else ""
        return awaiting(conn, slot_id, "claim_owner",
                        f"{holder['full_name']}{where} is already talking to this creator. "
                        "Ask for a handoff or a delegation before approving.")
    thread = campaign_thread(conn, org_id, slot["creator_id"], owner["id"], slot["brief_branch_id"])
    deal_id = conn.execute("""
        INSERT INTO deals(org_id, branch_id, creator_id, thread_id, title, source, source_brief_id, owner_member_id,
                          currency, created_by_user_id, source_mandate_id)
        VALUES (%s,%s,%s,%s,%s,'brief',%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, slot["brief_branch_id"], slot["creator_id"], thread, slot["brief_title"], slot["brief_id"],
              owner["id"], slot["brief_currency"], uid, slot["mandate_id"])).fetchone()["id"]
    conn.execute("""
        INSERT INTO deal_participants(deal_id, user_id, party, participant_role, org_member_id, added_by_user_id)
        VALUES (%s,%s,'brand','owner',%s,%s),(%s,%s,'creator','creator',NULL,%s)
        """, (deal_id, owner["user_id"], owner["id"], uid, deal_id, slot["creator_user_id"], uid))
    conn.execute("""
        UPDATE mandate_creators SET status='approved', deal_id=%s, decided_at=now(), decided_by_user_id=%s,
            awaiting_review_reason=NULL, updated_at=now() WHERE id=%s
        """, (deal_id, uid, slot_id))
    conn.execute("""
        INSERT INTO chat_thread_origins(thread_id, origin_type, mandate_creator_id) VALUES (%s,'campaign_approval',%s)
        ON CONFLICT (mandate_creator_id) WHERE mandate_creator_id IS NOT NULL DO NOTHING
        """, (thread, slot_id))
    if filled + 1 >= slot["required_creator_count"]:
        conn.execute("UPDATE briefs SET status='filled', filled_at=now() WHERE id=%s AND status='open'",
                     (slot["brief_id"],))
    notify(conn, [slot["creator_user_id"]], "agency.approved", f"{slot['creator_name']}, you were approved",
           body=f"{slot['brief_title']}: the brand will talk to you about the contract in chat.",
           creator_id=slot["creator_id"], entity_type="deal", entity_id=deal_id, deal_id=deal_id,
           deep_link=f"/creator/deals/{deal_id}", reason="agency")
    notify(conn, agency_users, "agency.creator_approved", f"{slot['creator_name']} was approved",
           body=slot["brief_title"], org_id=slot["agency_org_id"], entity_type="deal", entity_id=deal_id,
           deep_link="/agency/campaigns", reason="agency_requests")
    audit(conn, uid, "campaign.creator_approved", "mandate_creator", slot_id, org_id=org_id, deal_id=deal_id,
          metadata={"deal_id": str(deal_id), "member_id": str(member["id"])})
    return proposal_row(conn, slot_id)


def proposal_row(conn, slot_id):
    return conn.execute(SLOT + " WHERE s.id=%s", (slot_id,)).fetchone()


