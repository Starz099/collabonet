"""Creator workspace: network and collaboration requests, managers, activity and calendar."""
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, Field

from modules.rbac import keys as k
from modules.rbac.legacy import OLD_FOR

from . import directory_search
from .access import Context, conflict, creator_grant, missing, require_creator
from .common import audit
from .dates import not_past
from .schemas import Input, Name, Note

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator workspace"])
SUMMARY = """
SELECT c.id,c.display_name,c.handle,c.headline,c.city,c.verification_status::text AS verification_status,
    ARRAY(SELECT g.name FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id WHERE cg.creator_id=c.id ORDER BY g.name) AS genres,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('platform',p.platform,'followers',p.follower_count) ORDER BY p.follower_count DESC)
        FROM creator_platforms p WHERE p.creator_id=c.id),'[]') AS platforms
FROM creators c JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL"""
REQUEST = """
SELECT r.id,r.from_creator_id,fc.display_name AS from_name,r.to_creator_id,tc.display_name AS to_name,r.title,r.message,
    r.status::text AS status,r.created_at,r.responded_at,o.thread_id
FROM collab_requests r JOIN creators fc ON fc.id=r.from_creator_id JOIN creators tc ON tc.id=r.to_creator_id
LEFT JOIN chat_thread_origins o ON o.collab_request_id=r.id"""
# Optional manager toggles, each backed by an allow override of one delegable permission.
# The overrides are written on the old key, which the engine counts for the new one (modules/rbac/legacy.py).
TOGGLES = {"sees_amounts": OLD_FOR[k.CREATOR_MONEY_AMOUNTS_VIEW], "sees_earnings": OLD_FOR[k.CREATOR_MONEY_EARNINGS_VIEW],
           "sees_disputes": OLD_FOR[k.CREATOR_DISPUTES_DETAILS_VIEW]}


class CollabRequest(Input):
    to_creator_id: UUID
    title: Name
    message: Note | None = None


class CollabDecision(Input):
    decision: Literal["accepted", "declined"]


class ManagerSettings(Input):
    role_id: UUID | None = None
    ask_me_first: bool | None = None
    delegated_signing_enabled: bool | None = None
    delegated_signing_cap: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = None
    sees_amounts: bool | None = None
    sees_earnings: bool | None = None
    sees_disputes: bool | None = None
    access_ends_at: AwareDatetime | None = None  # null clears the end date


class Settings(Input):
    routing_mode: Literal["manager_first", "either"]


class Task(Input):
    title: Name
    starts_at: AwareDatetime
    description: Note | None = None
    all_day: bool = True


@router.get("/network/directory/filters")
def network_directory_filters(creator_id: UUID, ctx: Context):
    """The Discover creator filters that make sense in the creator Network."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_DIRECTORY_VIEW)
    return directory_search.options(conn, scope=" AND c.id<>%(directory_creator)s",
                                    scope_params={"directory_creator": creator_id})


@router.get("/network/directory")
def network_directory(creator_id: UUID, request: Request, ctx: Context):
    """Discover-style search over discoverable creators, for the Network's Discover tab."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_DIRECTORY_VIEW)
    query = directory_search.parse(request)
    filters, sort = directory_search.checked(query, query.sort)
    return directory_search.run(conn, directory_search.viewer(uid), filters,
                                scope=" AND c.id<>%(directory_creator)s",
                                scope_params={"directory_creator": creator_id},
                                sort=sort, limit=min(query.limit, 50), offset=query.offset)


@router.get("/network")
def network(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_CONNECTIONS_VIEW)
    connections = conn.execute(SUMMARY + """
        WHERE c.status='active' AND c.id IN (
            SELECT CASE WHEN requester_creator_id=%s THEN addressee_creator_id ELSE requester_creator_id END
            FROM creator_connections WHERE status='accepted' AND %s IN (requester_creator_id,addressee_creator_id))
        ORDER BY c.display_name
        """, (creator_id, creator_id)).fetchall()
    requests = conn.execute(REQUEST + """
        WHERE %s IN (r.from_creator_id,r.to_creator_id) ORDER BY r.created_at DESC,r.id
        """, (creator_id,)).fetchall()
    directory = conn.execute(SUMMARY + """
        WHERE c.status='active' AND c.is_discoverable AND c.id<>%s ORDER BY c.display_name
        """, (creator_id,)).fetchall()
    collaborations = conn.execute("""
        SELECT x.id,x.title,x.status::text AS status,x.started_at,o.thread_id,
            CASE WHEN x.creator_a_id=%s THEN x.creator_b_id ELSE x.creator_a_id END AS with_creator_id
        FROM collaborations x LEFT JOIN chat_thread_origins o ON o.collab_request_id=x.collab_request_id
        WHERE %s IN (x.creator_a_id,x.creator_b_id) ORDER BY x.started_at DESC
        """, (creator_id, creator_id)).fetchall()
    return {"connections": connections, "requests": requests, "collaborations": collaborations, "directory": directory}


@router.post("/collab-requests", status_code=201)
def send_collab_request(creator_id: UUID, data: CollabRequest, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_SEND)
    if data.to_creator_id == creator_id:
        raise HTTPException(422, "Choose another creator")
    if not conn.execute("SELECT 1 FROM creators WHERE id=%s AND status='active' AND is_discoverable",
                        (data.to_creator_id,)).fetchone():
        raise missing()
    pair = ":".join(sorted((str(creator_id), str(data.to_creator_id))))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("collab:" + pair,))
    if conn.execute("""SELECT 1 FROM creator_connections WHERE status='blocked'
        AND LEAST(requester_creator_id,addressee_creator_id)=LEAST(%s::uuid,%s::uuid)
        AND GREATEST(requester_creator_id,addressee_creator_id)=GREATEST(%s::uuid,%s::uuid)""",
                    (creator_id, data.to_creator_id, creator_id, data.to_creator_id)).fetchone():
        raise conflict("You cannot send a collaboration request to a blocked creator")
    if conn.execute("""SELECT 1 FROM collab_requests WHERE status='requested'
        AND LEAST(from_creator_id,to_creator_id)=LEAST(%s::uuid,%s::uuid)
        AND GREATEST(from_creator_id,to_creator_id)=GREATEST(%s::uuid,%s::uuid)""",
                    (creator_id, data.to_creator_id, creator_id, data.to_creator_id)).fetchone():
        raise conflict("A request is already pending")
    row = conn.execute("""
        INSERT INTO collab_requests(from_creator_id,to_creator_id,title,message,sent_by_user_id,expires_at)
        VALUES (%s,%s,%s,%s,%s,now()+interval '14 days') RETURNING id
        """, (creator_id, data.to_creator_id, data.title, data.message, uid)).fetchone()
    audit(conn, uid, "collab.requested", "collab_request", row["id"], creator_id=creator_id)
    return conn.execute(REQUEST + " WHERE r.id=%s", (row["id"],)).fetchone()


@router.post("/collab-requests/{request_id}/decision")
def decide_collab_request(creator_id: UUID, request_id: UUID, data: CollabDecision, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_DECIDE)
    request = conn.execute("SELECT * FROM collab_requests WHERE id=%s AND to_creator_id=%s FOR UPDATE",
                           (request_id, creator_id)).fetchone()
    if request is None:
        raise missing()
    if request["status"] != "requested":
        raise conflict("This request was already answered")
    conn.execute("""
        UPDATE collab_requests SET status=%s,responded_by_user_id=%s,responded_at=now() WHERE id=%s
        """, (data.decision, uid, request_id))
    if data.decision == "accepted":
        other = request["from_creator_id"]
        if conn.execute("""SELECT 1 FROM creator_connections WHERE status='blocked'
            AND LEAST(requester_creator_id,addressee_creator_id)=LEAST(%s::uuid,%s::uuid)
            AND GREATEST(requester_creator_id,addressee_creator_id)=GREATEST(%s::uuid,%s::uuid)""",
                        (creator_id, other, creator_id, other)).fetchone():
            raise conflict("Cannot accept a collaboration request from a blocked creator")
        a, b = sorted((creator_id, other), key=str)
        if not conn.execute("""SELECT 1 FROM creator_connections WHERE status IN ('accepted','pending')
            AND LEAST(requester_creator_id,addressee_creator_id)=LEAST(%s::uuid,%s::uuid)
            AND GREATEST(requester_creator_id,addressee_creator_id)=GREATEST(%s::uuid,%s::uuid)""",
                            (creator_id, other, creator_id, other)).fetchone():
            conn.execute("""
                INSERT INTO creator_connections(requester_creator_id,addressee_creator_id,status,requested_by_user_id,
                    responded_at) VALUES (%s,%s,'accepted',%s,now())
                """, (other, creator_id, request["sent_by_user_id"]))
        else:
            conn.execute("""UPDATE creator_connections SET status='accepted',responded_at=now() WHERE status='pending'
                AND LEAST(requester_creator_id,addressee_creator_id)=LEAST(%s::uuid,%s::uuid)
                AND GREATEST(requester_creator_id,addressee_creator_id)=GREATEST(%s::uuid,%s::uuid)""",
                         (creator_id, other, creator_id, other))
        conn.execute("""
            INSERT INTO collaborations(collab_request_id,creator_a_id,creator_b_id,title) VALUES (%s,%s,%s,%s)
            """, (request_id, a, b, request["title"]))
        thread = conn.execute("""
            INSERT INTO chat_threads(thread_type,creator_id,other_creator_id) VALUES ('creator_creator',%s,%s)
            ON CONFLICT (LEAST(creator_id,other_creator_id),GREATEST(creator_id,other_creator_id))
                WHERE thread_type='creator_creator'
            DO UPDATE SET archived_at=NULL RETURNING id
            """, (other, creator_id)).fetchone()["id"]
        conn.execute("INSERT INTO chat_thread_origins(thread_id,origin_type,collab_request_id) VALUES (%s,'collab_request',%s)",
                     (thread, request_id))
        conn.execute("""
            INSERT INTO chat_participants(thread_id,user_id,side,label)
            SELECT %s,owner_user_id,'creator','Creator' FROM creators WHERE id IN (%s,%s)
            ON CONFLICT DO NOTHING
            """, (thread, creator_id, other))
    audit(conn, uid, f"collab.{data.decision}", "collab_request", request_id, creator_id=creator_id)
    return conn.execute(REQUEST + " WHERE r.id=%s", (request_id,)).fetchone()


@router.get("/team")
def team(creator_id: UUID, ctx: Context):
    """Managers and routing. A manager sees only their own entry, never payout details."""
    conn, uid = ctx
    # Any active manager may read their own entry; the team list key is needed only to see other managers,
    # and the query below already narrows a manager to their own row.
    actor = creator_grant(conn, uid, creator_id, k.CREATOR_TEAM_LIST_VIEW)
    if actor is None:
        own = conn.execute("""
            SELECT cm.id FROM creator_managers cm WHERE cm.creator_id=%s AND cm.manager_user_id=%s
              AND cm.status='active' AND cm.revoked_at IS NULL
              AND (cm.access_ends_at IS NULL OR cm.access_ends_at>now())
            """, (creator_id, uid)).fetchone()
        if own is None:
            raise missing()
        actor = {"manager_id": own["id"]}
    managers = conn.execute("""
        SELECT cm.id,cm.manager_user_id,u.full_name AS name,cm.invited_email,cm.status::text AS status,
            r.id AS role_id,r.name AS role,cm.ask_me_first,cm.delegated_signing_enabled,
            cm.delegated_signing_cap,cm.delegated_signing_currency,cm.accepted_at,cm.access_ends_at,
            cm.invite_expires_at,
            EXISTS (SELECT 1 FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
                WHERE x.manager_id=cm.id AND x.effect='allow' AND p.key='creator.payments.view_amounts'
                AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())) AS sees_amounts,
            EXISTS (SELECT 1 FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
                WHERE x.manager_id=cm.id AND x.effect='allow' AND p.key='creator.earnings.view'
                AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())) AS sees_earnings,
            EXISTS (SELECT 1 FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
                WHERE x.manager_id=cm.id AND x.effect='allow' AND p.key='creator.disputes.view_details'
                AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())) AS sees_disputes
        FROM creator_managers cm LEFT JOIN users u ON u.id=cm.manager_user_id
        JOIN creator_roles r ON r.id=cm.role_id
        WHERE cm.creator_id=%s AND (%s::uuid IS NULL OR cm.id=%s) ORDER BY cm.invited_at,cm.id
        """, (creator_id, actor["manager_id"], actor["manager_id"])).fetchall()
    out = {"managers": managers, "manager_id": actor["manager_id"]}
    if actor["manager_id"] is None:
        settings = conn.execute("""
            SELECT routing_mode::text AS routing_mode,min_rate_floor,min_rate_currency FROM creator_private_settings
            WHERE creator_id=%s
            """, (creator_id,)).fetchone()
        out["routing_mode"] = settings["routing_mode"] if settings else "either"
        out["payout"] = conn.execute("""
            SELECT id,provider,account_mask,currency,status::text AS status,usable_from FROM creator_payout_accounts
            WHERE creator_id=%s AND is_primary AND disabled_at IS NULL
            """, (creator_id,)).fetchone()
    return out


@router.patch("/managers/{manager_id}")
def update_manager(creator_id: UUID, manager_id: UUID, data: ManagerSettings, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    manager = conn.execute("SELECT * FROM creator_managers WHERE id=%s AND creator_id=%s FOR UPDATE",
                           (manager_id, creator_id)).fetchone()
    if manager is None:
        raise missing()
    if manager["status"] == "revoked":
        raise conflict("This manager was revoked")
    changes = data.model_dump(exclude_unset=True)
    if data.role_id is not None:
        role = conn.execute("""
            SELECT id, name FROM creator_roles WHERE id=%s AND creator_id=%s AND archived_at IS NULL
            """, (data.role_id, creator_id)).fetchone()
        if role is None:
            raise missing()
        conn.execute("UPDATE creator_managers SET role_id=%s WHERE id=%s", (role["id"], manager_id))
    if "access_ends_at" in changes:
        if data.access_ends_at is not None and data.access_ends_at <= datetime.now(UTC):
            raise HTTPException(422, "The access end date must be in the future.")
        conn.execute("UPDATE creator_managers SET access_ends_at=%s WHERE id=%s", (data.access_ends_at, manager_id))
    if changes.get("ask_me_first") is not None:
        conn.execute("UPDATE creator_managers SET ask_me_first=%s WHERE id=%s", (changes["ask_me_first"], manager_id))
    if "delegated_signing_enabled" in changes or "delegated_signing_cap" in changes:
        enabled = changes.get("delegated_signing_enabled", manager["delegated_signing_enabled"])
        cap = changes.get("delegated_signing_cap", manager["delegated_signing_cap"])
        if enabled and cap is None:
            raise HTTPException(422, "Set a signing cap before turning on delegated signing")
        from .creator_admin import team_settings  # creator_admin imports this module
        currency = team_settings(conn, creator_id)["signing_currency"]
        conn.execute("""
            UPDATE creator_managers SET delegated_signing_enabled=%s,delegated_signing_cap=%s,
                delegated_signing_currency=CASE WHEN %s::numeric IS NULL THEN NULL ELSE %s END WHERE id=%s
            """, (bool(enabled), cap, cap, currency, manager_id))
    for field, key in TOGGLES.items():
        if changes.get(field) is None:
            continue
        if changes[field]:
            conn.execute("""
                INSERT INTO creator_manager_overrides(creator_id,manager_id,permission_id,effect)
                SELECT %s,%s,p.id,'allow' FROM permissions p WHERE p.key=%s AND NOT EXISTS (
                    SELECT 1 FROM creator_manager_overrides x WHERE x.manager_id=%s AND x.permission_id=p.id
                      AND x.effect='allow' AND x.deal_id IS NULL AND x.item_key IS NULL AND x.cap_amount IS NULL
                      AND x.valid_until IS NULL AND x.revoked_at IS NULL)
                """, (creator_id, manager_id, key, manager_id))
        else:
            # Off ends every live allow row of the toggle, so the team flag and the effective grant agree.
            # The rows stay with revoked_at set, so the history is kept.
            conn.execute("""
                UPDATE creator_manager_overrides x SET revoked_at=now() FROM permissions p
                WHERE x.manager_id=%s AND x.permission_id=p.id AND p.key=%s AND x.effect='allow'
                  AND x.revoked_at IS NULL
                """, (manager_id, key))
    audit(conn, uid, "manager.updated", "creator_manager", manager_id, creator_id=creator_id,
          metadata={k: str(v) for k, v in changes.items()})
    return team(creator_id, ctx)


@router.post("/managers/{manager_id}/revoke")
def revoke_manager(creator_id: UUID, manager_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    updated = conn.execute("""
        UPDATE creator_managers SET status='revoked',revoked_at=now(),revoked_reason='Revoked by the creator'
        WHERE id=%s AND creator_id=%s AND status<>'revoked'
        """, (manager_id, creator_id)).rowcount
    if not updated:
        raise missing()
    conn.execute("""
        UPDATE chat_participants SET removed_at=now() WHERE creator_manager_id=%s AND removed_at IS NULL
        """, (manager_id,))
    audit(conn, uid, "manager.revoked", "creator_manager", manager_id, creator_id=creator_id)
    return team(creator_id, ctx)


@router.patch("/settings")
def update_settings(creator_id: UUID, data: Settings, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_SETTINGS_ROUTING_EDIT)
    conn.execute("""
        INSERT INTO creator_private_settings(creator_id,routing_mode) VALUES (%s,%s)
        ON CONFLICT (creator_id) DO UPDATE SET routing_mode=excluded.routing_mode,updated_at=now()
        """, (creator_id, data.routing_mode))
    return team(creator_id, ctx)


@router.get("/activity")
def activity(creator_id: UUID, ctx: Context, manager_id: UUID | None = None):
    """The creator, and a manager holding creator.activity.all.view, see every manager's actions; a manager
    with only creator.activity.own.view sees their own. Manager entries read "Max, on behalf of Creator"."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_ACTIVITY_OWN_VIEW)
    sees_all = actor["manager_id"] is None or creator_grant(conn, uid, creator_id, k.CREATOR_ACTIVITY_ALL_VIEW)
    only = manager_id if sees_all else actor["manager_id"]
    return {"entries": conn.execute("""
        SELECT a.id,a.occurred_at,a.action,a.entity_type,a.entity_id,a.deal_id,u.full_name AS actor_name,
            a.actor_capacity::text AS actor_capacity,(a.creator_manager_id IS NOT NULL) AS by_manager,
            a.creator_manager_id AS manager_id,
            -- Only a display label: audit metadata can hold payout masks or brand-internal ids.
            jsonb_strip_nulls(jsonb_build_object('label', a.metadata->'label')) AS metadata,
            CASE WHEN a.creator_manager_id IS NOT NULL THEN u.full_name || ', on behalf of ' || c.display_name
                 ELSE u.full_name END AS label
        FROM audit_log a LEFT JOIN users u ON u.id=a.actor_user_id LEFT JOIN deals d ON d.id=a.deal_id
        JOIN creators c ON c.id=%s
        WHERE (a.on_behalf_of_creator_id=c.id OR d.creator_id=c.id OR a.actor_user_id=c.owner_user_id)
          AND (%s::uuid IS NULL OR a.creator_manager_id=%s)
        ORDER BY a.occurred_at DESC,a.id DESC LIMIT 100
        """, (creator_id, only, only)).fetchall()}


@router.get("/calendar")
def calendar(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_CALENDAR_ENTRIES_VIEW)
    return {"entries": conn.execute("""
        SELECT id,kind::text AS kind,title,description,starts_at,ends_at,all_day,created_by_user_id
        FROM calendar_entries WHERE creator_id=%s AND party='creator' AND kind='manual' ORDER BY starts_at,id
        """, (creator_id,)).fetchall()}


@router.post("/calendar", status_code=201)
def add_task(creator_id: UUID, data: Task, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_CALENDAR_ENTRIES_CREATE)
    not_past(data.starts_at, "The entry cannot be in the past.", all_day=data.all_day)
    return conn.execute("""
        INSERT INTO calendar_entries(party,creator_id,kind,title,description,starts_at,all_day,created_by_user_id,
            created_via_manager_id)
        VALUES ('creator',%s,'manual',%s,%s,%s,%s,%s,%s)
        RETURNING id,kind::text AS kind,title,description,starts_at,ends_at,all_day,created_by_user_id
        """, (creator_id, data.title, data.description, data.starts_at, data.all_day, uid,
              actor["manager_id"])).fetchone()


@router.delete("/calendar/{entry_id}")
def delete_task(creator_id: UUID, entry_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_CALENDAR_ENTRIES_EDIT)
    if not conn.execute("""
        DELETE FROM calendar_entries WHERE id=%s AND creator_id=%s AND kind='manual'
        """, (entry_id, creator_id)).rowcount:
        raise missing()
    return {"deleted": True}
