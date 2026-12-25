"""Creator team (collabonet-flow-v3 sections 6.4, 8.3, 16): per-deal and per-item overrides, the
"acting as" context with locked items, and accepting a personal manager invite.

Every label comes from the permissions table; the delegable keys are the catalog rows with
is_delegable and not owner_only.
"""
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import AwareDatetime, Field, StringConstraints

from modules.rbac import keys as k
from modules.rbac.engine import effective_permissions

from .access import Context, conflict, missing, require_creator
from .common import audit
from .schemas import Input, ShortText

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator team"])
me_router = APIRouter(prefix="/api/v1/me", tags=["creator team"])
PermissionKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80,
                                                 pattern=r"^creator\.[a-z0-9_.]+$")]
DELEGABLE = ("p.side='creator' AND p.module IS NOT NULL AND p.is_delegable AND NOT p.owner_only")
LIVE_MANAGER = ("cm.status='active' AND cm.revoked_at IS NULL "
                "AND (cm.access_ends_at IS NULL OR cm.access_ends_at>now())")
OVERRIDE = """
SELECT x.id,p.key,p.description AS label,p.module,x.effect::text AS effect,x.deal_id,d.title AS deal_title,
    x.item_key,x.cap_amount,x.valid_until,x.created_at,x.revoked_at,g.full_name AS granted_by_name,
    (x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())) AS active
FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
LEFT JOIN deals d ON d.id=x.deal_id LEFT JOIN users g ON g.id=x.granted_by_user_id"""
INVITE = """
SELECT cm.id,cm.creator_id,c.display_name AS creator_name,c.handle AS creator_handle,r.id AS role_id,r.name AS role,
    cm.ask_me_first,cm.delegated_signing_enabled,cm.delegated_signing_cap,cm.delegated_signing_currency,
    cm.access_ends_at,cm.invited_at,cm.invite_expires_at,iu.full_name AS invited_by_name,cm.status::text AS status,
    cm.accepted_at,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('key',p.key,'label',p.description,'module',p.module) ORDER BY p.id)
        FROM creator_role_permissions rp JOIN permissions p ON p.id=rp.permission_id WHERE rp.role_id=r.id),
        '[]') AS permissions
FROM creator_managers cm JOIN creators c ON c.id=cm.creator_id JOIN creator_roles r ON r.id=cm.role_id
JOIN users iu ON iu.id=cm.invited_by_user_id"""
# An invite addressed to the caller's own sign-in email. Never contact_email: a company admin sets that
# field on staff accounts and could otherwise aim one at someone else's invite.
ADDRESSED = """cm.invited_email IN (SELECT email FROM users WHERE id=%(uid)s AND email IS NOT NULL
                                  AND account_kind='self_serve')"""
OPEN_INVITE = ("cm.status='invited' AND cm.revoked_at IS NULL AND cm.manager_user_id IS NULL "
               "AND (cm.invite_expires_at IS NULL OR cm.invite_expires_at>now())")


class Override(Input):
    key: PermissionKey
    effect: Literal["allow", "deny"]
    deal_id: UUID | None = None
    item_key: ShortText | None = None
    cap_amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = None
    valid_until: AwareDatetime | None = None


# ---------------------------------------------------------------- helpers shared by the creator team modules
def future(moment, message):
    if moment <= datetime.now(UTC):
        raise HTTPException(422, message)


def delegable_key(conn, key):
    """Catalog row of a creator key a manager may hold. 422 for unknown or creator-only keys."""
    row = conn.execute(f"SELECT p.id,p.key,p.description AS label,p.module FROM permissions p WHERE p.key=%s AND {DELEGABLE}",
                       (key,)).fetchone()
    if row is None:
        raise HTTPException(422, "Unknown or creator-only permission: " + key)
    return row


def team_actor(conn, uid, creator_id):
    """The caller in a creator workspace: the creator, or a live manager. 404 for anyone else."""
    creator = conn.execute("""
        SELECT c.id,c.display_name,c.owner_user_id,u.full_name AS user_name FROM creators c
        JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE c.id=%s AND c.status='active'
        """, (creator_id,)).fetchone()
    if creator is None:
        raise missing()
    if creator["owner_user_id"] == uid:
        return {**creator, "owner": True, "manager_id": None}
    manager = conn.execute(f"""
        SELECT cm.id AS manager_id,cm.role_id,r.name AS role,cm.ask_me_first,cm.access_ends_at,
            u.full_name AS user_name
        FROM creator_managers cm JOIN creator_roles r ON r.id=cm.role_id AND r.archived_at IS NULL
        JOIN users u ON u.id=cm.manager_user_id
        WHERE cm.creator_id=%s AND cm.manager_user_id=%s AND {LIVE_MANAGER}
        """, (creator_id, uid)).fetchone()
    if manager is None:
        raise missing()
    return {**creator, **manager, "owner": False}


def manager_row(conn, creator_id, manager_id):
    manager = conn.execute("SELECT * FROM creator_managers WHERE id=%s AND creator_id=%s",
                           (manager_id, creator_id)).fetchone()
    if manager is None:
        raise missing()
    return manager


# ---------------------------------------------------------------- per-deal and per-item overrides
@router.get("/managers/{manager_id}/overrides")
def list_overrides(creator_id: UUID, manager_id: UUID, ctx: Context, include_ended: bool = False):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    manager_row(conn, creator_id, manager_id)
    return {"overrides": conn.execute(OVERRIDE + """
        WHERE x.manager_id=%s AND (%s OR (x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())))
        ORDER BY x.created_at DESC,x.id
        """, (manager_id, include_ended)).fetchall()}


@router.post("/managers/{manager_id}/overrides", status_code=201)
def add_override(creator_id: UUID, manager_id: UUID, data: Override, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    manager = manager_row(conn, creator_id, manager_id)
    if manager["status"] == "revoked":
        raise conflict("This manager was revoked")
    permission = delegable_key(conn, data.key)
    if data.valid_until is not None:
        future(data.valid_until, "The end date must be in the future.")
    if data.deal_id and not conn.execute("SELECT 1 FROM deals WHERE id=%s AND creator_id=%s",
                                         (data.deal_id, creator_id)).fetchone():
        raise missing()
    if conn.execute("""
        SELECT 1 FROM creator_manager_overrides WHERE manager_id=%s AND permission_id=%s AND effect=%s
          AND deal_id IS NOT DISTINCT FROM %s AND item_key IS NOT DISTINCT FROM %s AND revoked_at IS NULL
          AND (valid_until IS NULL OR valid_until>now())
        """, (manager_id, permission["id"], data.effect, data.deal_id, data.item_key)).fetchone():
        raise conflict("This override already exists. Remove it first to change it.")
    override_id = conn.execute("""
        INSERT INTO creator_manager_overrides(creator_id,manager_id,permission_id,effect,deal_id,item_key,cap_amount,
            valid_until,granted_by_user_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (creator_id, manager_id, permission["id"], data.effect, data.deal_id, data.item_key, data.cap_amount,
              data.valid_until, uid)).fetchone()["id"]
    audit(conn, uid, "manager.override_added", "creator_manager", manager_id, creator_id=creator_id,
          metadata={"override_id": str(override_id), "key": data.key, "effect": data.effect,
                    "deal_id": str(data.deal_id) if data.deal_id else None, "item_key": data.item_key,
                    "valid_until": data.valid_until.isoformat() if data.valid_until else None})
    return conn.execute(OVERRIDE + " WHERE x.id=%s", (override_id,)).fetchone()


@router.delete("/managers/{manager_id}/overrides/{override_id}")
def remove_override(creator_id: UUID, manager_id: UUID, override_id: UUID, ctx: Context):
    """Ends an override. The row stays, with revoked_at, so the history is kept."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    row = conn.execute("""
        UPDATE creator_manager_overrides SET revoked_at=now()
        WHERE id=%s AND manager_id=%s AND creator_id=%s AND revoked_at IS NULL RETURNING id
        """, (override_id, manager_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    audit(conn, uid, "manager.override_removed", "creator_manager", manager_id, creator_id=creator_id,
          metadata={"override_id": str(override_id)})
    return conn.execute(OVERRIDE + " WHERE x.id=%s", (override_id,)).fetchone()


# ---------------------------------------------------------------- "acting as" banner and locked items
@router.get("/manager-context")
def manager_context(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = team_actor(conn, uid, creator_id)
    pending = conn.execute("""
        SELECT count(*) FROM creator_manager_actions a JOIN creator_managers cm ON cm.id=a.manager_id
        WHERE a.creator_id=%s AND a.status='pending' AND a.expires_at>now() AND (%s OR cm.manager_user_id=%s)
        """, (creator_id, actor["owner"], uid)).fetchone()["count"]
    head = {"creator_id": creator_id, "acting_as": actor["display_name"], "owner": actor["owner"],
            "pending_actions": pending}
    if actor["owner"]:
        return {**head, "manager_id": None, "role": None, "ask_me_first": False, "access_ends_at": None,
                "allowed": [p["key"] for p in effective_permissions(conn, uid, creator_id)["permissions"]],
                "deal_allowed": [], "locked": []}
    held = effective_permissions(conn, uid, creator_id)["permissions"]
    allowed = list(dict.fromkeys(p["key"] for p in held if p["deal_id"] is None))
    deal_allowed = [{"key": p["key"], "deal_id": p["deal_id"]} for p in held if p["deal_id"] is not None]
    locked = conn.execute(f"""
        SELECT p.key,p.description AS label,p.module,
            EXISTS (SELECT 1 FROM access_requests r WHERE r.party='creator' AND r.creator_id=%s
                    AND r.requested_by_user_id=%s AND r.permission_id=p.id AND r.status='pending') AS requested
        FROM permissions p WHERE {DELEGABLE} AND NOT p.key=ANY(%s) ORDER BY p.id
        """, (creator_id, uid, allowed)).fetchall()
    return {**head, "manager_id": actor["manager_id"], "role": {"id": actor["role_id"], "name": actor["role"]},
            "ask_me_first": actor["ask_me_first"], "access_ends_at": actor["access_ends_at"],
            "allowed": allowed, "deal_allowed": deal_allowed, "locked": locked}


# ---------------------------------------------------------------- personal manager invites (section 6.4)
def pending_invite_count(conn, uid):
    return conn.execute(f"SELECT count(*) AS n FROM creator_managers cm WHERE {OPEN_INVITE} AND {ADDRESSED}",
                        {"uid": uid}).fetchone()["n"]


@me_router.get("/manager-invites")
def my_manager_invites(ctx: Context):
    """Pending invites to manage a creator, addressed to the caller's email."""
    conn, uid = ctx
    return {"invites": conn.execute(INVITE + f" WHERE {OPEN_INVITE} AND {ADDRESSED} ORDER BY cm.invited_at,cm.id",
                                    {"uid": uid}).fetchall()}


def _open_invite(conn, uid, manager_id):
    invite = conn.execute(f"""
        SELECT cm.*,c.owner_user_id,c.display_name FROM creator_managers cm JOIN creators c ON c.id=cm.creator_id
        WHERE cm.id=%(id)s AND {ADDRESSED} FOR UPDATE OF cm
        """, {"id": manager_id, "uid": uid}).fetchone()
    if invite is None:
        raise missing()
    if invite["status"] != "invited" or invite["revoked_at"] is not None or invite["manager_user_id"] is not None:
        raise conflict("This invite was already answered or withdrawn.")
    if invite["invite_expires_at"] is not None and invite["invite_expires_at"] <= datetime.now(UTC):
        raise conflict("This invite has expired. Ask the creator to send a new one.")
    return invite


@me_router.post("/manager-invites/{manager_id}/accept")
def accept_manager_invite(manager_id: UUID, ctx: Context):
    conn, uid = ctx
    invite = _open_invite(conn, uid, manager_id)
    if invite["owner_user_id"] == uid:
        raise conflict("You cannot manage your own creator profile.")
    if conn.execute(f"""
        SELECT 1 FROM creator_managers cm WHERE cm.creator_id=%s AND cm.manager_user_id=%s AND {LIVE_MANAGER}
        """, (invite["creator_id"], uid)).fetchone():
        raise conflict("You already manage this creator.")
    conn.execute("""
        UPDATE creator_managers SET manager_user_id=%s,status='active',accepted_at=now(),verified_at=now() WHERE id=%s
        """, (uid, manager_id))
    name = conn.execute("SELECT full_name FROM users WHERE id=%s", (uid,)).fetchone()["full_name"]
    conn.execute("""
        INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id,
            deep_link)
        VALUES (%s,'creator',%s,'manager.accepted','Manager invite accepted',%s,'creator_manager',%s,'/creator/team')
        """, (invite["owner_user_id"], invite["creator_id"], f"{name} is now your manager.", manager_id))
    audit(conn, uid, "manager.accepted", "creator_manager", manager_id, creator_id=invite["creator_id"],
          manager_id=manager_id, metadata={"role_id": str(invite["role_id"])})
    return conn.execute(INVITE + " WHERE cm.id=%s", (manager_id,)).fetchone()


@me_router.post("/manager-invites/{manager_id}/decline")
def decline_manager_invite(manager_id: UUID, ctx: Context):
    conn, uid = ctx
    invite = _open_invite(conn, uid, manager_id)
    conn.execute("""
        UPDATE creator_managers SET status='revoked',revoked_at=now(),revoked_reason='declined' WHERE id=%s
        """, (manager_id,))
    conn.execute("""
        INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id,
            deep_link)
        VALUES (%s,'creator',%s,'manager.declined','Manager invite declined',%s,'creator_manager',%s,'/creator/team')
        """, (invite["owner_user_id"], invite["creator_id"], f"{invite['invited_email']} declined your invite.",
              manager_id))
    audit(conn, uid, "manager.declined", "creator_manager", manager_id, creator_id=invite["creator_id"])
    return conn.execute(INVITE + " WHERE cm.id=%s", (manager_id,)).fetchone()
