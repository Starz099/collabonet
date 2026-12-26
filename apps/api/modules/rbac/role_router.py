"""Company role builder API: custom roles, assignment, preview, effective permissions and templates."""
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field

from modules.rbac import keys as k
from modules.rbac.engine import effective_permissions, missing, org_grant
from modules.rbac.roles import (
    affected_members,
    is_subset,
    member_effective,
    role_history,
    role_row,
    summary,
    validate_grants,
    who_has,
)
from modules.workspace.access import Context, conflict
from modules.workspace.common import audit, consume_step_up, membership
from modules.workspace.schemas import Input, Name, Note

router = APIRouter(prefix="/api/v1", tags=["role builder"])
TEAM_CONDITIONS = ("cannot_touch_owners_or_grant_above_own_role",
                   "marketing_and_viewer_members_of_own_branch_only")


def guard(conn, uid, org_id, key, *, step_up=False, conditions=()):
    grant = org_grant(conn, uid, org_id, key, collection=True, step_up=step_up, conditions=conditions)
    if grant is None:
        raise missing()
    return grant


def proof(data):
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")


def lock_team(conn, org_id):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"team:{org_id}",))


class RoleGrant(Input):
    key: str = Field(min_length=1, max_length=80)
    scope: Literal["own", "branch", "organization"]
    branch_id: UUID | None = None
    condition_key: str | None = None
    requires_flag: Literal["authorized_signatory", "funder"] | None = None
    limit_kind: Literal["approval", "signing", "release", "budget"] | None = None


class RoleInput(Input):
    name: Name
    description: Note | None = None
    branch_id: UUID | None = None
    permissions: list[RoleGrant] = Field(min_length=1, max_length=400)
    step_up_event_id: UUID | None = None


class RolePatch(Input):
    name: Name | None = None
    description: Note | None = None
    branch_id: UUID | None = None
    permissions: list[RoleGrant] | None = Field(default=None, min_length=1, max_length=400)
    step_up_event_id: UUID | None = None


class PreviewInput(Input):
    role_id: UUID | None = None
    branch_id: UUID | None = None
    permissions: list[RoleGrant] = Field(default_factory=list, max_length=400)


class Assignment(Input):
    role_id: UUID
    branch_id: UUID | None = None
    valid_until: AwareDatetime | None = None


class Assignments(Input):
    roles: list[Assignment] = Field(default_factory=list, max_length=50)
    step_up_event_id: UUID | None = None


def _grants(data, role_branch):
    grants = []
    for item in data:
        raw = item if isinstance(item, dict) else item.model_dump()
        scope = raw["scope"]
        if role_branch is not None and scope == "organization":
            scope = "branch"
        if role_branch is None and scope == "branch":
            raise HTTPException(422, f"Pick a branch for {raw['key']}")
        grants.append({**raw, "scope": scope, "branch_id": role_branch})
    return grants


def _normalise(conn, uid, org_id, data, role_branch, existing=()):
    try:
        grants, warnings = validate_grants(conn, org_id, uid, _grants(data, role_branch), existing=existing)
    except PermissionError as exc:
        raise conflict(str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return grants, warnings


def _save_permissions(conn, role_id, grants):
    conn.execute("DELETE FROM org_role_permissions WHERE role_id = %s", (role_id,))
    for grant in grants:
        conn.execute("""
            INSERT INTO org_role_permissions(role_id, permission_id, scope, condition_key, requires_flag, limit_kind,
                                             legacy)
            SELECT %s, id, %s, %s, %s, %s, %s FROM permissions WHERE key = %s
            """, (role_id, grant["scope"], grant.get("condition_key"), grant.get("requires_flag"),
                   grant.get("limit_kind"), grant.get("legacy", False), grant["key"]))


def _role_payload(conn, org_id, role_id, warnings=()):
    role = role_row(conn, org_id, role_id)
    return {**role, "warnings": list(warnings), "summary": summary(conn, role["permissions"]),
            "affected": affected_members(conn, org_id, role_id), "history": role_history(conn, org_id, role_id)}


@router.get("/role-templates")
def role_templates(ctx: Context, kind: Literal["brand", "agency", "creator"]):
    """Templates only prefill the builder. Password Admin is deliberately absent."""
    conn, _uid = ctx
    return {"templates": templates_for(conn, kind)}


SCOPES = ("own", "branch", "organization")


def _fit_scope(wanted, allowed):
    """The template's scope, or the widest allowed scope that is not wider than it."""
    if not allowed or wanted in allowed:
        return wanted
    narrower = [s for s in allowed if s in SCOPES and SCOPES.index(s) <= SCOPES.index(wanted)]
    return max(narrower, key=SCOPES.index) if narrower else allowed[0]


def templates_for(conn, kind):
    """Templates seeded in role_templates, expanded against the live permission catalog."""
    side = "creator" if kind == "creator" else "org"
    out = []
    for template in conn.execute("""
            SELECT key, name, description, scope, read_only FROM role_templates
            WHERE kind = %s AND archived_at IS NULL ORDER BY sort_order, name
            """, (kind,)).fetchall():
        rows = conn.execute("""
            SELECT p.key, p.allowed_scopes::text[] AS scopes, i.scope, i.condition_key, i.requires_flag, i.limit_kind
            FROM role_template_items i
            JOIN permissions p ON (i.permission_key = p.key OR (i.module IS NOT NULL AND p.module = i.module))
            WHERE i.template_kind = %(kind)s AND i.template_key = %(key)s
              AND p.side = %(side)s::perm_side AND p.module IS NOT NULL AND NOT p.owner_only
              AND (%(kind)s = 'creator' OR %(kind)s = ANY(p.org_kinds))
              AND (i.permission_key IS NOT NULL OR NOT %(read_only)s OR p.risk = 0)
              AND (%(kind)s <> 'creator' OR p.is_delegable)
            ORDER BY i.position, p.id
            """, {"kind": kind, "key": template["key"], "side": side,
                  "read_only": template["read_only"]}).fetchall()
        permissions, seen = [], set()
        for row in rows:
            if row["key"] in seen:
                continue
            seen.add(row["key"])
            item = {"key": row["key"], "scope": None}
            if side == "org":
                item["scope"] = _fit_scope(row["scope"] or template["scope"], tuple(row["scopes"]))
            for extra in ("condition_key", "requires_flag", "limit_kind"):
                if row[extra]:
                    item[extra] = row[extra]
            permissions.append(item)
        out.append({"key": template["key"], "name": template["name"], "kind": kind,
                    "description": template["description"], "scope": template["scope"],
                    "permissions": permissions})
    return out


@router.get("/organizations/{org_id}/roles")
def list_roles(org_id: UUID, ctx: Context, include_archived: bool = False):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_VIEW)
    rows = conn.execute("""
        SELECT id FROM org_roles WHERE org_id = %s AND (%s OR archived_at IS NULL)
        ORDER BY name, id
        """, (org_id, include_archived)).fetchall()
    return {"roles": [role_row(conn, org_id, row["id"]) for row in rows]}


@router.post("/organizations/{org_id}/roles", status_code=201)
def create_role(org_id: UUID, data: RoleInput, ctx: Context):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_CREATE, step_up=True, conditions=TEAM_CONDITIONS)
    proof(data)
    member = membership(conn, uid, org_id)
    if data.branch_id is not None and not conn.execute(
            "SELECT 1 FROM org_branches WHERE id = %s AND org_id = %s AND status = 'active'",
            (data.branch_id, org_id)).fetchone():
        raise missing()
    if conn.execute("SELECT 1 FROM org_roles WHERE org_id = %s AND lower(name) = lower(%s)",
                    (org_id, data.name)).fetchone():
        raise conflict("A role with this name already exists.")
    grants, warnings = _normalise(conn, uid, org_id, data.permissions, data.branch_id)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    role_id = conn.execute("""
        INSERT INTO org_roles(org_id, name, description, scope_rule, branch_id, created_by_member_id)
        VALUES (%s, %s, %s, 'either', %s, %s) RETURNING id
        """, (org_id, data.name, data.description, data.branch_id, member["id"])).fetchone()["id"]
    _save_permissions(conn, role_id, grants)
    audit(conn, uid, "role.created", "org_role", role_id, org_id=org_id,
          metadata={"name": data.name, "permissions": [g["key"] for g in grants],
                    "scopes": {g["key"]: g["scope"] for g in grants}})
    return _role_payload(conn, org_id, role_id, warnings)


@router.get("/organizations/{org_id}/roles/{role_id}")
def read_role(org_id: UUID, role_id: UUID, ctx: Context):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_VIEW)
    role = role_row(conn, org_id, role_id)
    if role is None:
        raise missing()
    return _role_payload(conn, org_id, role_id)


@router.patch("/organizations/{org_id}/roles/{role_id}")
def edit_role(org_id: UUID, role_id: UUID, data: RolePatch, ctx: Context):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_EDIT, step_up=True, conditions=TEAM_CONDITIONS)
    proof(data)
    role = role_row(conn, org_id, role_id)
    if role is None or role["archived_at"] is not None:
        raise missing()
    if data.branch_id is not None and data.branch_id != role["branch_id"] and role["member_count"]:
        raise conflict("This role is assigned. Archive it and create a new one to change its branch.")
    branch_id = data.branch_id if data.branch_id is not None else role["branch_id"]
    if branch_id is not None and not conn.execute(
            "SELECT 1 FROM org_branches WHERE id = %s AND org_id = %s AND status = 'active'",
            (branch_id, org_id)).fetchone():
        raise missing()
    existing = [{**p, "branch_id": role["branch_id"]} for p in role["permissions"]]
    grants = data.permissions if data.permissions is not None else [
        {"key": p["key"], "scope": p["scope"], "branch_id": role["branch_id"],
         "condition_key": p["condition_key"], "requires_flag": p["requires_flag"], "limit_kind": p["limit_kind"]}
        for p in role["permissions"]]
    normalised, warnings = _normalise(conn, uid, org_id, grants, branch_id, existing=existing)
    if data.name is not None and data.name != role["name"] and conn.execute(
            "SELECT 1 FROM org_roles WHERE org_id = %s AND lower(name) = lower(%s) AND id <> %s",
            (org_id, data.name, role_id)).fetchone():
        raise conflict("A role with this name already exists.")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    before = {p["key"]: p["scope"] for p in role["permissions"]}
    after = {g["key"]: g["scope"] for g in normalised}
    legacy = {p["key"]: p.get("legacy", False) for p in role["permissions"]}
    for grant in normalised:
        grant["legacy"] = legacy.get(grant["key"], False)
    conn.execute("""
        UPDATE org_roles SET name = COALESCE(%s, name), description = COALESCE(%s, description), branch_id = %s
        WHERE id = %s
        """, (data.name, data.description, branch_id, role_id))
    _save_permissions(conn, role_id, normalised)
    audit(conn, uid, "role.updated", "org_role", role_id, org_id=org_id,
          metadata={"name": data.name or role["name"],
                    "added": sorted(set(after) - set(before)),
                    "removed": sorted(set(before) - set(after)),
                    "scope_changes": {key: [before[key], after[key]] for key in set(before) & set(after)
                                      if before[key] != after[key]}})
    return _role_payload(conn, org_id, role_id, warnings)


@router.delete("/organizations/{org_id}/roles/{role_id}")
def archive_role(org_id: UUID, role_id: UUID, ctx: Context, step_up_event_id: UUID | None = None):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_ARCHIVE, step_up=True, conditions=TEAM_CONDITIONS)
    if step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    role = role_row(conn, org_id, role_id)
    if role is None or role["archived_at"] is not None:
        raise missing()
    consume_step_up(conn, uid, step_up_event_id, "role_change", "organization", org_id)
    conn.execute("UPDATE org_roles SET archived_at = now() WHERE id = %s", (role_id,))
    conn.execute("UPDATE org_member_roles SET revoked_at = now() WHERE role_id = %s AND revoked_at IS NULL", (role_id,))
    audit(conn, uid, "role.archived", "org_role", role_id, org_id=org_id,
          metadata={"name": role["name"], "members": role["member_count"]})
    return {"archived": True, "id": str(role_id)}


@router.post("/organizations/{org_id}/roles/preview")
def preview_role(org_id: UUID, data: PreviewInput, ctx: Context):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_VIEW, conditions=TEAM_CONDITIONS)
    role = role_row(conn, org_id, data.role_id) if data.role_id else None
    if data.role_id and role is None:
        raise missing()
    branch_id = data.branch_id if data.branch_id is not None else (role and role["branch_id"])
    try:
        grants, warnings = validate_grants(conn, org_id, uid, _grants(data.permissions, branch_id))
        can_save = True
        errors = []
    except (PermissionError, ValueError) as exc:
        grants, warnings, can_save, errors = [], [], False, [str(exc)]
    return {"can_save": can_save, "errors": errors, "warnings": warnings,
            "permissions": grants, "summary": summary(conn, grants),
            "affects": role["member_count"] if role else 0}


@router.get("/organizations/{org_id}/members/{member_id}/effective")
def effective_for_member(org_id: UUID, member_id: UUID, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    if caller["id"] != member_id:
        guard(conn, uid, org_id, k.ORG_TEAM_EFFECTIVE_VIEW, conditions=TEAM_CONDITIONS)
    result = member_effective(conn, org_id, member_id)
    if result is None:
        raise missing()
    result["roles"] = conn.execute("""
        SELECT r.id, r.name, mr.branch_id, b.name AS branch, mr.valid_from, mr.valid_until
        FROM org_member_roles mr JOIN org_roles r ON r.id = mr.role_id
        LEFT JOIN org_branches b ON b.id = mr.branch_id
        WHERE mr.member_id = %s AND mr.revoked_at IS NULL AND mr.valid_from <= now()
          AND (mr.valid_until IS NULL OR mr.valid_until > now())
        ORDER BY r.name, r.id
        """, (member_id,)).fetchall()
    return result


@router.get("/organizations/{org_id}/permissions/{key}/holders")
def permission_holders(org_id: UUID, key: str, ctx: Context):
    conn, uid = ctx
    guard(conn, uid, org_id, k.ORG_TEAM_ROLES_VIEW, conditions=TEAM_CONDITIONS)
    result = who_has(conn, org_id, key)
    if result is None:
        raise missing()
    return result


def _assignment_grants(conn, role):
    rows = conn.execute("""
        SELECT p.key, p.module, rp.scope::text AS scope, rp.condition_key,
               rp.requires_flag::text AS requires_flag, rp.limit_kind::text AS limit_kind, rp.legacy
        FROM org_role_permissions rp JOIN permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = %s
        """, (role["id"],)).fetchall()
    return rows


def _legacy_new_keys(old):
    from modules.rbac.legacy import LEGACY
    return [new for new, sources in LEGACY.items() if any(source == old for source, _cap in sources)]


def _can_assign_role(conn, caller, role, branch_id):
    """Every grant of a role must be within the caller's own effective permissions."""
    if caller.get("owner"):
        return True
    for grant in role["grants"]:
        scope = "branch" if branch_id is not None and grant["scope"] == "organization" else grant["scope"]
        if grant["module"] is not None:
            if role["branch_id"] is not None and branch_id != role["branch_id"]:
                return False
            from modules.rbac.roles import grant_for
            if grant_for(caller, grant["key"], scope, branch_id, grant["condition_key"],
                         grant["requires_flag"], grant["limit_kind"]) is None:
                return False
        else:
            # Roles migrated from the old catalog still carry old keys. Require the caller to hold
            # at least one of the new keys that old grant maps to.
            new_keys = _legacy_new_keys(grant["key"])
            if new_keys and not any(grant_for(caller, key, scope, branch_id) for key in new_keys):
                return False
    return True


@router.put("/organizations/{org_id}/members/{member_id}/roles")
def assign_roles(org_id: UUID, member_id: UUID, data: Assignments, ctx: Context):
    conn, uid = ctx
    caller_member = membership(conn, uid, org_id)
    guard(conn, uid, org_id, k.ORG_TEAM_MEMBERS_ASSIGN_ROLE, step_up=True, conditions=TEAM_CONDITIONS)
    if caller_member["id"] == member_id:
        raise conflict("Ask another administrator to change your own roles.")
    proof(data)
    lock_team(conn, org_id)
    target = conn.execute("""
        SELECT m.id, m.user_id, m.status::text AS status, u.full_name AS name
        FROM org_members m JOIN users u ON u.id = m.user_id
        WHERE m.org_id = %s AND m.id = %s FOR UPDATE OF m
        """, (org_id, member_id)).fetchone()
    if target is None or target["status"] != "active":
        raise missing()
    caller_effective = effective_permissions(conn, uid, org_id) or {"owner": False, "permissions": []}
    target_effective = effective_permissions(conn, target["user_id"], org_id) or {"owner": False, "permissions": []}
    if not is_subset(caller_effective, target_effective):
        raise conflict("You cannot change someone who holds permissions you do not hold.")

    seen = set()
    roles = []
    for item in data.roles:
        role = role_row(conn, org_id, item.role_id)
        if role is None or role["archived_at"] is not None:
            raise missing()
        branch_id = role["branch_id"] or item.branch_id
        if role["branch_id"] is not None and item.branch_id is not None and item.branch_id != role["branch_id"]:
            raise HTTPException(422, "This role belongs to one branch.")
        if branch_id is not None and not conn.execute(
                "SELECT 1 FROM org_branches WHERE id = %s AND org_id = %s AND status = 'active'",
                (branch_id, org_id)).fetchone():
            raise missing()
        if item.valid_until is not None and item.valid_until <= datetime.now(UTC):
            raise HTTPException(422, "The end date must be in the future.")
        marker = (role["id"], branch_id)
        if marker in seen:
            raise HTTPException(422, "The same role and branch appears twice.")
        seen.add(marker)
        role["grants"] = _assignment_grants(conn, role)
        if not _can_assign_role(conn, caller_effective, role, branch_id):
            raise conflict("You can grant only permissions you hold, at the same or a narrower scope.")
        roles.append((role, branch_id, item.valid_until))

    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    before = [r["name"] for r in conn.execute("""
        SELECT r.name FROM org_member_roles mr JOIN org_roles r ON r.id = mr.role_id
        WHERE mr.member_id = %s AND mr.revoked_at IS NULL AND mr.valid_from <= now()
          AND (mr.valid_until IS NULL OR mr.valid_until > now()) ORDER BY r.name
        """, (member_id,)).fetchall()]
    conn.execute("UPDATE org_member_roles SET revoked_at = now() WHERE member_id = %s AND revoked_at IS NULL", (member_id,))
    for role, branch_id, valid_until in roles:
        conn.execute("""
            INSERT INTO org_member_roles(org_id, member_id, role_id, branch_id, granted_by_member_id,
                                         step_up_event_id, valid_until)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (org_id, member_id, role["id"], branch_id, caller_member["id"], data.step_up_event_id, valid_until))
    after = [role["name"] for role, _branch, _until in roles]
    metadata = {"from": before, "to": after, "changed_by_member_id": str(caller_member["id"]),
                "assignments": [{"role_id": str(role["id"]), "branch_id": str(branch) if branch else None,
                                 "valid_until": until.isoformat() if until else None}
                                for role, branch, until in roles]}
    conn.execute("INSERT INTO risk_alerts(org_id, alert_type, member_id, details) VALUES (%s, 'role_change', %s, %s)",
                 (org_id, member_id, Jsonb(metadata)))
    audit(conn, uid, "member.roles_changed", "org_member", member_id, org_id=org_id, metadata=metadata)
    result = member_effective(conn, org_id, member_id)
    result["assignments"] = [{"role_id": role["id"], "role": role["name"], "branch_id": branch,
                              "valid_until": until} for role, branch, until in roles]
    return result