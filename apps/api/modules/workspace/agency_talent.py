"""Agency talent (collabonet-flow-v3 section 15): find creators open to agencies, propose a staffer, withdraw, the talent
list, swap a staffer and end a representation. The creator's side of the same flow is in agency_creator.py.
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field

from modules.notify import holders, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_creator, require_org
from .agency import branch_filter, expire_stale, rule, verified_agency
from .common import audit, consume_step_up, membership
from .schemas import Input, Note
from . import directory_search

router = APIRouter(prefix="/api/v1", tags=["agency talent"])

REP = """
SELECT r.id, r.agency_org_id, o.name AS agency_name, o.tagline AS agency_tagline, o.description AS agency_description,
    o.website_url AS agency_website, o.slug::text AS agency_slug, r.creator_id, c.display_name AS creator_name,
    c.handle::text AS creator_handle, c.headline AS creator_headline, r.status, r.message, r.suggested_role_key,
    r.expires_at, r.created_at, r.decided_at, r.ended_at, r.ended_by, r.end_reason,
    COALESCE(r.staffer_member_id, r.proposed_member_id) AS staffer_member_id, su.full_name AS staffer_name,
    sm.job_title AS staffer_title, sm.home_branch_id AS staffer_branch_id, r.manager_id,
    (cm.id IS NOT NULL AND cm.status='active' AND cm.revoked_at IS NULL) AS staffer_active,
    cr.name AS role, cm.ask_me_first, cm.delegated_signing_enabled,
    (SELECT jsonb_build_object('id', s.id, 'staffer_member_id', s.proposed_member_id, 'staffer_name', pu.full_name,
                               'message', s.message, 'expires_at', s.expires_at)
       FROM agency_representation_swaps s JOIN org_members pm ON pm.id=s.proposed_member_id
       JOIN users pu ON pu.id=pm.user_id
      WHERE s.representation_id=r.id AND s.status='pending') AS pending_swap
FROM agency_representations r
JOIN organizations o ON o.id=r.agency_org_id
JOIN creators c ON c.id=r.creator_id
JOIN org_members sm ON sm.id=COALESCE(r.staffer_member_id, r.proposed_member_id)
JOIN users su ON su.id=sm.user_id
LEFT JOIN creator_managers cm ON cm.id=r.manager_id
LEFT JOIN creator_roles cr ON cr.id=cm.role_id"""
BRANCHES = "(%(branches)s::uuid[] IS NULL OR sm.home_branch_id=ANY(%(branches)s))"


class RequestInput(Input):
    creator_id: UUID
    staffer_member_id: UUID
    message: Note | None = None
    suggested_role_key: str | None = Field(default=None, min_length=1, max_length=60, pattern=r"^[a-z0-9-]+$")


class SwapInput(Input):
    staffer_member_id: UUID
    message: Note | None = None


class EndInput(Input):
    reason: Note | None = None
    step_up_event_id: UUID | None = None


# ---------------------------------------------------------------- shared checks
def eligible_staffer(conn, org_id, member_id):
    """The active member, if they may be proposed as a creator's manager (org.talent.manager.eligible)."""
    member = conn.execute("""
        SELECT m.id, m.user_id, m.job_title, m.home_branch_id, u.full_name FROM org_members m
        JOIN users u ON u.id=m.user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE m.id=%s AND m.org_id=%s AND m.status='active'
        """, (member_id, org_id)).fetchone()
    if member is None:
        raise HTTPException(422, "Choose an active member of your agency.")
    if org_grant(conn, member["user_id"], org_id, k.ORG_TALENT_MANAGER_ELIGIBLE, owners=(member_id,),
                 branch=member["home_branch_id"]) is None:
        raise HTTPException(422, f"{member['full_name']} is not allowed to be proposed as a creator's manager.")
    return member


def representation(conn, rep_id):
    row = conn.execute(REP + " WHERE r.id=%(id)s", {"id": rep_id}).fetchone()
    if row is None:
        raise missing()
    return row


def agency_rep(conn, org_id, rep_id):
    """A representation of this agency, or 404."""
    row = conn.execute(REP + " WHERE r.id=%s AND r.agency_org_id=%s", (rep_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


def tell_agency(conn, org_id, kind, title, body, rep_id, *, extra_users=()):
    """Tell the people who follow requests, plus the named users."""
    users = holders(conn, org_id, k.ORG_TALENT_REQUESTS_VIEW)
    notify(conn, [*users, *extra_users], kind, title, body=body, org_id=org_id,
           entity_type="agency_representation", entity_id=rep_id, deep_link="/agency/talent/requests",
           reason="talent_requests")


def tell_creator(conn, creator_id, kind, title, body, rep_id, link="/creator/agency"):
    owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (creator_id,)).fetchone()["owner_user_id"]
    notify(conn, [owner], kind, title, body=body, creator_id=creator_id, entity_type="agency_representation",
           entity_id=rep_id, deep_link=link, reason="agency")


# ---------------------------------------------------------------- find creators
# ---------------------------------------------------------------- find creators
TALENT_SCOPE = """ AND c.open_to_agencies
    AND NOT EXISTS (SELECT 1 FROM agency_representations x WHERE x.creator_id=c.id AND x.status='active')"""


@router.get("/organizations/{org_id}/talent/creators/options")
def creator_search_options(org_id: UUID, ctx: Context):
    """The Discover creator filters for Find Creators."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_CREATORS_SEARCH, collection=True)
    verified_agency(conn, org_id)
    return directory_search.options(conn, scope=TALENT_SCOPE, scope_params={})


@router.get("/organizations/{org_id}/talent/creators")
def find_creators(org_id: UUID, request: Request, ctx: Context):
    """Creators who switched on "open to agencies" and have no agency yet, with Discover filters.

    With no parameters the response still has the same creators and `cooldown_days`; filtered requests also return
    total, next_offset, option counts, blocker and match details.
    """
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_CREATORS_SEARCH, collection=True)
    verified_agency(conn, org_id)
    expire_stale(conn)
    cooldown = rule(conn, "decline_cooldown_days")
    query = directory_search.parse(request)
    filters, sort = directory_search.checked(query, query.sort)
    limit = min(query.limit if "limit" in request.query_params else 24, 60)
    found = directory_search.run(conn, directory_search.viewer(uid, org_id), filters, scope=TALENT_SCOPE,
                                 scope_params={}, sort=sort, limit=limit, offset=query.offset)
    cards = found.pop("creators")
    extra = {r["id"]: r for r in conn.execute("""
        SELECT c.id,
            EXISTS (SELECT 1 FROM agency_representations x WHERE x.creator_id=c.id AND x.agency_org_id=%(org)s
                    AND x.status='pending') AS request_pending,
            (SELECT max(x.decided_at) + make_interval(days => %(cooldown)s) FROM agency_representations x
              WHERE x.creator_id=c.id AND x.agency_org_id=%(org)s AND x.status='declined'
                AND x.decided_at > now() - make_interval(days => %(cooldown)s)) AS cooldown_until
        FROM creators c WHERE c.id=ANY(%(ids)s::uuid[])
        """, {"org": org_id, "cooldown": cooldown, "ids": [c["id"] for c in cards]}).fetchall()} if cards else {}
    for card in cards:
        card.update(extra.get(card["id"], {"request_pending": False, "cooldown_until": None}))
    return {**found, "creators": cards, "cooldown_days": cooldown}


@router.get("/organizations/{org_id}/talent/staffers")
def staffers(org_id: UUID, ctx: Context):
    """Members the agency may propose as a manager (the picker on the request form)."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_REQUESTS_VIEW, collection=True)
    out = []
    for m in conn.execute("""
        SELECT m.id, m.user_id, m.job_title, m.home_branch_id, u.full_name FROM org_members m
        JOIN users u ON u.id=m.user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE m.org_id=%s AND m.status='active' ORDER BY u.full_name, m.id
        """, (org_id,)).fetchall():
        if org_grant(conn, m["user_id"], org_id, k.ORG_TALENT_MANAGER_ELIGIBLE, owners=(m["id"],),
                     branch=m["home_branch_id"]):
            out.append({"id": m["id"], "full_name": m["full_name"], "job_title": m["job_title"],
                        "home_branch_id": m["home_branch_id"]})
    return {"staffers": out}


@router.get("/organizations/{org_id}/talent/role-templates")
def suggested_roles(org_id: UUID, ctx: Context):
    """Creator role templates the agency can suggest on a request."""
    from modules.rbac.role_router import templates_for
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_REQUESTS_SEND, collection=True)
    return {"templates": [{"key": t["key"], "name": t["name"], "description": t["description"]}
                          for t in templates_for(conn, "creator")]}


# ---------------------------------------------------------------- requests
@router.post("/organizations/{org_id}/talent/requests", status_code=201)
def send_request(org_id: UUID, data: RequestInput, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_REQUESTS_SEND, collection=True)
    verified_agency(conn, org_id)
    expire_stale(conn)
    staffer = eligible_staffer(conn, org_id, data.staffer_member_id)
    creator = conn.execute("""
        SELECT c.id, c.display_name, c.owner_user_id, c.open_to_agencies FROM creators c
        JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE c.id=%s AND c.status='active' FOR UPDATE OF c
        """, (data.creator_id,)).fetchone()
    if creator is None or not creator["open_to_agencies"]:
        raise conflict("This creator is not open to agency requests.")
    if staffer["user_id"] == creator["owner_user_id"]:
        raise HTTPException(422, "A creator cannot be managed by themselves.")
    if conn.execute("SELECT 1 FROM agency_representations WHERE creator_id=%s AND status='active'",
                    (data.creator_id,)).fetchone():
        raise conflict("This creator already works with an agency.")
    if conn.execute("""
        SELECT 1 FROM agency_representations WHERE creator_id=%s AND agency_org_id=%s AND status='pending'
        """, (data.creator_id, org_id)).fetchone():
        raise conflict("You already have a request waiting for this creator. Withdraw it first to change it.")
    days = rule(conn, "decline_cooldown_days")
    until = conn.execute("""
        SELECT max(decided_at) + make_interval(days => %s) AS until FROM agency_representations
        WHERE creator_id=%s AND agency_org_id=%s AND status='declined'
          AND decided_at > now() - make_interval(days => %s)
        """, (days, data.creator_id, org_id, days)).fetchone()["until"]
    if until is not None:
        raise conflict(f"This creator declined recently. You can ask again on {until:%d %b %Y}.")
    if data.suggested_role_key is not None and not conn.execute(
            "SELECT 1 FROM role_templates WHERE kind='creator' AND key=%s AND archived_at IS NULL",
            (data.suggested_role_key,)).fetchone():
        raise HTTPException(422, "Unknown role template")
    expiry = rule(conn, "request_expiry_days")
    rep_id = conn.execute("""
        INSERT INTO agency_representations(agency_org_id, creator_id, proposed_member_id, status, message,
            suggested_role_key, requested_by_user_id, expires_at)
        VALUES (%s,%s,%s,'pending',%s,%s,%s, now() + make_interval(days => %s)) RETURNING id
        """, (org_id, data.creator_id, data.staffer_member_id, data.message, data.suggested_role_key, uid,
              expiry)).fetchone()["id"]
    agency = conn.execute("SELECT name FROM organizations WHERE id=%s", (org_id,)).fetchone()["name"]
    tell_creator(conn, data.creator_id, "agency.request_received", f"{agency} wants {staffer['full_name']} to manage you",
                 data.message or "Open the request to see the details.", rep_id)
    audit(conn, uid, "representation.requested", "agency_representation", rep_id, org_id=org_id,
          metadata={"creator_id": str(data.creator_id), "staffer_member_id": str(data.staffer_member_id)})
    return agency_rep(conn, org_id, rep_id)


@router.get("/organizations/{org_id}/talent/requests")
def list_requests(org_id: UUID, ctx: Context, status: str | None = Query(None, pattern=r"^(pending|declined|withdrawn|expired|active|ended)$"),
                  limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    grant = require_org(conn, uid, org_id, k.ORG_TALENT_REQUESTS_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute(REP + f"""
        WHERE r.agency_org_id=%(org)s AND (%(status)s::text IS NULL OR r.status=%(status)s) AND {BRANCHES}
        ORDER BY (r.status='pending') DESC, r.created_at DESC, r.id LIMIT %(limit)s OFFSET %(offset)s
        """, {"org": org_id, "status": status, "branches": branch_filter(conn, grant), "limit": limit,
              "offset": offset}).fetchall()
    return {"requests": rows}


@router.post("/organizations/{org_id}/talent/requests/{request_id}/withdraw")
def withdraw_request(org_id: UUID, request_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_REQUESTS_WITHDRAW, collection=True)
    rep = agency_rep(conn, org_id, request_id)
    done = conn.execute("""
        UPDATE agency_representations SET status='withdrawn', decided_at=now(), updated_at=now()
        WHERE id=%s AND status='pending' RETURNING id
        """, (request_id,)).fetchone()
    if done is None:
        raise conflict("This request was already answered, withdrawn or expired.")
    tell_creator(conn, rep["creator_id"], "agency.request_withdrawn", f"{rep['agency_name']} withdrew their request",
                 "You no longer need to answer it.", request_id)
    audit(conn, uid, "representation.withdrawn", "agency_representation", request_id, org_id=org_id)
    return agency_rep(conn, org_id, request_id)


# ---------------------------------------------------------------- the talent list
@router.get("/organizations/{org_id}/talent/roster")
def roster(org_id: UUID, ctx: Context, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    grant = require_org(conn, uid, org_id, k.ORG_TALENT_ROSTER_VIEW, collection=True)
    expire_stale(conn)
    rows = conn.execute(REP + f"""
        WHERE r.agency_org_id=%(org)s AND r.status='active' AND {BRANCHES}
        ORDER BY c.display_name, r.id LIMIT %(limit)s OFFSET %(offset)s
        """, {"org": org_id, "branches": branch_filter(conn, grant), "limit": limit, "offset": offset}).fetchall()
    return {"roster": rows}


# ---------------------------------------------------------------- swap a staffer
@router.post("/representations/{rep_id}/swap", status_code=201)
def propose_swap(rep_id: UUID, data: SwapInput, ctx: Context):
    """The agency wants a different staffer. The current one stays until the creator accepts."""
    conn, uid = ctx
    org_id = conn.execute("SELECT agency_org_id FROM agency_representations WHERE id=%s", (rep_id,)).fetchone()
    if org_id is None:
        raise missing()
    org_id = org_id["agency_org_id"]
    require_org(conn, uid, org_id, k.ORG_TALENT_STAFFER_PROPOSE_SWAP, collection=True)
    expire_stale(conn)
    rep = agency_rep(conn, org_id, rep_id)
    if rep["status"] != "active":
        raise conflict("This representation is not active.")
    staffer = eligible_staffer(conn, org_id, data.staffer_member_id)
    if staffer["id"] == rep["staffer_member_id"] and rep["staffer_active"]:
        raise HTTPException(422, f"{staffer['full_name']} already manages this creator.")
    owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (rep["creator_id"],)).fetchone()
    if owner["owner_user_id"] == staffer["user_id"]:
        raise HTTPException(422, "A creator cannot be managed by themselves.")
    if rep["pending_swap"] is not None:
        raise conflict("A swap is already waiting for the creator. Withdraw it first to change it.")
    swap_id = conn.execute("""
        INSERT INTO agency_representation_swaps(representation_id, proposed_member_id, status, message,
            created_by_user_id, expires_at)
        VALUES (%s,%s,'pending',%s,%s, now() + make_interval(days => %s)) RETURNING id
        """, (rep_id, data.staffer_member_id, data.message, uid, rule(conn, "request_expiry_days"))).fetchone()["id"]
    tell_creator(conn, rep["creator_id"], "agency.swap_proposed",
                 f"{rep['agency_name']} proposes {staffer['full_name']} as your manager",
                 data.message or f"{rep['staffer_name']} stays until you accept.", rep_id)
    audit(conn, uid, "representation.swap_proposed", "agency_representation", rep_id, org_id=org_id,
          metadata={"swap_id": str(swap_id), "staffer_member_id": str(data.staffer_member_id)})
    return agency_rep(conn, org_id, rep_id)


@router.post("/representations/{rep_id}/swap/{swap_id}/withdraw")
def withdraw_swap(rep_id: UUID, swap_id: UUID, ctx: Context):
    conn, uid = ctx
    row = conn.execute("SELECT agency_org_id FROM agency_representations WHERE id=%s", (rep_id,)).fetchone()
    if row is None:
        raise missing()
    org_id = row["agency_org_id"]
    require_org(conn, uid, org_id, k.ORG_TALENT_STAFFER_PROPOSE_SWAP, collection=True)
    agency_rep(conn, org_id, rep_id)
    done = conn.execute("""
        UPDATE agency_representation_swaps SET status='withdrawn', decided_at=now()
        WHERE id=%s AND representation_id=%s AND status='pending' RETURNING id
        """, (swap_id, rep_id)).fetchone()
    if done is None:
        raise conflict("This swap was already answered, withdrawn or expired.")
    audit(conn, uid, "representation.swap_withdrawn", "agency_representation", rep_id, org_id=org_id,
          metadata={"swap_id": str(swap_id)})
    return agency_rep(conn, org_id, rep_id)


# ---------------------------------------------------------------- end a representation (either side)
def finish(conn, rep, by, reason, uid):
    if not conn.execute("SELECT fn_end_representation(%s,%s,%s) AS ok", (rep["id"], by, reason)).fetchone()["ok"]:
        raise conflict("This representation has already ended.")
    audit(conn, uid, "representation.ended", "agency_representation", rep["id"], org_id=rep["agency_org_id"]
          if by == "agency" else None, creator_id=rep["creator_id"] if by == "creator" else None,
          metadata={"by": by, "reason": reason})


@router.post("/representations/{rep_id}/end")
def end_representation(rep_id: UUID, data: EndInput, ctx: Context):
    """The creator or the agency ends it. All of that agency's manager rows are revoked at once.
    Live deals stay with the creator and chat history stays with the creator."""
    conn, uid = ctx
    row = conn.execute("""
        SELECT r.id, r.agency_org_id, r.creator_id, r.status, o.name AS agency_name, c.display_name AS creator_name
        FROM agency_representations r JOIN organizations o ON o.id=r.agency_org_id JOIN creators c ON c.id=r.creator_id
        WHERE r.id=%s FOR UPDATE OF r
        """, (rep_id,)).fetchone()
    if row is None:
        raise missing()
    owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (row["creator_id"],)).fetchone()
    creator_side = owner["owner_user_id"] == uid
    if creator_side:
        require_creator(conn, uid, row["creator_id"], k.CREATOR_AGENCY_REPRESENTATION_END, step_up=True)
    else:
        require_org(conn, uid, row["agency_org_id"], k.ORG_TALENT_REPRESENTATION_END, step_up=True, collection=True)
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    if row["status"] != "active":
        raise conflict("This representation is not active.")
    if creator_side:
        consume_step_up(conn, uid, data.step_up_event_id, "role_change", "creator", row["creator_id"])
        by, reason = "creator", data.reason or "The creator ended the representation"
        tell_agency(conn, row["agency_org_id"], "agency.representation_ended",
                    f"{row['creator_name']} ended the representation", reason, rep_id)
    else:
        membership(conn, uid, row["agency_org_id"])
        consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", row["agency_org_id"])
        by, reason = "agency", data.reason or "The agency ended the representation"
        tell_creator(conn, row["creator_id"], "agency.representation_ended",
                     f"{row['agency_name']} ended the representation",
                     "Your live deals and chats stay with you. Their staffer can no longer act for you.", rep_id)
    finish(conn, row, by, reason, uid)
    return representation(conn, rep_id)



