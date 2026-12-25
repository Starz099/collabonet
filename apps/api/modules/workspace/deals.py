from uuid import UUID

from fastapi import APIRouter, Query
from psycopg import sql

from .access import Context, brand_grant, conflict, creator_grant, missing, require_brand, require_creator
from .outreach import lock_pair
from .schemas import Input, Name

router = APIRouter(prefix="/api/v1", tags=["deals"])
DEAL = """SELECT d.id,d.deal_number,d.org_id,d.branch_id,d.creator_id,d.thread_id,d.title,d.source,
    d.source_invitation_id,d.status,d.funding_status,d.owner_member_id,d.backup_owner_member_id,
    d.currency,d.current_version_id,d.signed_version_id,d.created_at,d.updated_at,
    o.base_currency
    FROM deals d JOIN organizations o ON o.id=d.org_id AND o.status='active'
    JOIN creators c ON c.id=d.creator_id AND c.status='active'
    JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL"""


class DealInput(Input):
    invitation_id: UUID
    title: Name | None = None


def brand_deal_grant(conn, uid, deal, key="brand.deals.view", **options):
    return brand_grant(conn, uid, deal["org_id"], key, branch=deal["branch_id"],
                       owners=(deal["owner_member_id"], deal["backup_owner_member_id"]), **options)


def deal_access(conn, uid, deal, creator_permission="creator.calendar.view"):
    brand = brand_deal_grant(conn, uid, deal, conditions=("own_deals", "view_only"))
    if brand:
        return "brand", brand
    creator = creator_grant(conn, uid, deal["creator_id"], creator_permission, deal_id=deal["id"])
    if creator:
        return "creator", creator
    raise missing()


def load_deal(conn, deal_id, *, lock=False):
    query = DEAL + " WHERE d.id=%s"
    row = conn.execute(query + (" FOR UPDATE OF d" if lock else ""), (deal_id,)).fetchone()
    if row is None:
        raise missing()
    return row


def deal_summary(deal):
    return {k: v for k, v in deal.items() if k != "base_currency"}


@router.get("/deals/{deal_id}")
def get_deal(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    deal_access(conn, uid, deal)
    return deal_summary(deal)


@router.get("/organizations/{org_id}/deals")
def organization_deals(org_id: UUID, ctx: Context, limit: int = Query(30, ge=1, le=100),
                       offset: int = Query(0, ge=0)):
    conn, uid = ctx
    member = conn.execute("SELECT id FROM org_members WHERE org_id=%s AND user_id=%s AND status='active'",
                          (org_id, uid)).fetchone()
    if not member:
        raise missing()
    require_brand(conn, uid, org_id, "brand.deals.view", collection=True, owners=(member["id"],),
                  conditions=("own_deals", "view_only"))
    visible = []
    # Inspect candidates in stable order and stop as soon as the visible page is full.
    with conn.cursor(name="workspace_deals") as cursor:
        cursor.execute(DEAL + " WHERE d.org_id=%s ORDER BY d.created_at DESC,d.id", (org_id,))
        for row in cursor:
            if not brand_deal_grant(conn, uid, row, conditions=("own_deals", "view_only")):
                continue
            if offset:
                offset -= 1
                continue
            visible.append(deal_summary(row))
            if len(visible) == limit:
                break
    return {"deals": visible}


@router.get("/creators/{creator_id}/deals")
def creator_deals(creator_id: UUID, ctx: Context, limit: int = Query(30, ge=1, le=100),
                  offset: int = Query(0, ge=0)):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, "creator.calendar.view")
    rows = conn.execute(DEAL + """
        WHERE d.creator_id=%s ORDER BY d.created_at DESC,d.id LIMIT %s OFFSET %s
        """, (creator_id, limit, offset)).fetchall()
    return {"deals": [deal_summary(row) for row in rows
                      if creator_grant(conn, uid, creator_id, "creator.calendar.view", deal_id=row["id"])]}


@router.post("/organizations/{org_id}/deals", status_code=201)
def create_deal(org_id: UUID, data: DealInput, ctx: Context):
    conn, uid = ctx
    invitation = conn.execute("""
        SELECT i.id,i.creator_id,i.brief_id,i.event_id,i.target,t.thread_id,oc.owner_member_id,
               coalesce(b.branch_id,e.branch_id) AS branch_id,coalesce(b.title,e.title) AS title,
               o.base_currency,c.owner_user_id
        FROM invitations i JOIN outreach_claims oc ON oc.id=i.claim_id
        JOIN chat_thread_origins t ON t.invitation_id=i.id
        LEFT JOIN briefs b ON b.id=i.brief_id LEFT JOIN events e ON e.id=i.event_id
        JOIN organizations o ON o.id=i.org_id AND o.status='active'
        JOIN creators c ON c.id=i.creator_id AND c.status='active'
        WHERE i.org_id=%s AND i.id=%s AND i.status='accepted'
        """, (org_id, data.invitation_id)).fetchone()
    if invitation is None:
        raise missing()
    grant = require_brand(conn, uid, org_id, "brand.contracts.draft_send", branch=invitation["branch_id"],
                          owners=(invitation["owner_member_id"],),
                          conditions=("up_to_approval_limit_else_internal_approval",), limit="approval")
    lock_pair(conn, org_id, invitation["creator_id"])
    existing = conn.execute("""
        SELECT id,source_invitation_id FROM deals WHERE org_id=%s AND creator_id=%s
        AND status<>'cancelled' AND ((%s::uuid IS NOT NULL AND source_brief_id=%s)
                                  OR (%s::uuid IS NOT NULL AND source_event_id=%s))
        """, (org_id, invitation["creator_id"], invitation["brief_id"], invitation["brief_id"],
              invitation["event_id"], invitation["event_id"])).fetchone()
    if existing:
        if existing["source_invitation_id"] != data.invitation_id:
            raise conflict("This campaign already has a deal for the creator")
        deal = load_deal(conn, existing["id"])
        deal_access(conn, uid, deal)
        return deal_summary(deal)
    owner = conn.execute("""
        SELECT m.id,m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (invitation["owner_member_id"],)).fetchone()
    if owner is None:
        raise conflict("The relationship needs an active owner before creating a deal")
    deal_id = conn.execute("""
        INSERT INTO deals(org_id,branch_id,creator_id,thread_id,title,source,source_brief_id,source_event_id,
                          source_invitation_id,owner_member_id,currency,created_by_user_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, invitation["branch_id"], invitation["creator_id"], invitation["thread_id"],
              data.title or invitation["title"], invitation["target"], invitation["brief_id"],
              invitation["event_id"], invitation["id"], owner["id"], invitation["base_currency"], uid)).fetchone()["id"]
    conn.execute("""
        INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id,added_by_user_id)
        VALUES (%s,%s,'brand','owner',%s,%s),(%s,%s,'creator','creator',NULL,%s)
        """, (deal_id, owner["user_id"], owner["id"], uid, deal_id, invitation["owner_user_id"], uid))
    return deal_summary(load_deal(conn, deal_id))
