"""Agency opportunities and pitches (collabonet-flow-v3 sections 15A.3 to 15A.5): open briefs for verified agencies, save and
match to talent, a pitch with fee terms (route A), a brand's invitation to pitch (route C), the brand reading and
awarding a pitch, who can see a brief, ending a mandate and changing its fee.

A mandate is the brand's permission for one agency to bring creators to one brief. The brand still signs and pays the
creator. Fee terms are shown to the creator before they agree, and a change after the award needs new consent.
"""
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field

from modules.notify import holders, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .agency import branch_filter, expire_stale, rule, verified_agency
from .agency_links import LINK, link_up, open_link_thread, read_link, reserve_link
from .campaigns import BRIEF, EVENT, for_creator
from .common import audit, consume_step_up, membership
from .schemas import Input, Note, Patch, ShortText

router = APIRouter(prefix="/api/v1", tags=["agency pitches"])
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)]

# Briefs an agency may see: open, from another company, not hidden by the brand's audience setting, brand not blocking it.
VISIBLE = """b.status='open' AND b.org_id<>%(org)s AND o.kind='brand' AND (b.audience='open' OR (b.audience='invited_only'
    AND EXISTS (SELECT 1 FROM agency_brief_invites i WHERE i.brief_id=b.id AND i.agency_org_id=%(org)s
                AND i.status IN ('invited','accepted'))))
    AND NOT EXISTS (SELECT 1 FROM brand_agency_links l WHERE l.brand_org_id=b.org_id AND l.agency_org_id=%(org)s
                    AND l.status='blocked')"""
PITCH = """
SELECT m.id, m.link_id, m.brief_id, b.title AS brief_title, b.currency::text AS currency, b.required_creator_count,
    m.brand_org_id, bo.name AS brand_name, m.agency_org_id, ao.name AS agency_name, m.route, m.status, m.approach,
    m.timeline, m.fee_payer, m.brand_fee_terms, m.creator_fee_percent, m.fee_version, m.created_by_member_id,
    cu.full_name AS created_by_name, m.submitted_at, m.decided_at, m.ended_at, m.ended_by, m.end_reason, m.created_at,
    l.status AS link_status, l.agency_lead_member_id, au.full_name AS agency_lead_name,
    l.brand_owner_member_id, bu.full_name AS brand_owner_name,
    (SELECT t.id FROM chat_threads t WHERE t.org_id=m.brand_org_id AND t.agency_org_id=m.agency_org_id) AS thread_id,
    (SELECT to_jsonb(x) FROM (SELECT f.id, f.fee_payer, f.brand_fee_terms, f.creator_fee_percent, f.created_at
        FROM agency_mandate_fee_changes f WHERE f.mandate_id=m.id AND f.status='pending') x) AS pending_fee_change,
    (SELECT count(*) FROM mandate_creators s WHERE s.mandate_id=m.id AND s.status='approved') AS approved_count,
    (SELECT count(*) FROM mandate_creators s WHERE s.mandate_id=m.id AND s.status IN ('invited','consented','proposed'))
        AS open_count,
    b.branch_id AS brief_branch_id, b.owner_member_id AS brief_owner_member_id
FROM agency_mandates m
JOIN briefs b ON b.id=m.brief_id AND b.org_id=m.brand_org_id
JOIN organizations bo ON bo.id=m.brand_org_id JOIN organizations ao ON ao.id=m.agency_org_id
JOIN brand_agency_links l ON l.id=m.link_id
JOIN org_members cm ON cm.id=m.created_by_member_id JOIN users cu ON cu.id=cm.user_id
LEFT JOIN org_members am ON am.id=l.agency_lead_member_id LEFT JOIN users au ON au.id=am.user_id
LEFT JOIN org_members bm ON bm.id=l.brand_owner_member_id LEFT JOIN users bu ON bu.id=bm.user_id"""
INVITE = """
SELECT i.id, i.brief_id, b.title AS brief_title, i.brand_org_id, bo.name AS brand_name, i.agency_org_id,
    ao.name AS agency_name, i.link_id, i.message, i.status, i.expires_at, i.responded_at, i.created_at,
    iu.full_name AS invited_by_name
FROM agency_brief_invites i JOIN briefs b ON b.id=i.brief_id
JOIN organizations bo ON bo.id=i.brand_org_id JOIN organizations ao ON ao.id=i.agency_org_id
JOIN org_members im ON im.id=i.invited_by_member_id JOIN users iu ON iu.id=im.user_id"""
INTERNAL = ("brief_branch_id", "brief_owner_member_id")


class Fee(Input):
    fee_payer: Literal["brand", "creator", "both", "none"] = "none"
    brand_fee_terms: Note | None = None
    creator_fee_percent: Percent | None = None


class FeeChange(Fee):
    step_up_event_id: UUID


class PitchCreate(Fee):
    brief_id: UUID
    approach: Note | None = None
    timeline: ShortText | None = None


class PitchPatch(Patch):
    approach: Note | None = None
    timeline: ShortText | None = None
    fee_payer: Literal["brand", "creator", "both", "none"] | None = None
    brand_fee_terms: Note | None = None
    creator_fee_percent: Percent | None = None


class PitchDecision(Input):
    decision: Literal["award", "decline"]
    note: Note | None = None


class BriefInvite(Input):
    agency_org_id: UUID
    message: Note | None = None


class Audience(Input):
    audience: Literal["open", "invited_only", "creators_only"]


class EndMandate(Input):
    reason: Note | None = None
    step_up_event_id: UUID | None = None


class FeeDecision(Input):
    decision: Literal["accept", "reject"]


def check_fee(fee_payer, brand_terms, percent):
    """The fee rules the database also enforces, as plain sentences."""
    if fee_payer in ("creator", "both") and percent is None:
        raise HTTPException(422, "Say what percentage the creator pays.")
    if fee_payer in ("brand", "both") and not brand_terms:
        raise HTTPException(422, "Describe what the brand pays the agency.")
    if fee_payer in ("brand", "none"):
        percent = None
    if fee_payer in ("creator", "none"):
        brand_terms = None
    return brand_terms, percent


def clean(rows):
    for row in rows if isinstance(rows, list) else [rows]:
        for key in INTERNAL:
            row.pop(key, None)
    return rows


def read_pitch(conn, mandate_id):
    row = conn.execute(PITCH + " WHERE m.id=%s", (mandate_id,)).fetchone()
    if row is None:
        raise missing()
    return row


def agency_pitch(conn, org_id, mandate_id):
    row = conn.execute(PITCH + " WHERE m.id=%s AND m.agency_org_id=%s", (mandate_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


def brand_pitch(conn, uid, org_id, mandate_id, key):
    """A submitted pitch (or later) for one of this brand's briefs, when the caller may act on that brief."""
    row = conn.execute(PITCH + " WHERE m.id=%s AND m.brand_org_id=%s AND m.status<>'draft'",
                       (mandate_id, org_id)).fetchone()
    if row is None or org_grant(conn, uid, org_id, key, branch=row["brief_branch_id"],
                                owners=(row["brief_owner_member_id"],)) is None:
        raise missing()
    return row


# ---------------------------------------------------------------- opportunities
@router.get("/organizations/{org_id}/opportunities")
def opportunities(org_id: UUID, ctx: Context, q: str | None = Query(None, max_length=80),
                  saved: bool = False, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    """Open briefs with exactly the fields a creator sees. Never the budget cap, applicants, other pitches or notes."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OPPORTUNITIES_BRIEFS_VIEW, collection=True)
    verified_agency(conn, org_id)
    expire_stale(conn)
    rows = conn.execute(BRIEF + f"""
        WHERE {VISIBLE} AND (%(q)s::text IS NULL OR b.title ILIKE '%%' || %(q)s || '%%')
          AND (NOT %(saved)s OR EXISTS (SELECT 1 FROM agency_saved_briefs s WHERE s.brief_id=b.id AND s.agency_org_id=%(org)s))
        ORDER BY b.published_at DESC, b.id LIMIT %(limit)s OFFSET %(offset)s
        """, {"org": org_id, "q": q, "saved": saved, "limit": limit, "offset": offset}).fetchall()
    for row in rows:
        for_creator(row)
        row["saved"] = bool(conn.execute("SELECT 1 FROM agency_saved_briefs WHERE agency_org_id=%s AND brief_id=%s",
                                         (org_id, row["id"])).fetchone())
        row["pitch"] = conn.execute("""
            SELECT id, status FROM agency_mandates WHERE brief_id=%s AND agency_org_id=%s
              AND status IN ('draft','submitted','active') """, (row["id"], org_id)).fetchone()
        row["invited"] = bool(conn.execute("""
            SELECT 1 FROM agency_brief_invites WHERE brief_id=%s AND agency_org_id=%s AND status IN ('invited','accepted')
            """, (row["id"], org_id)).fetchone())
    return {"briefs": rows}


@router.get("/organizations/{org_id}/opportunities/events")
def opportunity_events(org_id: UUID, ctx: Context, limit: int = Query(30, ge=1, le=100)):
    """Agencies see events so they can plan. A staffer joins an event through the creator's own role."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OPPORTUNITIES_EVENTS_VIEW, collection=True)
    verified_agency(conn, org_id)
    rows = conn.execute(EVENT + """
        WHERE e.status IN ('published','full') AND e.starts_at>now() AND e.org_id<>%s AND o.kind='brand'
          AND NOT EXISTS (SELECT 1 FROM brand_agency_links l WHERE l.brand_org_id=e.org_id AND l.agency_org_id=%s
                          AND l.status='blocked')
        ORDER BY e.starts_at, e.id LIMIT %s
        """, (org_id, org_id, limit)).fetchall()
    return {"events": [for_creator(row) for row in rows]}


def visible_brief(conn, org_id, brief_id):
    row = conn.execute(BRIEF + f" WHERE b.id=%(brief)s AND {VISIBLE}", {"org": org_id, "brief": brief_id}).fetchone()
    if row is None:
        raise missing()
    return row


@router.put("/organizations/{org_id}/opportunities/{brief_id}/save")
def save_brief(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OPPORTUNITIES_BRIEFS_SAVE, collection=True)
    verified_agency(conn, org_id)
    visible_brief(conn, org_id, brief_id)
    member = membership(conn, uid, org_id)
    conn.execute("""
        INSERT INTO agency_saved_briefs(agency_org_id, brief_id, saved_by_member_id) VALUES (%s,%s,%s)
        ON CONFLICT DO NOTHING
        """, (org_id, brief_id, member["id"]))
    return {"brief_id": brief_id, "saved": True}


@router.delete("/organizations/{org_id}/opportunities/{brief_id}/save")
def unsave_brief(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OPPORTUNITIES_BRIEFS_SAVE, collection=True)
    conn.execute("DELETE FROM agency_saved_briefs WHERE agency_org_id=%s AND brief_id=%s", (org_id, brief_id))
    return {"brief_id": brief_id, "saved": False}


@router.get("/organizations/{org_id}/opportunities/{brief_id}/matches")
def match_to_talent(org_id: UUID, brief_id: UUID, ctx: Context):
    """Represented creators ranked by how many of the brief's genres they cover. Creators already on a route to this
    brief are marked unavailable, without saying which route."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OPPORTUNITIES_ROSTER_MATCH, collection=True)
    roster_grant = require_org(conn, uid, org_id, k.ORG_TALENT_ROSTER_VIEW, collection=True)
    verified_agency(conn, org_id)
    visible_brief(conn, org_id, brief_id)
    rows = conn.execute("""
        SELECT c.id, c.display_name, c.handle::text AS handle, c.headline, c.city,
            COALESCE((SELECT array_agg(g.name ORDER BY g.name) FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
                       JOIN brief_genres bg ON bg.genre_id=g.id AND bg.brief_id=%(brief)s WHERE cg.creator_id=c.id),
                     '{}') AS matched_genres,
            NOT EXISTS (SELECT 1 FROM applications a WHERE a.brief_id=%(brief)s AND a.creator_id=c.id
                          AND a.status IN ('applied','accepted'))
              AND NOT EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id=%(brief)s AND i.creator_id=c.id
                          AND (i.status IN ('accepted','held') OR i.status='invited' AND i.expires_at>now()))
              AND NOT EXISTS (SELECT 1 FROM mandate_creators s WHERE s.brief_id=%(brief)s AND s.creator_id=c.id
                          AND s.status IN ('consented','proposed','approved')) AS available
        FROM agency_representations r JOIN creators c ON c.id=r.creator_id AND c.status='active'
        LEFT JOIN org_members sm ON sm.id=r.staffer_member_id
        WHERE r.agency_org_id=%(org)s AND r.status='active'
          AND (%(branches)s::uuid[] IS NULL OR sm.home_branch_id=ANY(%(branches)s))
        ORDER BY cardinality(COALESCE((SELECT array_agg(g.id) FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
            JOIN brief_genres bg ON bg.genre_id=g.id AND bg.brief_id=%(brief)s WHERE cg.creator_id=c.id), '{}')) DESC,
            c.display_name
        """, {"org": org_id, "brief": brief_id, "branches": branch_filter(conn, roster_grant)}).fetchall()
    return {"matches": rows}


# ---------------------------------------------------------------- pitches (agency side)
@router.get("/organizations/{org_id}/pitches")
def list_pitches(org_id: UUID, ctx: Context, status: str | None = Query(None, pattern=r"^(draft|submitted|active|declined|withdrawn|completed|ended)$")):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_LIST_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute(PITCH + """
        WHERE m.agency_org_id=%s AND (%s::text IS NULL OR m.status=%s) ORDER BY m.updated_at DESC, m.id
        """, (org_id, status, status)).fetchall()
    return {"pitches": clean(rows)}


@router.get("/organizations/{org_id}/pitches/{mandate_id}")
def get_pitch(org_id: UUID, mandate_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_LIST_VIEW, collection=True)
    return clean(agency_pitch(conn, org_id, mandate_id))


def lead_only(conn, link, member_id):
    if link["agency_lead_member_id"] not in (None, member_id):
        raise conflict(f"{link['agency_lead_name']} holds the relationship with {link['brand_name']}. "
                       "Pitches go through them, or through a colleague they hand it to.")


@router.post("/organizations/{org_id}/pitches", status_code=201)
def create_pitch(org_id: UUID, data: PitchCreate, ctx: Context):
    """Start a pitch on an open brief. The first pitch to a brand makes the pitching staffer the account lead (R9)."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_DRAFT_CREATE, collection=True)
    verified_agency(conn, org_id)
    member = membership(conn, uid, org_id)
    brief = visible_brief(conn, org_id, data.brief_id)
    if conn.execute("""SELECT 1 FROM agency_mandates WHERE brief_id=%s AND agency_org_id=%s
                       AND status IN ('draft','submitted','active')""", (data.brief_id, org_id)).fetchone():
        raise conflict("Your agency already has a pitch on this brief.")
    terms, percent = check_fee(data.fee_payer, data.brand_fee_terms, data.creator_fee_percent)
    link = reserve_link(conn, brief["org_id"], org_id, member["id"], uid)
    mandate_id = conn.execute("""
        INSERT INTO agency_mandates(link_id, brand_org_id, agency_org_id, brief_id, route, status, approach, timeline,
            fee_payer, brand_fee_terms, creator_fee_percent, created_by_member_id)
        VALUES (%s,%s,%s,%s,'pitch','draft',%s,%s,%s,%s,%s,%s) RETURNING id
        """, (link["id"], brief["org_id"], org_id, data.brief_id, data.approach, data.timeline, data.fee_payer, terms,
              percent, member["id"])).fetchone()["id"]
    audit(conn, uid, "pitch.created", "agency_mandate", mandate_id, org_id=org_id,
          metadata={"brief_id": str(data.brief_id)})
    return clean(agency_pitch(conn, org_id, mandate_id))


@router.patch("/organizations/{org_id}/pitches/{mandate_id}")
def edit_pitch(org_id: UUID, mandate_id: UUID, data: PitchPatch, ctx: Context):
    """Edit a draft, or a submitted pitch the brand has not decided yet (the brand sees the new version)."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_DRAFT_EDIT, collection=True)
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND agency_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = agency_pitch(conn, org_id, mandate_id)
    if pitch["status"] not in ("draft", "submitted"):
        raise conflict("After the brand awards a pitch, fee changes need the brand's agreement. Use the fee form.")
    changes = data.changes()
    merged = {**{key: pitch[key] for key in ("approach", "timeline", "fee_payer", "brand_fee_terms",
                                            "creator_fee_percent")}, **changes}
    merged["brand_fee_terms"], merged["creator_fee_percent"] = check_fee(
        merged["fee_payer"], merged["brand_fee_terms"], merged["creator_fee_percent"])
    fee_changed = any(merged[key] != pitch[key] for key in ("fee_payer", "brand_fee_terms", "creator_fee_percent"))
    conn.execute("""
        UPDATE agency_mandates SET approach=%s, timeline=%s, fee_payer=%s, brand_fee_terms=%s, creator_fee_percent=%s,
            fee_version=fee_version + %s, updated_at=now() WHERE id=%s
        """, (merged["approach"], merged["timeline"], merged["fee_payer"], merged["brand_fee_terms"],
              merged["creator_fee_percent"], int(fee_changed and pitch["status"] == "submitted"), mandate_id))
    audit(conn, uid, "pitch.edited", "agency_mandate", mandate_id, org_id=org_id,
          metadata={"fields": sorted(changes), "fee_changed": fee_changed})
    return clean(agency_pitch(conn, org_id, mandate_id))


@router.post("/organizations/{org_id}/pitches/{mandate_id}/submit")
def submit_pitch(org_id: UUID, mandate_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_PITCH_SUBMIT, collection=True)
    member = membership(conn, uid, org_id)
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND agency_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = agency_pitch(conn, org_id, mandate_id)
    if pitch["status"] != "draft":
        raise conflict("Only a draft pitch can be submitted.")
    link = read_link(conn, pitch["link_id"])
    if link["status"] == "blocked":
        raise missing()
    lead_only(conn, link, member["id"])
    if not pitch["approach"] or not pitch["timeline"]:
        raise HTTPException(422, "Describe your approach and give a timeline before submitting.")
    visible_brief(conn, org_id, pitch["brief_id"])
    conn.execute("UPDATE agency_mandates SET status='submitted', submitted_at=now(), updated_at=now() WHERE id=%s",
                 (mandate_id,))
    brief = conn.execute("SELECT branch_id, owner_member_id FROM briefs WHERE id=%s", (pitch["brief_id"],)).fetchone()
    owner = conn.execute("SELECT user_id FROM org_members WHERE id=%s", (brief["owner_member_id"],)).fetchone()
    notify(conn, [owner["user_id"], *holders(conn, pitch["brand_org_id"], k.ORG_AGENCIES_PITCHES_VIEW,
                                             branch=brief["branch_id"], owners=(brief["owner_member_id"],))],
           "agency.pitch_received", f"{pitch['agency_name']} pitched on {pitch['brief_title']}",
           body=pitch["approach"], org_id=pitch["brand_org_id"], entity_type="agency_mandate", entity_id=mandate_id,
           deep_link="/brand/agencies?tab=pitches", reason="brief_owner")
    audit(conn, uid, "pitch.submitted", "agency_mandate", mandate_id, org_id=org_id)
    return clean(agency_pitch(conn, org_id, mandate_id))


@router.post("/organizations/{org_id}/pitches/{mandate_id}/withdraw")
def withdraw_pitch(org_id: UUID, mandate_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_PITCH_WITHDRAW, collection=True)
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND agency_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = agency_pitch(conn, org_id, mandate_id)
    if pitch["status"] not in ("draft", "submitted"):
        raise conflict("Once the brand awarded the pitch, leave the campaign instead.")
    conn.execute("UPDATE agency_mandates SET status='withdrawn', ended_at=now(), ended_by='agency', updated_at=now() "
                 "WHERE id=%s", (mandate_id,))
    close_idle_link(conn, pitch["link_id"], "agency")
    if pitch["status"] == "submitted":
        notify(conn, holders(conn, pitch["brand_org_id"], k.ORG_AGENCIES_PITCHES_VIEW), "agency.pitch_withdrawn",
               f"{pitch['agency_name']} withdrew a pitch", body=pitch["brief_title"], org_id=pitch["brand_org_id"],
               entity_type="agency_mandate", entity_id=mandate_id, deep_link="/brand/agencies?tab=pitches",
               reason="brief_owner")
    audit(conn, uid, "pitch.withdrawn", "agency_mandate", mandate_id, org_id=org_id)
    return clean(agency_pitch(conn, org_id, mandate_id))


def close_idle_link(conn, link_id, by):
    """A link that only existed to reserve the brand closes when its last pitch ends and no approach is open."""
    link = read_link(conn, link_id)
    if link["status"] != "requested" or link["approach_message"]:
        return
    if conn.execute("""SELECT 1 FROM agency_mandates WHERE link_id=%s AND status IN ('draft','submitted','active')
                       UNION ALL SELECT 1 FROM agency_brief_invites WHERE link_id=%s AND status='invited'""",
                    (link_id, link_id)).fetchone():
        return
    conn.execute("UPDATE brand_agency_links SET status='ended', ended_at=now(), ended_by=%s, updated_at=now() "
                 "WHERE id=%s", (by, link_id))


# ---------------------------------------------------------------- fee changes after the award
@router.put("/organizations/{org_id}/pitches/{mandate_id}/fee")
def change_fee(org_id: UUID, mandate_id: UUID, data: FeeChange, ctx: Context):
    """Before the award the fee is part of the pitch. After it, the brand has to accept the change and every creator
    who agreed or was proposed must agree again."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_CAMPAIGNS_FEE_SET, collection=True, step_up=True)
    member = membership(conn, uid, org_id)
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND agency_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = agency_pitch(conn, org_id, mandate_id)
    if pitch["status"] != "active":
        raise conflict("Edit the pitch itself until the brand awards it.")
    terms, percent = check_fee(data.fee_payer, data.brand_fee_terms, data.creator_fee_percent)
    if (data.fee_payer, terms, percent) == (pitch["fee_payer"], pitch["brand_fee_terms"], pitch["creator_fee_percent"]):
        raise conflict("These are the fee terms already in place.")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    conn.execute("""UPDATE agency_mandate_fee_changes SET status='withdrawn', decided_at=now()
                    WHERE mandate_id=%s AND status='pending'""", (mandate_id,))
    conn.execute("""
        INSERT INTO agency_mandate_fee_changes(mandate_id, fee_payer, brand_fee_terms, creator_fee_percent, status,
            proposed_by_member_id) VALUES (%s,%s,%s,%s,'pending',%s)
        """, (mandate_id, data.fee_payer, terms, percent, member["id"]))
    notify(conn, holders(conn, pitch["brand_org_id"], k.ORG_AGENCIES_PITCHES_DECIDE), "agency.fee_change_proposed",
           f"{pitch['agency_name']} proposes new fee terms", body=pitch["brief_title"], org_id=pitch["brand_org_id"],
           entity_type="agency_mandate", entity_id=mandate_id, deep_link="/brand/agencies?tab=campaigns",
           reason="brief_owner")
    audit(conn, uid, "pitch.fee_change_proposed", "agency_mandate", mandate_id, org_id=org_id)
    return clean(agency_pitch(conn, org_id, mandate_id))


@router.post("/organizations/{org_id}/mandates/{mandate_id}/fee-change/decision")
def decide_fee_change(org_id: UUID, mandate_id: UUID, data: FeeDecision, ctx: Context):
    conn, uid = ctx
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND brand_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = brand_pitch(conn, uid, org_id, mandate_id, k.ORG_AGENCIES_PITCHES_DECIDE)
    change = conn.execute("SELECT * FROM agency_mandate_fee_changes WHERE mandate_id=%s AND status='pending'",
                          (mandate_id,)).fetchone()
    if pitch["status"] != "active" or change is None:
        raise conflict("There is no fee change waiting for you.")
    conn.execute("UPDATE agency_mandate_fee_changes SET status=%s, decided_by_user_id=%s, decided_at=now() WHERE id=%s",
                 ("accepted" if data.decision == "accept" else "rejected", uid, change["id"]))
    agency_users = holders(conn, pitch["agency_org_id"], k.ORG_CAMPAIGNS_FEE_VIEW)
    if data.decision == "accept":
        conn.execute("""
            UPDATE agency_mandates SET fee_payer=%s, brand_fee_terms=%s, creator_fee_percent=%s,
                fee_version=fee_version+1, updated_at=now() WHERE id=%s
            """, (change["fee_payer"], change["brand_fee_terms"], change["creator_fee_percent"], mandate_id))
        reset = conn.execute("""
            UPDATE mandate_creators SET status='invited', consented_at=NULL, consented_by_user_id=NULL,
                consented_fee_version=NULL, consented_terms=NULL, proposed_at=NULL, awaiting_review_reason=NULL,
                expires_at=now() + make_interval(days => %s), updated_at=now()
            WHERE mandate_id=%s AND status IN ('consented','proposed') RETURNING creator_id
            """, (rule(conn, "campaign_invite_expiry_days"), mandate_id)).fetchall()
        for row in reset:
            owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (row["creator_id"],)).fetchone()
            notify(conn, [owner["owner_user_id"]], "agency.fee_changed", "Review the new fee terms",
                   body=f"{pitch['agency_name']}'s fee for {pitch['brief_title']} changed. Agree again to stay in.",
                   creator_id=row["creator_id"], entity_type="agency_mandate", entity_id=mandate_id,
                   deep_link="/creator/agency", reason="agency")
    notify(conn, agency_users, "agency.fee_change_decided",
           f"{pitch['brand_name']} {'accepted' if data.decision == 'accept' else 'rejected'} the fee change",
           body=pitch["brief_title"], org_id=pitch["agency_org_id"], entity_type="agency_mandate",
           entity_id=mandate_id, deep_link="/agency/campaigns", reason="agency_requests")
    audit(conn, uid, f"pitch.fee_change_{data.decision}ed", "agency_mandate", mandate_id, org_id=org_id)
    return clean(read_pitch(conn, mandate_id))


# ---------------------------------------------------------------- the brand reads and decides pitches
@router.get("/organizations/{org_id}/agency-pitches")
def brand_pitches(org_id: UUID, ctx: Context, brief_id: UUID | None = None,
                  status: str | None = Query(None, pattern=r"^(submitted|active|declined|withdrawn|completed|ended)$")):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_PITCHES_VIEW, collection=True)
    rows = conn.execute(PITCH + """
        WHERE m.brand_org_id=%s AND m.status<>'draft' AND (%s::uuid IS NULL OR m.brief_id=%s)
          AND (%s::text IS NULL OR m.status=%s) ORDER BY (m.status='submitted') DESC, m.updated_at DESC, m.id
        """, (org_id, brief_id, brief_id, status, status)).fetchall()
    visible = [r for r in rows if org_grant(conn, uid, org_id, k.ORG_AGENCIES_PITCHES_VIEW, branch=r["brief_branch_id"],
                                            owners=(r["brief_owner_member_id"],))]
    return {"pitches": clean(visible)}


@router.post("/organizations/{org_id}/pitches/{mandate_id}/discuss")
def open_discussion(org_id: UUID, mandate_id: UUID, ctx: Context):
    """Talk before awarding: makes the brand-agency link linked and opens the thread."""
    conn, uid = ctx
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND brand_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = brand_pitch(conn, uid, org_id, mandate_id, k.ORG_AGENCIES_PITCHES_DECIDE)
    if pitch["status"] not in ("submitted", "active"):
        raise conflict("This pitch is closed.")
    member = membership(conn, uid, org_id)
    if pitch["link_status"] in ("requested", "declined"):
        if pitch["link_status"] == "declined":
            conn.execute("UPDATE brand_agency_links SET status='requested', updated_at=now() WHERE id=%s",
                         (pitch["link_id"],))
        link_up(conn, pitch["link_id"], member["id"], uid)
    else:
        open_link_thread(conn, read_link(conn, pitch["link_id"]))
    agency_lead = conn.execute("SELECT user_id FROM org_members WHERE id=%s",
                               (pitch["agency_lead_member_id"],)).fetchone() if pitch["agency_lead_member_id"] else None
    notify(conn, [agency_lead["user_id"]] if agency_lead else [], "agency.discussion_opened",
           f"{pitch['brand_name']} wants to talk about {pitch['brief_title']}", org_id=pitch["agency_org_id"],
           entity_type="agency_mandate", entity_id=mandate_id, deep_link="/agency/inbox", reason="agency_requests")
    audit(conn, uid, "pitch.discussion_opened", "agency_mandate", mandate_id, org_id=org_id)
    return clean(read_pitch(conn, mandate_id))


@router.post("/organizations/{org_id}/pitches/{mandate_id}/decision")
def decide_pitch(org_id: UUID, mandate_id: UUID, data: PitchDecision, ctx: Context):
    conn, uid = ctx
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s AND brand_org_id=%s FOR UPDATE", (mandate_id, org_id))
    pitch = brand_pitch(conn, uid, org_id, mandate_id, k.ORG_AGENCIES_PITCHES_DECIDE)
    if pitch["status"] != "submitted":
        raise conflict("This pitch was already decided or withdrawn.")
    member = membership(conn, uid, org_id)
    users = holders(conn, pitch["agency_org_id"], k.ORG_PITCHES_LIST_VIEW)
    if data.decision == "award":
        brief = conn.execute("SELECT status::text AS status FROM briefs WHERE id=%s", (pitch["brief_id"],)).fetchone()
        if brief["status"] != "open":
            raise conflict("This brief is no longer open.")
        conn.execute("""
            UPDATE agency_mandates SET status='active', decided_by_user_id=%s, decided_at=now(), updated_at=now()
            WHERE id=%s
            """, (uid, mandate_id))
        if pitch["link_status"] in ("requested", "declined"):
            if pitch["link_status"] == "declined":
                conn.execute("UPDATE brand_agency_links SET status='requested', updated_at=now() WHERE id=%s",
                             (pitch["link_id"],))
            link_up(conn, pitch["link_id"], member["id"], uid)
        else:
            open_link_thread(conn, read_link(conn, pitch["link_id"]))
        notify(conn, users, "agency.pitch_awarded", f"{pitch['brand_name']} awarded your pitch",
               body=f"You can now bring creators to {pitch['brief_title']}.", org_id=pitch["agency_org_id"],
               entity_type="agency_mandate", entity_id=mandate_id, deep_link="/agency/campaigns",
               reason="agency_requests")
    else:
        conn.execute("""
            UPDATE agency_mandates SET status='declined', decided_by_user_id=%s, decided_at=now(), end_reason=%s,
                updated_at=now() WHERE id=%s
            """, (uid, data.note, mandate_id))
        if pitch["link_status"] == "requested":
            conn.execute("""UPDATE brand_agency_links SET status='declined', decided_by_user_id=%s, decided_at=now(),
                            updated_at=now() WHERE id=%s AND status='requested' AND NOT EXISTS (
                              SELECT 1 FROM agency_mandates WHERE link_id=%s AND status IN ('draft','submitted','active'))
                         """, (uid, pitch["link_id"], pitch["link_id"]))
        notify(conn, users, "agency.pitch_declined", f"{pitch['brand_name']} declined your pitch",
               body=data.note or pitch["brief_title"], org_id=pitch["agency_org_id"], entity_type="agency_mandate",
               entity_id=mandate_id, deep_link="/agency/campaigns?tab=pitches", reason="agency_requests")
    audit(conn, uid, f"pitch.{data.decision}ed" if data.decision == "award" else "pitch.declined",
          "agency_mandate", mandate_id, org_id=org_id)
    return clean(read_pitch(conn, mandate_id))


# ---------------------------------------------------------------- route C: the brand invites an agency to a brief
@router.put("/organizations/{org_id}/briefs/{brief_id}/audience")
def set_audience(org_id: UUID, brief_id: UUID, data: Audience, ctx: Context):
    """Who may see this brief: every verified agency and creator, invited agencies only, or creators only."""
    conn, uid = ctx
    brief = conn.execute("SELECT id, branch_id, owner_member_id, audience FROM briefs WHERE id=%s AND org_id=%s",
                         (brief_id, org_id)).fetchone()
    if brief is None:
        raise missing()
    require_org(conn, uid, org_id, k.ORG_AGENCIES_BRIEF_SET_ACCESS, branch=brief["branch_id"],
                owners=(brief["owner_member_id"],))
    conn.execute("UPDATE briefs SET audience=%s, updated_at=now() WHERE id=%s", (data.audience, brief_id))
    audit(conn, uid, "brief.audience_changed", "brief", brief_id, org_id=org_id,
          metadata={"from": brief["audience"], "to": data.audience})
    return {"brief_id": brief_id, "audience": data.audience}


@router.post("/organizations/{org_id}/briefs/{brief_id}/agency-invites", status_code=201)
def invite_agency(org_id: UUID, brief_id: UUID, data: BriefInvite, ctx: Context):
    conn, uid = ctx
    brief = conn.execute("""
        SELECT id, branch_id, owner_member_id, title, status::text AS status FROM briefs WHERE id=%s AND org_id=%s
        """, (brief_id, org_id)).fetchone()
    if brief is None:
        raise missing()
    require_org(conn, uid, org_id, k.ORG_AGENCIES_BRIEF_INVITE, branch=brief["branch_id"],
                owners=(brief["owner_member_id"],))
    member = membership(conn, uid, org_id)
    if brief["status"] != "open":
        raise conflict("Only an open brief can invite an agency.")
    agency = conn.execute("""
        SELECT id, name FROM organizations WHERE id=%s AND kind='agency' AND status='active'
          AND verification_status='verified'
        """, (data.agency_org_id,)).fetchone()
    if agency is None:
        raise missing()
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"link:{org_id}:{data.agency_org_id}",))
    link = conn.execute(LINK + " WHERE l.brand_org_id=%s AND l.agency_org_id=%s",
                        (org_id, data.agency_org_id)).fetchone()
    if link is not None and link["status"] == "blocked":
        raise conflict("You blocked this agency. Unblock it from the Agencies page first.")
    if link is None:
        link_id = conn.execute("""
            INSERT INTO brand_agency_links(brand_org_id, agency_org_id, brand_owner_member_id, status,
                requested_by_user_id) VALUES (%s,%s,%s,'requested',%s) RETURNING id
            """, (org_id, data.agency_org_id, member["id"], uid)).fetchone()["id"]
    else:
        link_id = link["id"]
        if link["status"] in ("declined", "ended"):
            conn.execute("""UPDATE brand_agency_links SET status='requested', brand_owner_member_id=%s,
                            agency_lead_member_id=NULL, approach_message=NULL, decided_at=NULL, ended_at=NULL,
                            ended_by=NULL, requested_by_user_id=%s, updated_at=now() WHERE id=%s""",
                         (member["id"], uid, link_id))
        elif link["brand_owner_member_id"] is None:
            conn.execute("UPDATE brand_agency_links SET brand_owner_member_id=%s WHERE id=%s", (member["id"], link_id))
    if conn.execute("SELECT 1 FROM agency_brief_invites WHERE brief_id=%s AND agency_org_id=%s AND status='invited'",
                    (brief_id, data.agency_org_id)).fetchone():
        raise conflict("This agency already has an invitation to this brief.")
    invite_id = conn.execute("""
        INSERT INTO agency_brief_invites(brand_org_id, brief_id, agency_org_id, link_id, invited_by_member_id, message,
            status, expires_at)
        VALUES (%s,%s,%s,%s,%s,%s,'invited', now() + make_interval(days => %s)) RETURNING id
        """, (org_id, brief_id, data.agency_org_id, link_id, member["id"], data.message,
              rule(conn, "brief_invite_expiry_days"))).fetchone()["id"]
    notify(conn, holders(conn, data.agency_org_id, k.ORG_PITCHES_LIST_VIEW), "agency.brief_invite",
           f"Invitation to pitch on {brief['title']}", body=data.message, org_id=data.agency_org_id,
           entity_type="agency_brief_invite", entity_id=invite_id, deep_link="/agency/campaigns?tab=invites",
           reason="agency_requests")
    audit(conn, uid, "brief.agency_invited", "brief", brief_id, org_id=org_id,
          metadata={"agency_org_id": str(data.agency_org_id)})
    return conn.execute(INVITE + " WHERE i.id=%s", (invite_id,)).fetchone()


@router.get("/organizations/{org_id}/agency-invites")
def brand_invites(org_id: UUID, ctx: Context, brief_id: UUID | None = None):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_PITCHES_VIEW, collection=True)
    expire_stale(conn)
    return {"invites": conn.execute(INVITE + """
        WHERE i.brand_org_id=%s AND (%s::uuid IS NULL OR i.brief_id=%s) ORDER BY i.created_at DESC, i.id
        """, (org_id, brief_id, brief_id)).fetchall()}


@router.get("/organizations/{org_id}/brief-invites")
def agency_invites(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_LIST_VIEW, collection=True)
    expire_stale(conn)
    return {"invites": conn.execute(INVITE + " WHERE i.agency_org_id=%s ORDER BY i.created_at DESC, i.id",
                                    (org_id,)).fetchall()}


def open_invite(conn, org_id, invite_id):
    invite = conn.execute("SELECT * FROM agency_brief_invites WHERE id=%s AND agency_org_id=%s FOR UPDATE",
                          (invite_id, org_id)).fetchone()
    if invite is None:
        raise missing()
    if invite["status"] != "invited":
        raise conflict("This invitation was already answered, withdrawn or expired.")
    return invite


@router.post("/organizations/{org_id}/brief-invites/{invite_id}/accept")
def accept_invite(org_id: UUID, invite_id: UUID, ctx: Context):
    """Accepting links the two companies and starts a draft pitch for the agency to fill in (route C)."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_DRAFT_CREATE, collection=True)
    verified_agency(conn, org_id)
    member = membership(conn, uid, org_id)
    invite = open_invite(conn, org_id, invite_id)
    link = read_link(conn, invite["link_id"])
    if link["status"] in ("blocked", "ended", "declined"):
        raise conflict("This invitation is no longer valid.")
    lead_only(conn, link, member["id"])
    visible_brief(conn, org_id, invite["brief_id"])
    if conn.execute("""SELECT 1 FROM agency_mandates WHERE brief_id=%s AND agency_org_id=%s
                       AND status IN ('draft','submitted','active')""", (invite["brief_id"], org_id)).fetchone():
        raise conflict("Your agency already has a pitch on this brief.")
    conn.execute("UPDATE brand_agency_links SET agency_lead_member_id=%s WHERE id=%s", (member["id"], link["id"]))
    link_up(conn, link["id"], link["brand_owner_member_id"], uid)
    conn.execute("UPDATE agency_brief_invites SET status='accepted', responded_at=now() WHERE id=%s", (invite_id,))
    mandate_id = conn.execute("""
        INSERT INTO agency_mandates(link_id, brand_org_id, agency_org_id, brief_id, route, status, created_by_member_id)
        VALUES (%s,%s,%s,%s,'invite','draft',%s) RETURNING id
        """, (link["id"], invite["brand_org_id"], org_id, invite["brief_id"], member["id"])).fetchone()["id"]
    owner = conn.execute("SELECT user_id FROM org_members WHERE id=%s", (invite["invited_by_member_id"],)).fetchone()
    notify(conn, [owner["user_id"]], "agency.brief_invite_accepted", f"{link['agency_name']} accepted your invitation",
           body="They will send a pitch with their fee terms.", org_id=invite["brand_org_id"],
           entity_type="agency_brief_invite", entity_id=invite_id, deep_link="/brand/agencies?tab=pitches",
           reason="brief_owner")
    audit(conn, uid, "brief_invite.accepted", "agency_brief_invite", invite_id, org_id=org_id)
    return clean(agency_pitch(conn, org_id, mandate_id))


@router.post("/organizations/{org_id}/brief-invites/{invite_id}/decline")
def decline_invite(org_id: UUID, invite_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_DRAFT_CREATE, collection=True)
    invite = open_invite(conn, org_id, invite_id)
    conn.execute("UPDATE agency_brief_invites SET status='declined', responded_at=now() WHERE id=%s", (invite_id,))
    close_idle_link(conn, invite["link_id"], "agency")
    audit(conn, uid, "brief_invite.declined", "agency_brief_invite", invite_id, org_id=org_id)
    return conn.execute(INVITE + " WHERE i.id=%s", (invite_id,)).fetchone()


# ---------------------------------------------------------------- ending a mandate
@router.post("/mandates/{mandate_id}/end")
def end_mandate(mandate_id: UUID, data: EndMandate, ctx: Context):
    """The brand ends the mandate or the agency leaves the campaign. Creators not yet approved are cancelled and told.
    Approved deals continue between the brand and the creator, and the agency keeps a read-only record."""
    conn, uid = ctx
    row = conn.execute("SELECT brand_org_id, agency_org_id FROM agency_mandates WHERE id=%s", (mandate_id,)).fetchone()
    if row is None:
        raise missing()
    side = None
    if org_grant(conn, uid, row["brand_org_id"], k.ORG_AGENCIES_MANDATE_END, collection=True):
        side = "brand"
    elif org_grant(conn, uid, row["agency_org_id"], k.ORG_CAMPAIGNS_MANDATE_END, collection=True, step_up=True):
        side = "agency"
    if side is None:
        raise missing()
    conn.execute("SELECT id FROM agency_mandates WHERE id=%s FOR UPDATE", (mandate_id,))
    pitch = read_pitch(conn, mandate_id)
    if pitch["status"] != "active":
        raise conflict("Only a campaign the brand awarded can be ended.")
    if side == "agency":  # leaving a campaign is a step-up action (org.campaigns.mandate.end)
        if data.step_up_event_id is None:
            raise HTTPException(403, "A fresh verification for this action is required")
        consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", row["agency_org_id"])
    reason = data.reason or ("The brand ended the campaign" if side == "brand" else "The agency left the campaign")
    cancelled = conn.execute("""
        SELECT s.id, s.creator_id, c.owner_user_id FROM mandate_creators s JOIN creators c ON c.id=s.creator_id
        WHERE s.mandate_id=%s AND s.status IN ('invited','consented','proposed')
        """, (mandate_id,)).fetchall()
    conn.execute("SELECT fn_end_mandate(%s,%s,%s)", (mandate_id, side, reason))
    for slot in cancelled:
        notify(conn, [slot["owner_user_id"]], "agency.campaign_ended", f"{pitch['brief_title']} campaign ended",
               body=reason, creator_id=slot["creator_id"], entity_type="agency_mandate", entity_id=mandate_id,
               deep_link="/creator/agency", reason="agency")
    other = pitch["agency_org_id"] if side == "brand" else pitch["brand_org_id"]
    key = k.ORG_PITCHES_LIST_VIEW if side == "brand" else k.ORG_AGENCIES_PITCHES_VIEW
    notify(conn, holders(conn, other, key), "agency.mandate_ended",
           f"{pitch['brand_name'] if side == 'brand' else pitch['agency_name']} ended the campaign",
           body=reason, org_id=other, entity_type="agency_mandate", entity_id=mandate_id,
           deep_link="/agency/campaigns" if side == "brand" else "/brand/agencies?tab=campaigns", reason="agency_requests")
    audit(conn, uid, "mandate.ended", "agency_mandate", mandate_id,
          org_id=row["brand_org_id"] if side == "brand" else row["agency_org_id"],
          metadata={"by": side, "reason": reason, "creators_cancelled": len(cancelled)})
    return clean(read_pitch(conn, mandate_id))


