"""The creator's side of agency representation (collabonet-flow-v3 sections 15.2 to 15.4): switch "open to agencies" on
or off, read requests, accept with a role of their own or decline, and answer a staffer swap.

Accepting adds the staffer as the creator's manager through the agency (creator_managers.via_org_id). A creator has
no roles at first, so the accept screen offers the creator role templates and saves the choice as the creator's own role.
"""
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from modules.rbac import keys as k
from modules.rbac.creator_roles_router import valid_permissions
from modules.rbac.role_router import templates_for

from .access import Context, conflict, missing, require_creator
from .agency import expire_stale
from .agency_talent import REP, eligible_staffer, representation, tell_agency
from .common import audit, consume_step_up
from .schemas import Currency, Input, Name, Note

router = APIRouter(prefix="/api/v1", tags=["agency creator"])


class Openness(Input):
    open_to_agencies: bool


class RoleChoice(Input):
    """Pick one of the creator's roles, or start a new one from a template."""
    role_id: UUID | None = None
    template_key: str | None = Field(default=None, min_length=1, max_length=60)
    role_name: Name | None = None
    description: Note | None = None
    ask_me_first: bool | None = None


class Accept(RoleChoice):
    delegated_signing_enabled: bool = False
    delegated_signing_cap: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = None
    delegated_signing_currency: Currency | None = None
    step_up_event_id: UUID


class SwapAccept(RoleChoice):
    step_up_event_id: UUID


class Decline(Input):
    reason: Note | None = None


def creator_view(conn, uid, creator_id):
    """The creator in their own workspace. A manager never reads or answers agency requests."""
    return require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_REQUESTS_DECIDE, step_up_gap=True)


def unused_name(conn, creator_id, base):
    """The base name, or the base name with a number when the creator already has a role called that."""
    taken = {r['name'].lower() for r in conn.execute("SELECT name FROM creator_roles WHERE creator_id=%s", (creator_id,))}
    name, n = base, 2
    while name.lower() in taken:
        name, n = f"{base} {n}", n + 1
    return name


def choose_role(conn, creator_id, data, *, agency_name, default_role=None):
    """Role id for the new manager: an existing role, a role saved from a template, or the previous manager's role."""
    if data.role_id is not None and data.template_key is not None:
        raise HTTPException(422, "Choose an existing role or a template, not both")
    if data.role_id is not None:
        role = conn.execute("SELECT id FROM creator_roles WHERE id=%s AND creator_id=%s AND archived_at IS NULL",
                            (data.role_id, creator_id)).fetchone()
        if role is None:
            raise HTTPException(422, "Unknown role")
        return role["id"]
    if data.template_key is not None:
        template = next((t for t in templates_for(conn, "creator") if t["key"] == data.template_key), None)
        if template is None or not template["permissions"]:
            raise HTTPException(422, "Unknown template")
        name = data.role_name or unused_name(conn, creator_id, f"{template['name']} ({agency_name})")
        if conn.execute("SELECT 1 FROM creator_roles WHERE creator_id=%s AND lower(name)=lower(%s)",
                        (creator_id, name)).fetchone():
            raise conflict("A role with this name already exists. Pick it from your roles or choose another name.")
        keys = valid_permissions(conn, [p["key"] for p in template["permissions"]])
        role_id = conn.execute("""
            INSERT INTO creator_roles(creator_id, name, description) VALUES (%s,%s,%s) RETURNING id
            """, (creator_id, name, data.description or template.get("description"))).fetchone()["id"]
        conn.execute("""
            INSERT INTO creator_role_permissions(role_id, permission_id) SELECT %s, id FROM permissions WHERE key=ANY(%s)
            """, (role_id, keys))
        return role_id
    if default_role is not None:
        return default_role
    raise HTTPException(422, "Choose a role for the new manager")


def install_manager(conn, rep, member, role_id, *, ask_me_first, signing, requested_by):
    """The staffer becomes the creator's manager through the agency. An existing personal manager row is converted."""
    user = conn.execute("SELECT id, COALESCE(email::text, contact_email::text) AS email FROM users WHERE id=%s",
                        (member["user_id"],)).fetchone()
    cap, currency = signing
    existing = conn.execute("""
        SELECT id FROM creator_managers WHERE creator_id=%s AND revoked_at IS NULL
          AND (manager_user_id=%s OR (manager_user_id IS NULL AND %s::text IS NOT NULL AND lower(invited_email)=lower(%s)))
        ORDER BY (manager_user_id IS NOT NULL) DESC LIMIT 1
        """, (rep["creator_id"], member["user_id"], user["email"], user["email"])).fetchone()
    if existing:
        conn.execute("""
            UPDATE creator_managers SET manager_user_id=%s, status='active', accepted_at=COALESCE(accepted_at, now()),
                verified_at=COALESCE(verified_at, now()), via_org_id=%s, role_id=%s, ask_me_first=%s,
                delegated_signing_enabled=%s, delegated_signing_cap=%s, delegated_signing_currency=%s WHERE id=%s
            """, (member["user_id"], rep["agency_org_id"], role_id, ask_me_first, cap is not None, cap, currency,
                  existing["id"]))
        return existing["id"]
    return conn.execute("""
        INSERT INTO creator_managers(creator_id, manager_user_id, invited_email, status, role_id, ask_me_first,
            delegated_signing_enabled, delegated_signing_cap, delegated_signing_currency, invited_by_user_id,
            accepted_at, verified_at, via_org_id)
        VALUES (%s,%s,%s,'active',%s,%s,%s,%s,%s,%s,now(),now(),%s) RETURNING id
        """, (rep["creator_id"], member["user_id"], user["email"], role_id, ask_me_first, cap is not None, cap,
              currency, requested_by, rep["agency_org_id"])).fetchone()["id"]


def locked_request(conn, creator_id, rep_id):
    rep = conn.execute("SELECT * FROM agency_representations WHERE id=%s AND creator_id=%s FOR UPDATE",
                       (rep_id, creator_id)).fetchone()
    if rep is None:
        raise missing()
    if rep["status"] != "pending":
        raise conflict("This request was already answered, withdrawn or expired.")
    if rep["expires_at"] <= conn.execute("SELECT now() AS n").fetchone()["n"]:
        expire_stale(conn)
        raise conflict("This request has expired. Ask the agency to send a new one.")
    return rep


# ---------------------------------------------------------------- state and openness
def agency_state(conn, creator_id):
    expire_stale(conn)
    openness = conn.execute("SELECT open_to_agencies FROM creators WHERE id=%s", (creator_id,)).fetchone()
    rows = conn.execute(REP + " WHERE r.creator_id=%s ORDER BY r.created_at DESC, r.id", (creator_id,)).fetchall()
    return {"open_to_agencies": openness["open_to_agencies"],
            "representation": next((r for r in rows if r["status"] == "active"), None),
            "requests": [r for r in rows if r["status"] == "pending"],
            "history": [r for r in rows if r["status"] not in ("pending", "active")][:20],
            "cooldown_days": conn.execute("SELECT value FROM agency_rules WHERE key='decline_cooldown_days'"
                                          ).fetchone()["value"]}


@router.get("/creators/{creator_id}/agency")
def agency(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    creator_view(conn, uid, creator_id)
    return agency_state(conn, creator_id)


@router.get("/creators/{creator_id}/agency-requests")
def agency_requests(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    creator_view(conn, uid, creator_id)
    state = agency_state(conn, creator_id)
    return {"requests": state["requests"], "swaps": [r for r in [state["representation"]]
                                                      if r and r["pending_swap"]]}


@router.put("/creators/{creator_id}/agency-openness")
def set_openness(creator_id: UUID, data: Openness, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_OPENNESS_TOGGLE)
    conn.execute("UPDATE creators SET open_to_agencies=%s, updated_at=now() WHERE id=%s",
                 (data.open_to_agencies, creator_id))
    audit(conn, uid, "representation.openness_changed", "creator", creator_id, creator_id=creator_id,
          metadata={"open_to_agencies": data.open_to_agencies})
    return {"open_to_agencies": data.open_to_agencies}


# ---------------------------------------------------------------- accept or decline a request
@router.post("/creators/{creator_id}/agency-requests/{request_id}/accept")
def accept_request(creator_id: UUID, request_id: UUID, data: Accept, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_REQUESTS_DECIDE, step_up=True)
    expire_stale(conn)
    rep = locked_request(conn, creator_id, request_id)
    if conn.execute("SELECT 1 FROM agency_representations WHERE creator_id=%s AND status='active'",
                    (creator_id,)).fetchone():
        raise conflict("You already work with an agency. End that representation first.")
    agency_row = conn.execute("SELECT id, name, status::text AS status FROM organizations WHERE id=%s",
                              (rep["agency_org_id"],)).fetchone()
    if agency_row["status"] != "active":
        raise conflict("This agency is no longer active.")
    try:
        member = eligible_staffer(conn, rep["agency_org_id"], rep["proposed_member_id"])
    except HTTPException:
        raise conflict("The proposed staffer is no longer available. Ask the agency to propose someone else.") from None
    if (data.delegated_signing_enabled) != (data.delegated_signing_cap is not None):
        raise HTTPException(422, "Delegated signing needs a cap, and a cap needs delegated signing switched on")
    if data.delegated_signing_enabled and data.delegated_signing_currency is None:
        raise HTTPException(422, "Delegated signing needs a currency")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "creator", creator_id)
    role_id = choose_role(conn, creator_id, data, agency_name=agency_row["name"])
    manager_id = install_manager(
        conn, rep, member, role_id, ask_me_first=bool(data.ask_me_first),
        signing=(data.delegated_signing_cap, data.delegated_signing_currency), requested_by=uid)
    conn.execute("""
        UPDATE agency_representations SET status='active', staffer_member_id=%s, manager_id=%s, decided_at=now(),
            updated_at=now() WHERE id=%s
        """, (member["id"], manager_id, request_id))
    # The creator now has an agency: every other open request closes, and those agencies are told.
    others = conn.execute("""
        UPDATE agency_representations SET status='withdrawn', decided_at=now(), ended_at=now(), ended_by='system',
            end_reason='The creator chose another agency', updated_at=now()
        WHERE creator_id=%s AND status='pending' RETURNING id, agency_org_id
        """, (creator_id,)).fetchall()
    creator_name = conn.execute("SELECT display_name FROM creators WHERE id=%s", (creator_id,)).fetchone()[
        "display_name"]
    for other in others:
        tell_agency(conn, other["agency_org_id"], "agency.request_closed", f"{creator_name} chose another agency",
                    "Your request is closed.", other["id"])
    tell_agency(conn, rep["agency_org_id"], "agency.request_accepted", f"{creator_name} accepted",
                f"{member['full_name']} now manages {creator_name}.", request_id, extra_users=[member["user_id"]])
    audit(conn, uid, "representation.accepted", "agency_representation", request_id, creator_id=creator_id,
          metadata={"manager_id": str(manager_id), "role_id": str(role_id), "agency_org_id": str(rep["agency_org_id"])})
    audit(conn, uid, "manager.accepted", "creator_manager", manager_id, creator_id=creator_id,
          metadata={"via_org_id": str(rep["agency_org_id"]), "role_id": str(role_id)})
    return representation(conn, request_id)


@router.post("/creators/{creator_id}/agency-requests/{request_id}/decline")
def decline_request(creator_id: UUID, request_id: UUID, data: Decline, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_AGENCY_REQUESTS_DECIDE, step_up_gap=True)
    expire_stale(conn)
    rep = locked_request(conn, creator_id, request_id)
    conn.execute("""
        UPDATE agency_representations SET status='declined', decided_at=now(), end_reason=%s, updated_at=now()
        WHERE id=%s
        """, (data.reason, request_id))
    days = conn.execute("SELECT value FROM agency_rules WHERE key='decline_cooldown_days'").fetchone()["value"]
    creator_name = conn.execute("SELECT display_name FROM creators WHERE id=%s", (creator_id,)).fetchone()[
        "display_name"]
    tell_agency(conn, rep["agency_org_id"], "agency.request_declined", f"{creator_name} declined",
                f"You can ask again after {days} days.", request_id)
    audit(conn, uid, "representation.declined", "agency_representation", request_id, creator_id=creator_id)
    return representation(conn, request_id)


# ---------------------------------------------------------------- answer a staffer swap
def locked_swap(conn, uid, rep_id, swap_id):
    """The pending swap and its representation, for the creator who owns them."""
    rep = conn.execute("SELECT * FROM agency_representations WHERE id=%s FOR UPDATE", (rep_id,)).fetchone()
    if rep is None:
        raise missing()
    require_creator(conn, uid, rep["creator_id"], k.CREATOR_AGENCY_REQUESTS_DECIDE, step_up_gap=True)
    expire_stale(conn)
    swap = conn.execute("""
        SELECT * FROM agency_representation_swaps WHERE id=%s AND representation_id=%s FOR UPDATE
        """, (swap_id, rep_id)).fetchone()
    if swap is None:
        raise missing()
    if swap["status"] != "pending" or rep["status"] != "active":
        raise conflict("This swap was already answered, withdrawn or expired.")
    return rep, swap


@router.post("/representations/{rep_id}/swap/{swap_id}/accept")
def accept_swap(rep_id: UUID, swap_id: UUID, data: SwapAccept, ctx: Context):
    conn, uid = ctx
    rep, swap = locked_swap(conn, uid, rep_id, swap_id)
    require_creator(conn, uid, rep["creator_id"], k.CREATOR_AGENCY_REQUESTS_DECIDE, step_up=True)
    try:
        member = eligible_staffer(conn, rep["agency_org_id"], swap["proposed_member_id"])
    except HTTPException:
        raise conflict("The proposed staffer is no longer available.") from None
    old = conn.execute("SELECT role_id, ask_me_first FROM creator_managers WHERE id=%s", (rep["manager_id"],)).fetchone()
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "creator", rep["creator_id"])
    agency_name = conn.execute("SELECT name FROM organizations WHERE id=%s", (rep["agency_org_id"],)).fetchone()["name"]
    role_id = choose_role(conn, rep["creator_id"], data, agency_name=agency_name,
                          default_role=old["role_id"] if old else None)
    ask = data.ask_me_first if data.ask_me_first is not None else bool(old and old["ask_me_first"])
    conn.execute("SELECT fn_revoke_agency_managers(%s,%s,%s)",
                 (rep["creator_id"], rep["agency_org_id"], "Replaced by the agency's proposal"))
    manager_id = install_manager(conn, rep, member, role_id, ask_me_first=ask, signing=(None, None), requested_by=uid)
    conn.execute("""
        UPDATE agency_representations SET staffer_member_id=%s, manager_id=%s, updated_at=now() WHERE id=%s
        """, (member["id"], manager_id, rep_id))
    conn.execute("UPDATE agency_representation_swaps SET status='accepted', decided_at=now() WHERE id=%s", (swap_id,))
    tell_agency(conn, rep["agency_org_id"], "agency.swap_accepted", "Staffer swap accepted",
                f"{member['full_name']} now manages the creator.", rep_id, extra_users=[member["user_id"]])
    audit(conn, uid, "representation.swap_accepted", "agency_representation", rep_id, creator_id=rep["creator_id"],
          metadata={"swap_id": str(swap_id), "manager_id": str(manager_id)})
    return representation(conn, rep_id)


@router.post("/representations/{rep_id}/swap/{swap_id}/decline")
def decline_swap(rep_id: UUID, swap_id: UUID, ctx: Context):
    conn, uid = ctx
    rep, _swap = locked_swap(conn, uid, rep_id, swap_id)
    conn.execute("UPDATE agency_representation_swaps SET status='declined', decided_at=now() WHERE id=%s", (swap_id,))
    tell_agency(conn, rep["agency_org_id"], "agency.swap_declined", "Staffer swap declined",
                "The current staffer stays.", rep_id)
    audit(conn, uid, "representation.swap_declined", "agency_representation", rep_id, creator_id=rep["creator_id"],
          metadata={"swap_id": str(swap_id)})
    return representation(conn, rep_id)





