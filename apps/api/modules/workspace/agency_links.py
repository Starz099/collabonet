"""Brand-agency links (collabonet-flow-v3 sections 15A.1, 15A.4, 15A.5): the brand directory, approaches, the brand's
decision, the account lead and the brand's contact, ending or blocking a relationship, and the chat thread between the
two companies.

One link per (brand, agency). The agency's first pitch or approach reserves the brand for one staffer, the account lead
(R9). Nothing here moves money.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from modules.messaging.repository import event
from modules.notify import holders, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .agency import expire_stale, rule, verified_agency
from .common import audit, consume_step_up, membership
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1", tags=["agency links"])

LINK = """
SELECT l.id, l.brand_org_id, bo.name AS brand_name, l.agency_org_id, ao.name AS agency_name, l.status,
    l.approach_message, l.brand_owner_member_id, bu.full_name AS brand_owner_name, l.agency_lead_member_id,
    au.full_name AS agency_lead_name, (am.status = 'active') AS lead_active, l.decided_at, l.ended_at, l.ended_by,
    l.created_at,
    (SELECT t.id FROM chat_threads t WHERE t.org_id = l.brand_org_id AND t.agency_org_id = l.agency_org_id) AS thread_id,
    CASE WHEN l.status = 'declined' THEN l.decided_at + make_interval(
        days => (SELECT value FROM agency_rules WHERE key = 'approach_cooldown_days')) END AS cooldown_until
FROM brand_agency_links l
JOIN organizations bo ON bo.id = l.brand_org_id JOIN organizations ao ON ao.id = l.agency_org_id
LEFT JOIN org_members bm ON bm.id = l.brand_owner_member_id LEFT JOIN users bu ON bu.id = bm.user_id
LEFT JOIN org_members am ON am.id = l.agency_lead_member_id LEFT JOIN users au ON au.id = am.user_id"""
PROFILE = "o.id, o.name, o.tagline, o.industry, o.description, o.website_url"


class Approach(Input):
    brand_org_id: UUID
    message: Note


class Decision(Input):
    decision: Literal["accept", "decline", "block"]
    owner_member_id: UUID | None = None


class EndLink(Input):
    block: bool = False
    reason: Note | None = None
    step_up_event_id: UUID


class NewPerson(Input):
    member_id: UUID


class ApproachSetting(Input):
    accepts_agency_approaches: bool


def read_link(conn, link_id):
    row = conn.execute(LINK + " WHERE l.id=%s", (link_id,)).fetchone()
    if row is None:
        raise missing()
    return row


def active_member(conn, org_id, member_id):
    row = conn.execute("""
        SELECT m.id, m.user_id, m.home_branch_id, u.full_name FROM org_members m
        JOIN users u ON u.id=m.user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE m.id=%s AND m.org_id=%s AND m.status='active'
        """, (member_id, org_id)).fetchone()
    if row is None:
        raise HTTPException(422, "Choose an active member of the company.")
    return row


# ---------------------------------------------------------------- reserving the brand (R9)
def reserve_link(conn, brand_org_id, agency_org_id, member_id, uid, *, message=None):
    """Create or reopen the link as `requested` with this staffer as the agency's account lead.
    A second staffer is refused by name. A blocked brand looks absent. A declined link waits out the cooldown."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"link:{brand_org_id}:{agency_org_id}",))
    link = conn.execute(LINK + " WHERE l.brand_org_id=%s AND l.agency_org_id=%s",
                        (brand_org_id, agency_org_id)).fetchone()
    if link is None:
        link_id = conn.execute("""
            INSERT INTO brand_agency_links(brand_org_id, agency_org_id, agency_lead_member_id, status, approach_message,
                requested_by_user_id)
            VALUES (%s,%s,%s,'requested',%s,%s) RETURNING id
            """, (brand_org_id, agency_org_id, member_id, message, uid)).fetchone()["id"]
        return read_link(conn, link_id)
    if link["status"] == "blocked":
        raise missing()
    if link["status"] in ("requested", "linked"):
        if link["agency_lead_member_id"] not in (None, member_id):
            raise conflict(f"{link['agency_lead_name']} already holds the relationship with {link['brand_name']}. "
                           "Ask them to take this on, or to hand it over.")
        conn.execute("UPDATE brand_agency_links SET agency_lead_member_id=%s, updated_at=now() WHERE id=%s",
                     (member_id, link["id"]))
    else:
        if link["status"] == "declined" and link["cooldown_until"] is not None:
            until = conn.execute("SELECT %s > now() AS waiting", (link["cooldown_until"],)).fetchone()["waiting"]
            if until:
                raise conflict(f"{link['brand_name']} declined recently. You can approach again on "
                               f"{link['cooldown_until']:%d %b %Y}.")
        conn.execute("""
            UPDATE brand_agency_links SET status='requested', agency_lead_member_id=%s, brand_owner_member_id=NULL,
                decided_at=NULL, decided_by_user_id=NULL, ended_at=NULL, ended_by=NULL, approach_message=NULL,
                requested_by_user_id=%s, updated_at=now() WHERE id=%s
            """, (member_id, uid, link["id"]))
    if message is not None:
        conn.execute("UPDATE brand_agency_links SET approach_message=%s WHERE id=%s", (message, link["id"]))
    return read_link(conn, link["id"])


def sync_participants(conn, link):
    """Thread participants follow the link: the brand's contact and the agency's account lead, nobody else."""
    thread = conn.execute("""
        SELECT id FROM chat_threads WHERE org_id=%s AND agency_org_id=%s
        """, (link["brand_org_id"], link["agency_org_id"])).fetchone()
    if thread is None:
        return None
    wanted = {"brand": (link["brand_owner_member_id"], link["brand_org_id"], link["brand_name"], "contact"),
              "agency": (link["agency_lead_member_id"], link["agency_org_id"], link["agency_name"], "lead")}
    for side, (member_id, org_id, org_name, role) in wanted.items():
        conn.execute("""
            UPDATE chat_participants SET removed_at=now(), is_primary_contact=false
            WHERE thread_id=%s AND side::text=%s AND removed_at IS NULL AND org_member_id IS DISTINCT FROM %s
            """, (thread["id"], side, member_id))
        if member_id is None:
            continue
        conn.execute("""
            INSERT INTO chat_participants(thread_id, user_id, side, org_member_id, label, branch_id, is_primary_contact)
            SELECT %s, m.user_id, %s::party_side, m.id, %s || ', ' || %s || ' ' || u.full_name, m.home_branch_id, true
            FROM org_members m JOIN users u ON u.id=m.user_id
            WHERE m.id=%s AND m.org_id=%s AND m.status='active'
            ON CONFLICT (thread_id, user_id) WHERE removed_at IS NULL DO UPDATE SET is_primary_contact=true
            """, (thread["id"], side, org_name, role, member_id, org_id))
    event(conn, thread["id"], "conversation.updated")
    return thread["id"]


def open_link_thread(conn, link):
    """The brand-agency thread opens when the link becomes linked (brand accepts, opens discussion or awards)."""
    thread = conn.execute("""
        INSERT INTO chat_threads(thread_type, org_id, agency_org_id) VALUES ('brand_agency', %s, %s)
        ON CONFLICT (org_id, agency_org_id) WHERE agency_org_id IS NOT NULL DO UPDATE SET archived_at=NULL
        RETURNING id
        """, (link["brand_org_id"], link["agency_org_id"])).fetchone()["id"]
    conn.execute("""
        INSERT INTO chat_thread_origins(thread_id, origin_type, agency_link_id) VALUES (%s,'agency_link',%s)
        ON CONFLICT (agency_link_id) WHERE agency_link_id IS NOT NULL DO NOTHING
        """, (thread, link["id"]))
    sync_participants(conn, link)
    return thread


def link_up(conn, link_id, owner_member_id, uid):
    """Make a requested link linked: the brand's contact is set and the thread opens."""
    conn.execute("""
        UPDATE brand_agency_links SET status='linked', brand_owner_member_id=%s, decided_by_user_id=%s,
            decided_at=now(), updated_at=now() WHERE id=%s AND status IN ('requested','linked')
        """, (owner_member_id, uid, link_id))
    link = read_link(conn, link_id)
    open_link_thread(conn, link)
    return read_link(conn, link_id)


def agency_link_access(conn, uid, org_id, link_id, key):
    """A link of this agency, for a caller holding `key`. 404 otherwise."""
    require_org(conn, uid, org_id, key, collection=True)
    link = read_link(conn, link_id)
    if link["agency_org_id"] != org_id:
        raise missing()
    return link


def brand_link_access(conn, uid, org_id, link_id, key, **options):
    require_org(conn, uid, org_id, key, collection=True, **options)
    link = read_link(conn, link_id)
    if link["brand_org_id"] != org_id:
        raise missing()
    return link


# ---------------------------------------------------------------- agency side
@router.get("/organizations/{org_id}/brands")
def brand_directory(org_id: UUID, ctx: Context, q: str | None = Query(None, max_length=80),
                    limit: int = Query(40, ge=1, le=100), offset: int = Query(0, ge=0)):
    """Brands that accept agency approaches, plus brands this agency already has a link with. Blocked brands are hidden."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_BRANDS_DIRECTORY_VIEW, collection=True)
    verified_agency(conn, org_id)
    expire_stale(conn)
    rows = conn.execute(f"""
        SELECT {PROFILE}, s.accepts_agency_approaches,
            (SELECT to_jsonb(x) FROM (SELECT l.id, l.status, l.agency_lead_member_id, au.full_name AS lead_name,
                 l.decided_at, l.approach_message IS NOT NULL AS approached, t.id AS thread_id,
                 CASE WHEN l.status='declined' THEN l.decided_at + make_interval(
                     days => (SELECT value FROM agency_rules WHERE key='approach_cooldown_days')) END AS cooldown_until
               FROM brand_agency_links l LEFT JOIN org_members am ON am.id=l.agency_lead_member_id
               LEFT JOIN users au ON au.id=am.user_id
               LEFT JOIN chat_threads t ON t.org_id=l.brand_org_id AND t.agency_org_id=l.agency_org_id
               WHERE l.brand_org_id=o.id AND l.agency_org_id=%(org)s) x) AS link
        FROM organizations o JOIN org_settings s ON s.org_id=o.id
        WHERE o.kind='brand' AND o.status='active' AND o.id<>%(org)s
          AND (s.accepts_agency_approaches OR EXISTS (SELECT 1 FROM brand_agency_links l WHERE l.brand_org_id=o.id
                                                       AND l.agency_org_id=%(org)s AND l.status IN ('requested','linked')))
          AND NOT EXISTS (SELECT 1 FROM brand_agency_links l WHERE l.brand_org_id=o.id AND l.agency_org_id=%(org)s
                           AND l.status='blocked')
          AND (%(q)s::text IS NULL OR o.name ILIKE '%%' || %(q)s || '%%')
        ORDER BY o.name, o.id LIMIT %(limit)s OFFSET %(offset)s
        """, {"org": org_id, "q": q, "limit": limit, "offset": offset}).fetchall()
    return {"brands": rows, "cooldown_days": rule(conn, "approach_cooldown_days")}


@router.get("/organizations/{org_id}/brand-links")
def agency_links(org_id: UUID, ctx: Context, status: str | None = Query(None, pattern=r"^(requested|linked|declined|ended)$")):
    """This agency's relationships with brands, with the chat thread once linked (the agency inbox)."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PITCHES_LIST_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute(LINK + """
        WHERE l.agency_org_id=%s AND l.status<>'blocked' AND (%s::text IS NULL OR l.status=%s)
          AND (l.approach_message IS NOT NULL OR l.status='linked' OR EXISTS (
               SELECT 1 FROM agency_mandates m WHERE m.link_id=l.id AND m.status<>'draft'))
        ORDER BY l.updated_at DESC, l.id
        """, (org_id, status, status)).fetchall()
    return {"links": rows}


@router.post("/organizations/{org_id}/approaches", status_code=201)
def approach_brand(org_id: UUID, data: Approach, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_BRANDS_APPROACH_SEND, collection=True)
    verified_agency(conn, org_id)
    member = membership(conn, uid, org_id)
    brand = conn.execute("""
        SELECT o.id, s.accepts_agency_approaches FROM organizations o JOIN org_settings s ON s.org_id=o.id
        WHERE o.id=%s AND o.kind='brand' AND o.status='active'
        """, (data.brand_org_id,)).fetchone()
    if brand is None:
        raise missing()
    existing = conn.execute("""
        SELECT l.status, l.approach_message, l.agency_lead_member_id, u.full_name AS lead_name
        FROM brand_agency_links l LEFT JOIN org_members am ON am.id=l.agency_lead_member_id
        LEFT JOIN users u ON u.id=am.user_id WHERE l.brand_org_id=%s AND l.agency_org_id=%s
        """, (data.brand_org_id, org_id)).fetchone()
    if existing is not None and existing["status"] == "blocked":
        raise missing()
    if not brand["accepts_agency_approaches"]:
        raise conflict("This brand does not accept agency approaches right now.")
    if existing is not None and existing["status"] in ("requested", "linked") \
            and existing["agency_lead_member_id"] not in (None, member["id"]):
        raise conflict(f"{existing['lead_name']} already holds the relationship with this brand. "
                       "Ask them to take this on, or to hand it over.")
    if existing is not None and existing["status"] == "linked":
        raise conflict("You already work with this brand.")
    if existing is not None and existing["status"] == "requested" and existing["approach_message"]:
        raise conflict("Your approach is waiting for the brand. Withdraw it first to send a new one.")
    link = reserve_link(conn, data.brand_org_id, org_id, member["id"], uid, message=data.message)
    notify(conn, holders(conn, data.brand_org_id, k.ORG_AGENCIES_REQUESTS_DECIDE), "agency.approach_received",
           f"{link['agency_name']} wants to work with you", body=data.message, org_id=data.brand_org_id,
           entity_type="brand_agency_link", entity_id=link["id"], deep_link="/brand/agencies?tab=requests",
           reason="agency_requests")
    audit(conn, uid, "agency_link.approached", "brand_agency_link", link["id"], org_id=org_id,
          metadata={"brand_org_id": str(data.brand_org_id)})
    return link


@router.post("/organizations/{org_id}/approaches/{link_id}/withdraw")
def withdraw_approach(org_id: UUID, link_id: UUID, ctx: Context):
    conn, uid = ctx
    link = agency_link_access(conn, uid, org_id, link_id, k.ORG_BRANDS_APPROACH_WITHDRAW)
    if link["status"] != "requested" or not link["approach_message"]:
        raise conflict("This approach was already answered or withdrawn.")
    has_other = conn.execute("""
        SELECT 1 FROM agency_mandates WHERE link_id=%s AND status IN ('draft','submitted','active')
        UNION ALL SELECT 1 FROM agency_brief_invites WHERE link_id=%s AND status='invited' LIMIT 1
        """, (link_id, link_id)).fetchone()
    if has_other:
        conn.execute("UPDATE brand_agency_links SET approach_message=NULL, updated_at=now() WHERE id=%s", (link_id,))
    else:
        conn.execute("UPDATE brand_agency_links SET status='ended', ended_at=now(), ended_by='agency', updated_at=now() "
                     "WHERE id=%s AND status='requested'", (link_id,))
    audit(conn, uid, "agency_link.approach_withdrawn", "brand_agency_link", link_id, org_id=org_id)
    return read_link(conn, link_id)


@router.put("/organizations/{org_id}/brand-links/{link_id}/lead")
def change_lead(org_id: UUID, link_id: UUID, data: NewPerson, ctx: Context):
    """Change the agency's account lead for a brand. Pitches go through the lead (R9)."""
    conn, uid = ctx
    link = agency_link_access(conn, uid, org_id, link_id, k.ORG_BRANDS_LEAD_CHANGE)
    if link["status"] not in ("requested", "linked"):
        raise conflict("This relationship is not active.")
    member = active_member(conn, org_id, data.member_id)
    if org_grant(conn, member["user_id"], org_id, k.ORG_BRANDS_APPROACH_SEND, collection=True) is None:
        raise HTTPException(422, f"{member['full_name']} cannot hold brand relationships.")
    conn.execute("UPDATE brand_agency_links SET agency_lead_member_id=%s, updated_at=now() WHERE id=%s",
                 (member["id"], link_id))
    conn.execute("""
        UPDATE reassignment_queue SET status='assigned', assigned_to_member_id=%s, resolved_at=now()
        WHERE org_id=%s AND subject_type='agency_link' AND subject_id=%s AND status='queued'
        """, (member["id"], org_id, link_id))
    link = read_link(conn, link_id)
    sync_participants(conn, link)
    audit(conn, uid, "agency_link.lead_changed", "brand_agency_link", link_id, org_id=org_id,
          metadata={"member_id": str(member["id"])})
    return link


# ---------------------------------------------------------------- brand side
@router.get("/organizations/{org_id}/agencies")
def agency_directory(org_id: UUID, ctx: Context, q: str | None = Query(None, max_length=80),
                     limit: int = Query(40, ge=1, le=100), offset: int = Query(0, ge=0)):
    """Verified agencies, with the state of the relationship."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_DIRECTORY_VIEW, collection=True)
    rows = conn.execute(f"""
        SELECT {PROFILE},
            (SELECT to_jsonb(x) FROM (SELECT l.id, l.status, l.decided_at, t.id AS thread_id
               FROM brand_agency_links l LEFT JOIN chat_threads t ON t.org_id=l.brand_org_id AND t.agency_org_id=l.agency_org_id
               WHERE l.brand_org_id=%(org)s AND l.agency_org_id=o.id) x) AS link,
            (SELECT count(*) FROM agency_representations r WHERE r.agency_org_id=o.id AND r.status='active') AS creators
        FROM organizations o
        WHERE o.kind='agency' AND o.status='active' AND o.verification_status='verified'
          AND (%(q)s::text IS NULL OR o.name ILIKE '%%' || %(q)s || '%%')
        ORDER BY o.name, o.id LIMIT %(limit)s OFFSET %(offset)s
        """, {"org": org_id, "q": q, "limit": limit, "offset": offset}).fetchall()
    return {"agencies": rows}


@router.get("/organizations/{org_id}/agency-links")
def brand_links(org_id: UUID, ctx: Context, status: str | None = Query(None, pattern=r"^(requested|linked|declined|ended|blocked)$")):
    """Agency relationships of this brand. `requested` with an approach message are incoming approaches."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_DIRECTORY_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute(LINK + """
        WHERE l.brand_org_id=%s AND (%s::text IS NULL OR l.status=%s)
          AND (l.approach_message IS NOT NULL OR l.status IN ('linked','blocked') OR EXISTS (
               SELECT 1 FROM agency_mandates m WHERE m.link_id=l.id AND m.status<>'draft')
               OR EXISTS (SELECT 1 FROM agency_brief_invites i WHERE i.link_id=l.id))
        ORDER BY (l.status='requested') DESC, l.updated_at DESC, l.id
        """, (org_id, status, status)).fetchall()
    return {"links": rows}


@router.get("/organizations/{org_id}/agency-requests")
def incoming_approaches(org_id: UUID, ctx: Context):
    """Approaches waiting for a decision."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_REQUESTS_DECIDE, collection=True)
    return {"requests": conn.execute(LINK + """
        WHERE l.brand_org_id=%s AND l.status='requested' AND l.approach_message IS NOT NULL
        ORDER BY l.updated_at, l.id
        """, (org_id,)).fetchall()}


@router.post("/organizations/{org_id}/agency-requests/{link_id}/decision")
def decide_approach(org_id: UUID, link_id: UUID, data: Decision, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_REQUESTS_DECIDE, collection=True)
    member = membership(conn, uid, org_id)
    row = conn.execute("SELECT id FROM brand_agency_links WHERE id=%s AND brand_org_id=%s FOR UPDATE",
                       (link_id, org_id)).fetchone()
    if row is None:
        raise missing()
    link = read_link(conn, link_id)
    if link["status"] != "requested" or not link["approach_message"]:
        raise conflict("This approach was already answered or withdrawn.")
    agency_users = holders(conn, link["agency_org_id"], k.ORG_PITCHES_LIST_VIEW)
    if link["agency_lead_member_id"]:
        agency_users.append(conn.execute("SELECT user_id FROM org_members WHERE id=%s",
                                         (link["agency_lead_member_id"],)).fetchone()["user_id"])
    if data.decision == "accept":
        owner = active_member(conn, org_id, data.owner_member_id or member["id"])
        link = link_up(conn, link_id, owner["id"], uid)
        notify(conn, agency_users, "agency.approach_accepted", f"{link['brand_name']} accepted your approach",
               body="You can talk in the Brands inbox.", org_id=link["agency_org_id"], entity_type="brand_agency_link",
               entity_id=link_id, deep_link="/agency/inbox", reason="agency_requests")
    else:
        status = "declined" if data.decision == "decline" else "blocked"
        has_other = status == "declined" and conn.execute("""
            SELECT 1 FROM agency_mandates WHERE link_id=%s AND status IN ('draft','submitted','active')
            UNION ALL SELECT 1 FROM agency_brief_invites WHERE link_id=%s AND status='invited' LIMIT 1
            """, (link_id, link_id)).fetchone()
        if has_other:
            # Keep the link requested so open pitches and brief invites are not stranded on a declined link.
            conn.execute("""
                UPDATE brand_agency_links SET approach_message=NULL, decided_by_user_id=%s, decided_at=now(),
                    updated_at=now() WHERE id=%s
                """, (uid, link_id))
        else:
            conn.execute("""
                UPDATE brand_agency_links SET status=%s, decided_by_user_id=%s, decided_at=now(), updated_at=now()
                WHERE id=%s
                """, (status, uid, link_id))
        if status == "declined":
            notify(conn, agency_users, "agency.approach_declined", f"{link['brand_name']} declined your approach",
                   body=f"You can approach again after {rule(conn, 'approach_cooldown_days')} days.",
                   org_id=link["agency_org_id"], entity_type="brand_agency_link", entity_id=link_id,
                   deep_link="/agency/brands", reason="agency_requests")
        link = read_link(conn, link_id)
    audit(conn, uid, f"agency_link.{data.decision}", "brand_agency_link", link_id, org_id=org_id,
          metadata={"agency_org_id": str(link["agency_org_id"])})
    return link


@router.post("/organizations/{org_id}/agency-links/{link_id}/end")
def end_link(org_id: UUID, link_id: UUID, data: EndLink, ctx: Context):
    """End or block a relationship. Live mandates end with it (a database trigger); signed deals continue."""
    conn, uid = ctx
    brand_link_access(conn, uid, org_id, link_id, k.ORG_AGENCIES_LINK_END, step_up=True)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    conn.execute("SELECT id FROM brand_agency_links WHERE id=%s FOR UPDATE", (link_id,))
    link = read_link(conn, link_id)
    if link["status"] not in ("requested", "linked") and not (data.block and link["status"] in ("declined", "ended")):
        raise conflict("This relationship has already ended.")
    status = "blocked" if data.block else "ended"
    conn.execute("""
        UPDATE brand_agency_links SET status=%s, ended_at=now(), ended_by='brand', updated_at=now() WHERE id=%s
        """, (status, link_id))
    users = holders(conn, link["agency_org_id"], k.ORG_PITCHES_LIST_VIEW)
    notify(conn, users, "agency.link_ended", f"{link['brand_name']} ended the relationship",
           body=data.reason or "Open mandates are closed. Signed deals continue between the brand and the creator.",
           org_id=link["agency_org_id"], entity_type="brand_agency_link", entity_id=link_id,
           deep_link="/agency/campaigns", reason="agency_requests")
    audit(conn, uid, "agency_link.blocked" if data.block else "agency_link.ended", "brand_agency_link", link_id,
          org_id=org_id, metadata={"reason": data.reason, "agency_org_id": str(link["agency_org_id"])})
    return read_link(conn, link_id)


@router.put("/organizations/{org_id}/agency-links/{link_id}/owner")
def change_brand_owner(org_id: UUID, link_id: UUID, data: NewPerson, ctx: Context):
    """Change the brand's person for an agency relationship."""
    conn, uid = ctx
    link = brand_link_access(conn, uid, org_id, link_id, k.ORG_AGENCIES_LEAD_CHANGE)
    if link["status"] != "linked":
        raise conflict("Only a linked relationship has a contact.")
    member = active_member(conn, org_id, data.member_id)
    if org_grant(conn, member["user_id"], org_id, k.ORG_AGENCIES_PITCHES_VIEW, collection=True) is None:
        raise HTTPException(422, f"{member['full_name']} cannot work with agencies.")
    conn.execute("UPDATE brand_agency_links SET brand_owner_member_id=%s, updated_at=now() WHERE id=%s",
                 (member["id"], link_id))
    conn.execute("""
        UPDATE reassignment_queue SET status='assigned', assigned_to_member_id=%s, resolved_at=now()
        WHERE org_id=%s AND subject_type='brand_agency_link' AND subject_id=%s AND status='queued'
        """, (member["id"], org_id, link_id))
    link = read_link(conn, link_id)
    sync_participants(conn, link)
    audit(conn, uid, "agency_link.owner_changed", "brand_agency_link", link_id, org_id=org_id,
          metadata={"member_id": str(member["id"])})
    return link


@router.get("/organizations/{org_id}/agency-settings")
def agency_settings(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_DIRECTORY_VIEW, collection=True)
    row = conn.execute("SELECT accepts_agency_approaches FROM org_settings WHERE org_id=%s", (org_id,)).fetchone()
    return {**row, "can_edit": org_grant(conn, uid, org_id, k.ORG_AGENCIES_REQUESTS_DECIDE, collection=True) is not None}


@router.put("/organizations/{org_id}/agency-settings")
def set_agency_settings(org_id: UUID, data: ApproachSetting, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AGENCIES_REQUESTS_DECIDE, collection=True)
    conn.execute("UPDATE org_settings SET accepts_agency_approaches=%s WHERE org_id=%s",
                 (data.accepts_agency_approaches, org_id))
    audit(conn, uid, "settings.agency_approaches_changed", "organization", org_id, org_id=org_id,
          metadata={"accepts_agency_approaches": data.accepts_agency_approaches})
    return {"accepts_agency_approaches": data.accepts_agency_approaches, "can_edit": True}


