from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import model_validator

from modules.rbac import keys as k

from .access import Context, conflict, creator_grant, missing, org_grant, require_creator, require_org
from .agency import agency_source
from .contract_access import CONFIDENTIAL, can_view_confidential_contract
from .outreach import lock_pair
from .schemas import Input, Name

router = APIRouter(prefix="/api/v1", tags=["deals"])
DEAL = f"""SELECT d.id,d.deal_number,d.org_id,d.branch_id,d.creator_id,d.thread_id,d.title,d.source,
    d.source_invitation_id,d.status,d.funding_status,d.owner_member_id,d.backup_owner_member_id,
    d.currency,d.current_version_id,d.signed_version_id,d.source_mandate_id,d.created_at,d.updated_at,
    o.base_currency,{CONFIDENTIAL} AS contract_confidential
    FROM deals d JOIN organizations o ON o.id=d.org_id AND o.status='active'
    JOIN creators c ON c.id=d.creator_id AND c.status='active'
    JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL"""


class DealInput(Input):
    """A deal starts from exactly one accepted engagement: an invitation, an application or a walk-in spot."""
    invitation_id: UUID | None = None
    application_id: UUID | None = None
    registration_id: UUID | None = None
    title: Name | None = None

    @model_validator(mode="after")
    def one_origin(self):
        if sum(x is not None for x in (self.invitation_id, self.application_id, self.registration_id)) != 1:
            raise ValueError("Give exactly one of invitation_id, application_id or registration_id")
        return self


ORIGIN_COMMON = """coalesce(b.branch_id,e.branch_id) AS branch_id,coalesce(b.title,e.title) AS title,
               o.base_currency,c.owner_user_id"""
ORIGIN_JOINS = """JOIN organizations o ON o.id=x.org_id AND o.status='active'
        JOIN creators c ON c.id=x.creator_id AND c.status='active'"""


def deal_origin(conn, org_id, data):
    if data.invitation_id:
        return conn.execute(f"""
            SELECT x.id,x.creator_id,x.brief_id,x.event_id,x.target::text AS target,t.thread_id,oc.owner_member_id,
                   {ORIGIN_COMMON},'source_invitation_id' AS origin_column
            FROM invitations x JOIN outreach_claims oc ON oc.id=x.claim_id
            JOIN chat_thread_origins t ON t.invitation_id=x.id
            LEFT JOIN briefs b ON b.id=x.brief_id LEFT JOIN events e ON e.id=x.event_id {ORIGIN_JOINS}
            WHERE x.org_id=%s AND x.id=%s AND x.status='accepted'
            """, (org_id, data.invitation_id)).fetchone()
    if data.application_id:
        return conn.execute(f"""
            SELECT x.id,x.creator_id,x.brief_id,NULL::uuid AS event_id,'brief' AS target,t.thread_id,
                   b.owner_member_id,{ORIGIN_COMMON},'source_application_id' AS origin_column
            FROM applications x JOIN briefs b ON b.id=x.brief_id LEFT JOIN events e ON false
            JOIN chat_thread_origins t ON t.application_id=x.id {ORIGIN_JOINS}
            WHERE x.org_id=%s AND x.id=%s AND x.status='accepted'
            """, (org_id, data.application_id)).fetchone()
    return conn.execute(f"""
        SELECT x.id,x.creator_id,NULL::uuid AS brief_id,x.event_id,'event' AS target,t.thread_id,
               e.owner_member_id,{ORIGIN_COMMON},'source_registration_id' AS origin_column
        FROM event_registrations x JOIN events e ON e.id=x.event_id LEFT JOIN briefs b ON false
        JOIN chat_thread_origins t ON t.registration_id=x.id {ORIGIN_JOINS}
        WHERE x.org_id=%s AND x.id=%s AND x.status IN ('confirmed','attended')
        """, (org_id, data.registration_id)).fetchone()


def org_deal_grant(conn, uid, deal, key=k.ORG_DEALS_OVERVIEW_VIEW, **options):
    return org_grant(conn, uid, deal["org_id"], key, branch=deal["branch_id"],
                       owners=(deal["owner_member_id"], deal["backup_owner_member_id"]), **options)


def deal_access(conn, uid, deal, creator_permission=k.CREATOR_DEALS_OVERVIEW_VIEW, org_permission=k.ORG_DEALS_OVERVIEW_VIEW):
    brand = org_deal_grant(conn, uid, deal, org_permission, conditions=("own_deals", "view_only"))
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


def restriction(conn, uid, deal, party):
    """contract_restricted: a brand-side caller who may not open this deal's confidential contract details."""
    return {"contract_restricted": party == "brand" and deal["contract_confidential"]
            and not can_view_confidential_contract(conn, uid, deal)}


BRAND_ONLY_FIELDS = ("owner_member_id", "backup_owner_member_id", "approval_request_id")


def deal_summary(deal, party="brand"):
    """The deal row. A creator-side caller does not get the brand's internal member and approval ids."""
    hidden = ("base_currency", *BRAND_ONLY_FIELDS) if party == "creator" else ("base_currency",)
    return {k: v for k, v in deal.items() if k not in hidden}


@router.get("/deals/{deal_id}")
def get_deal(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, _ = deal_access(conn, uid, deal)
    source = agency_source(conn, deal)
    return {**deal_summary(deal, party), **restriction(conn, uid, deal, party), "agency_source": source,
            "agency_conflict": source["conflict_banner"] if source and party == "creator" and source["conflict"] else None}


@router.get("/organizations/{org_id}/deals")
def organization_deals(org_id: UUID, ctx: Context, limit: int = Query(30, ge=1, le=100),
                       offset: int = Query(0, ge=0)):
    conn, uid = ctx
    member = conn.execute("SELECT id FROM org_members WHERE org_id=%s AND user_id=%s AND status='active'",
                          (org_id, uid)).fetchone()
    if not member:
        raise missing()
    require_org(conn, uid, org_id, k.ORG_DEALS_LIST_VIEW, collection=True, owners=(member["id"],),
                conditions=("own_deals", "view_only"))
    visible = []
    # Inspect candidates in stable order and stop as soon as the visible page is full.
    with conn.cursor(name="workspace_deals") as cursor:
        cursor.execute(DEAL + " WHERE d.org_id=%s ORDER BY d.created_at DESC,d.id", (org_id,))
        for row in cursor:
            if not org_deal_grant(conn, uid, row, k.ORG_DEALS_LIST_VIEW, conditions=("own_deals", "view_only")):
                continue
            if offset:
                offset -= 1
                continue
            visible.append({**deal_summary(row), **restriction(conn, uid, row, "brand")})
            if len(visible) == limit:
                break
    return {"deals": visible}


@router.get("/creators/{creator_id}/deals")
def creator_deals(creator_id: UUID, ctx: Context, limit: int = Query(30, ge=1, le=100),
                  offset: int = Query(0, ge=0)):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_DEALS_LIST_VIEW)
    rows = conn.execute(DEAL + """
        WHERE d.creator_id=%s ORDER BY d.created_at DESC,d.id LIMIT %s OFFSET %s
        """, (creator_id, limit, offset)).fetchall()
    return {"deals": [deal_summary(row, "creator") for row in rows
                      if creator_grant(conn, uid, creator_id, k.CREATOR_DEALS_LIST_VIEW, deal_id=row["id"])]}


@router.post("/organizations/{org_id}/deals", status_code=201)
def create_deal(org_id: UUID, data: DealInput, ctx: Context):
    conn, uid = ctx
    invitation = deal_origin(conn, org_id, data)
    if invitation is None:
        raise missing()
    origin_id = invitation["id"]
    require_org(conn, uid, org_id, k.ORG_DEALS_DEAL_CREATE, branch=invitation["branch_id"],
                owners=(invitation["owner_member_id"],),
                conditions=("up_to_approval_limit_else_internal_approval", "within_approval_limit"), limit="approval")
    lock_pair(conn, org_id, invitation["creator_id"])
    existing = conn.execute("""
        SELECT id,source_invitation_id,source_application_id,source_registration_id FROM deals
        WHERE org_id=%s AND creator_id=%s
        AND status<>'cancelled' AND ((%s::uuid IS NOT NULL AND source_brief_id=%s)
                                  OR (%s::uuid IS NOT NULL AND source_event_id=%s))
        """, (org_id, invitation["creator_id"], invitation["brief_id"], invitation["brief_id"],
              invitation["event_id"], invitation["event_id"])).fetchone()
    if existing:
        if existing[invitation["origin_column"]] != origin_id:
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
    origins = {column: (origin_id if invitation["origin_column"] == column else None)
               for column in ("source_invitation_id", "source_application_id", "source_registration_id")}
    deal_id = conn.execute("""
        INSERT INTO deals(org_id,branch_id,creator_id,thread_id,title,source,source_brief_id,source_event_id,
                          source_invitation_id,source_application_id,source_registration_id,owner_member_id,
                          currency,created_by_user_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, invitation["branch_id"], invitation["creator_id"], invitation["thread_id"],
              data.title or invitation["title"], invitation["target"], invitation["brief_id"],
              invitation["event_id"], origins["source_invitation_id"], origins["source_application_id"],
              origins["source_registration_id"], owner["id"], invitation["base_currency"], uid)).fetchone()["id"]
    conn.execute("""
        INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id,added_by_user_id)
        VALUES (%s,%s,'brand','owner',%s,%s),(%s,%s,'creator','creator',NULL,%s)
        """, (deal_id, owner["user_id"], owner["id"], uid, deal_id, invitation["owner_user_id"], uid))
    return deal_summary(load_deal(conn, deal_id))

