"""Permission catalog for the role builder: module -> feature -> action (collabonet-flow-v3 sections 10 to 12)."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException

from modules.workspace.access import Context

from .engine import effective_permissions, missing

router = APIRouter(prefix="/api/v1", tags=["permissions"])

# Old three-part keys (brand.x.y, creator.x.y) have no module and are not part of the tree.
CATALOG = """
SELECT p.key, p.module, p.feature, p.action, p.description, p.risk, p.owner_only, p.requires_step_up,
       p.org_kinds AS kinds, p.allowed_scopes::text[] AS scopes,
       ARRAY(SELECT r.key FROM permission_dependencies d JOIN permissions r ON r.id = d.requires_id
             WHERE d.permission_id = p.id ORDER BY r.id) AS requires
FROM permissions p
WHERE p.side = %(side)s::perm_side AND p.module IS NOT NULL
  AND (%(kind)s::text IS NULL OR %(kind)s::text = ANY(p.org_kinds))
ORDER BY p.id
"""


@router.get("/permissions")
def permission_catalog(ctx: Context, side: Literal["org", "creator"],
                       kind: Literal["brand", "agency"] | None = None):
    """Every key for one side as a module tree, in catalog order. `kind` keeps only keys valid for that company kind."""
    if side == "creator" and kind is not None:
        raise HTTPException(422, "kind applies only to side=org")
    conn, _ = ctx
    modules: dict[str, dict[str, list]] = {}
    for row in conn.execute(CATALOG, {"side": side, "kind": kind}).fetchall():
        modules.setdefault(row["module"], {}).setdefault(row["feature"], []).append({
            "key": row["key"], "action": row["action"], "description": row["description"], "risk": row["risk"],
            "owner_only": row["owner_only"], "requires_step_up": row["requires_step_up"], "scopes": row["scopes"],
            "kinds": row["kinds"], "requires": row["requires"]})
    conflict_rows = conn.execute("""
        SELECT a.key AS a, b.key AS b, c.level FROM permission_conflicts c
        JOIN permissions a ON a.id = c.permission_a JOIN permissions b ON b.id = c.permission_b
        """).fetchall()
    conflicts: dict[str, list] = {}
    for row in conflict_rows:
        conflicts.setdefault(row["a"], []).append({"key": row["b"], "level": row["level"]})
        conflicts.setdefault(row["b"], []).append({"key": row["a"], "level": row["level"]})
    for features in modules.values():
        for actions in features.values():
            for action in actions:
                action["conflicts"] = conflicts.get(action["key"], [])
    return {"side": side, "kind": kind, "modules": [
        {"key": module, "features": [{"key": feature, "actions": actions} for feature, actions in features.items()]}
        for module, features in modules.items()]}


@router.get("/me/permissions")
def my_permissions(ctx: Context, workspace: UUID):
    """The caller's effective permissions in one company or creator workspace, for menus and locked buttons.
    The API still checks every action; 404 when the caller has no access to the workspace."""
    conn, uid = ctx
    result = effective_permissions(conn, uid, workspace)
    if result is None:
        raise missing()
    return result