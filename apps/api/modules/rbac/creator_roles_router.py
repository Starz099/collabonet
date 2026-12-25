"""Creator-owned custom roles for managers. Creator-only; a manager can never edit these."""
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from modules.rbac import keys as k
from modules.rbac.role_router import templates_for
from modules.workspace.access import Context, conflict, missing, require_creator
from modules.workspace.common import audit
from modules.workspace.schemas import Input, Name, Note

router = APIRouter(prefix="/api/v1/creators/{creator_id}/roles", tags=["creator roles"])


class CreatorRoleInput(Input):
    """Either a list of permission keys or a template to start from (GET /role-templates?kind=creator)."""
    name: Name
    description: Note | None = None
    permissions: list[str] | None = Field(default=None, min_length=1, max_length=200)
    template_key: str | None = Field(default=None, min_length=1, max_length=60)


class CreatorRolePatch(Input):
    name: Name | None = None
    description: Note | None = None
    permissions: list[str] | None = Field(default=None, min_length=1, max_length=200)


def read_role(conn, creator_id, role_id):
    role = conn.execute("""
        SELECT id, name, description, created_at, archived_at FROM creator_roles
        WHERE id = %s AND creator_id = %s
        """, (role_id, creator_id)).fetchone()
    if role is None:
        return None
    details = conn.execute("""
        SELECT p.key, p.module, p.description AS label FROM creator_role_permissions rp
        JOIN permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = %s ORDER BY p.id
        """, (role_id,)).fetchall()
    role["permissions"] = [r["key"] for r in details]
    role["permission_details"] = details
    role["member_count"] = conn.execute("""
        SELECT count(*) FROM creator_managers WHERE role_id = %s AND status = 'active' AND revoked_at IS NULL
        """, (role_id,)).fetchone()["count"]
    return role


def valid_permissions(conn, keys):
    rows = conn.execute("""
        SELECT key FROM permissions WHERE side = 'creator' AND module IS NOT NULL AND is_delegable
          AND NOT owner_only AND key = ANY(%s)
        """, (keys,)).fetchall()
    known = {r["key"] for r in rows}
    unknown = [key for key in keys if key not in known]
    if unknown:
        raise HTTPException(422, "Unknown or creator-only permission: " + ", ".join(unknown))
    return list(dict.fromkeys(keys))


@router.get("")
def list_roles(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_ROLES_MANAGE, step_up_gap=True)  # reading needs no proof
    rows = conn.execute("SELECT id FROM creator_roles WHERE creator_id = %s ORDER BY name, id",
                        (creator_id,)).fetchall()
    return {"roles": [read_role(conn, creator_id, row["id"]) for row in rows]}


def delegable_catalog(conn):
    """Creator keys a role or an override may hold, with their labels, in catalog order."""
    return conn.execute("""
        SELECT p.key, p.module, p.feature, p.description AS label, p.risk, p.requires_step_up,
               p.is_binding AS binding,
               ARRAY(SELECT r.key FROM permission_dependencies d JOIN permissions r ON r.id = d.requires_id
                     WHERE d.permission_id = p.id ORDER BY r.id) AS requires
        FROM permissions p
        WHERE p.side = 'creator' AND p.module IS NOT NULL AND p.is_delegable AND NOT p.owner_only
        ORDER BY p.id
        """).fetchall()


@router.get("/catalog")
def role_catalog(creator_id: UUID, ctx: Context):
    """What the creator role builder offers: delegable creator permissions grouped by module."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_ROLES_MANAGE, step_up_gap=True)  # reading needs no proof
    modules: dict[str, list] = {}
    for row in delegable_catalog(conn):
        modules.setdefault(row.pop("module"), []).append(row)
    return {"modules": [{"key": key, "permissions": rows} for key, rows in modules.items()],
            "templates": templates_for(conn, "creator")}


@router.post("", status_code=201)
def create_role(creator_id: UUID, data: CreatorRoleInput, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_ROLES_MANAGE, step_up_gap=True)
    if conn.execute("SELECT 1 FROM creator_roles WHERE creator_id = %s AND lower(name) = lower(%s)",
                    (creator_id, data.name)).fetchone():
        raise conflict("A role with this name already exists.")
    if (data.permissions is None) == (data.template_key is None):
        raise HTTPException(422, "Choose the permissions or a template, not both")
    if data.template_key is not None:
        template = next((t for t in templates_for(conn, "creator") if t["key"] == data.template_key), None)
        if template is None or not template["permissions"]:
            raise HTTPException(422, "Unknown template")
        keys = valid_permissions(conn, [p["key"] for p in template["permissions"]])
    else:
        keys = valid_permissions(conn, data.permissions)
    role_id = conn.execute("""
        INSERT INTO creator_roles(creator_id, name, description) VALUES (%s, %s, %s) RETURNING id
        """, (creator_id, data.name, data.description)).fetchone()["id"]
    for key in keys:
        conn.execute("""
            INSERT INTO creator_role_permissions(role_id, permission_id)
            SELECT %s, id FROM permissions WHERE key = %s
            """, (role_id, key))
    audit(conn, uid, "creator_role.created", "creator_role", role_id, creator_id=creator_id,
          metadata={"name": data.name, "permissions": keys, "template_key": data.template_key})
    return read_role(conn, creator_id, role_id)


@router.patch("/{role_id}")
def edit_role(creator_id: UUID, role_id: UUID, data: CreatorRolePatch, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_ROLES_MANAGE, step_up_gap=True)
    role = read_role(conn, creator_id, role_id)
    if role is None or role["archived_at"] is not None:
        raise missing()
    if data.name is not None and conn.execute("""
        SELECT 1 FROM creator_roles WHERE creator_id = %s AND lower(name) = lower(%s) AND id <> %s
        """, (creator_id, data.name, role_id)).fetchone():
        raise conflict("A role with this name already exists.")
    keys = valid_permissions(conn, data.permissions) if data.permissions is not None else role["permissions"]
    conn.execute("UPDATE creator_roles SET name = COALESCE(%s, name), description = COALESCE(%s, description) WHERE id = %s",
                 (data.name, data.description, role_id))
    if data.permissions is not None:
        conn.execute("DELETE FROM creator_role_permissions WHERE role_id = %s", (role_id,))
        for key in keys:
            conn.execute("""
                INSERT INTO creator_role_permissions(role_id, permission_id)
                SELECT %s, id FROM permissions WHERE key = %s
                """, (role_id, key))
    audit(conn, uid, "creator_role.updated", "creator_role", role_id, creator_id=creator_id,
          metadata={"name": data.name or role["name"], "permissions": keys})
    return read_role(conn, creator_id, role_id)


@router.delete("/{role_id}")
def archive_role(creator_id: UUID, role_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_ROLES_MANAGE, step_up_gap=True)
    role = read_role(conn, creator_id, role_id)
    if role is None or role["archived_at"] is not None:
        raise missing()
    conn.execute("UPDATE creator_roles SET archived_at = now() WHERE id = %s", (role_id,))
    audit(conn, uid, "creator_role.archived", "creator_role", role_id, creator_id=creator_id,
          metadata={"name": role["name"]})
    return {"archived": True, "id": str(role_id)}