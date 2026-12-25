"""Custom role builder: validation, the subset rule, dependency expansion and change history."""
from .engine import SCOPES, effective_permissions, org_member

SCOPE_RANK = {scope: i for i, scope in enumerate(SCOPES)}  # own < branch < organization


def active_member(conn, org_id, member_id):
    return conn.execute("""
        SELECT m.id, m.user_id, m.status::text AS status, u.full_name AS name
        FROM org_members m JOIN users u ON u.id = m.user_id
        WHERE m.org_id = %s AND m.id = %s
        """, (org_id, member_id)).fetchone()


def catalog(conn, keys, org_kind=None):
    rows = conn.execute("""
        SELECT key, module, feature, action, description, risk, owner_only, org_kinds, allowed_scopes::text[] AS scopes
        FROM permissions WHERE key = ANY(%s) AND module IS NOT NULL
        """, (list(keys),)).fetchall()
    return {r["key"]: r for r in rows}


def clamp_scope(scope, allowed):
    if scope is None:
        return allowed[0] if allowed else None
    if not allowed or scope in allowed:
        return scope
    narrower = [s for s in allowed if SCOPE_RANK[s] <= SCOPE_RANK[scope]]
    return max(narrower, key=SCOPE_RANK.get) if narrower else None


def expand_dependencies(conn, grants, org_kind):
    """Return the requested grants plus every permission they need, at a scope the dependency allows."""
    grants = {g["key"]: {**g} for g in grants}
    changed = True
    while changed:
        changed = False
        rows = conn.execute("""
            SELECT p.key AS key, r.key AS requires, r.allowed_scopes::text[] AS scopes
            FROM permissions p
            JOIN permission_dependencies d ON d.permission_id = p.id
            JOIN permissions r ON r.id = d.requires_id
            WHERE p.key = ANY(%s)
            """, (list(grants),)).fetchall()
        for row in rows:
            parent = grants[row["key"]]
            wanted = parent["scope"]
            scope = clamp_scope(wanted, tuple(row["scopes"]))
            if scope is None:
                raise ValueError(f"{row['key']} needs {row['requires']} at a scope it does not allow")
            existing = grants.get(row["requires"])
            if existing is None:
                grants[row["requires"]] = {"key": row["requires"], "scope": scope,
                                           "branch_id": parent.get("branch_id")}
                changed = True
            elif SCOPE_RANK[scope] > SCOPE_RANK[existing["scope"]]:
                existing["scope"] = scope
                changed = True
    return list(grants.values())


def _scope_at(scope, branch_id):
    """A role assigned to a branch never reaches wider than that branch."""
    if branch_id is None:
        return scope
    return "branch" if scope == "organization" else scope


def grant_for(effective, key, scope, branch_id, condition_key=None, requires_flag=None, limit_kind=None):
    """The grantor's entry that allows this grant, or None. Owner is handled by the caller."""
    for entry in effective["permissions"]:
        if entry["key"] != key:
            continue
        held = entry["scope"]
        if SCOPE_RANK[scope] > SCOPE_RANK[held]:
            continue
        if held == "branch" and entry.get("branch_id") != branch_id:
            continue
        if held == "own" and scope != "own":
            continue
        if entry.get("condition_key") is not None and entry["condition_key"] != condition_key:
            continue
        if entry.get("requires_flag") is not None and entry["requires_flag"] != requires_flag:
            continue
        if entry.get("limit_kind") is not None and entry["limit_kind"] != limit_kind:
            continue
        return entry
    return None


def validate_grants(conn, org_id, user_id, grants, *, existing=()):
    """Subset rule and catalog checks. Returns (normalised grants, warnings).

    Every grant must be held by the caller at the same or a wider scope, with the same or a looser
    condition, flag and limit. Dependencies are added automatically. Block-level separation-of-duty
    conflicts are refused; warn-level conflicts are returned to the caller.
    """
    org = conn.execute("SELECT kind::text AS kind, owner_user_id FROM organizations WHERE id = %s", (org_id,)).fetchone()
    if org is None:
        raise ValueError("Unknown company")
    me = org_member(conn, user_id, org_id)
    if me is None:
        raise PermissionError("No access")
    effective = effective_permissions(conn, user_id, org_id) or {"owner": False, "permissions": []}
    is_owner = bool(me["is_owner"])

    # Old grants are checked too: an editor must hold everything they are about to change.
    for old in existing:
        if not is_owner and grant_for(effective, old["key"], _scope_at(old["scope"], old.get("branch_id")),
                                      old.get("branch_id"), old.get("condition_key"), old.get("requires_flag"),
                                      old.get("limit_kind")) is None:
            raise PermissionError(f"You do not hold {old['key']} and cannot edit this role")

    requested = {}
    for raw in grants:
        key = raw["key"]
        if key in requested:
            if SCOPE_RANK[raw["scope"]] > SCOPE_RANK[requested[key]["scope"]]:
                requested[key] = {**raw}
            continue
        requested[key] = {**raw}
    try:
        expanded = expand_dependencies(conn, list(requested.values()), org["kind"])
    except ValueError as exc:
        raise ValueError(str(exc)) from None
    entries = catalog(conn, [g["key"] for g in expanded], org["kind"])
    missing = [g["key"] for g in expanded if g["key"] not in entries]
    if missing:
        raise ValueError("Unknown permission: " + ", ".join(missing))

    normalised = []
    for grant in expanded:
        entry = entries[grant["key"]]
        if entry["owner_only"]:
            raise PermissionError(f"{grant['key']} is owner-only and cannot be granted")
        if org["kind"] not in entry["org_kinds"]:
            raise ValueError(f"{grant['key']} is not available to a {org['kind']}")
        scope = clamp_scope(grant["scope"], tuple(entry["scopes"]))
        if scope is None:
            raise ValueError(f"{grant['key']} does not allow scope {grant['scope']}")
        branch_id = grant.get("branch_id")
        if scope == "branch" and branch_id is None:
            raise ValueError(f"Pick a branch for {grant['key']}")
        attrs = {k: grant.get(k) for k in ("condition_key", "requires_flag", "limit_kind")}
        if not is_owner:
            held = grant_for(effective, grant["key"], _scope_at(scope, branch_id), branch_id, **attrs)
            if held is None:
                raise PermissionError(f"You do not hold {grant['key']} at that scope")
            attrs = {k: held.get(k) for k in ("condition_key", "requires_flag", "limit_kind")}
        normalised.append({"key": grant["key"], "scope": scope, "branch_id": branch_id, **attrs,
                           "legacy": grant.get("legacy", False)})

    by_key = {g["key"]: g for g in normalised}
    conflicts = conn.execute("""
        SELECT a.key AS a, b.key AS b, c.level
        FROM permission_conflicts c
        JOIN permissions a ON a.id = c.permission_a
        JOIN permissions b ON b.id = c.permission_b
        WHERE a.key = ANY(%s) AND b.key = ANY(%s)
        """, (list(by_key), list(by_key))).fetchall()
    warnings = []
    for row in conflicts:
        if row["level"] == "block":
            raise ValueError(f"{row['a']} cannot be combined with {row['b']}")
        warnings.append(f"{row['a']} and {row['b']} should be reviewed for separation of duties")
    if not normalised:
        raise ValueError("Choose at least one permission")
    return normalised, warnings


def member_effective(conn, org_id, member_id):
    member = active_member(conn, org_id, member_id)
    if member is None:
        return None
    effective = effective_permissions(conn, member["user_id"], org_id)
    if effective is None:
        return None
    return {**effective, "member_id": member_id, "name": member["name"], "status": member["status"]}


def is_subset(caller, target):
    """Every permission the target holds must also be held by the caller at the same or wider scope."""
    if caller.get("owner"):
        return True
    for entry in target["permissions"]:
        scope = _scope_at(entry["scope"], entry.get("branch_id"))
        if grant_for(caller, entry["key"], scope, entry.get("branch_id"), entry.get("condition_key"),
                     entry.get("requires_flag"), entry.get("limit_kind")) is None:
            return False
    return True


def role_row(conn, org_id, role_id):
    role = conn.execute("""
        SELECT r.id, r.name, r.description, r.scope_rule::text AS scope_rule, r.branch_id, r.created_at,
               r.archived_at, b.name AS branch
        FROM org_roles r LEFT JOIN org_branches b ON b.id = r.branch_id
        WHERE r.org_id = %s AND r.id = %s
        """, (org_id, role_id)).fetchone()
    if role is None:
        return None
    role["permissions"] = conn.execute("""
        SELECT p.key, p.module, p.feature, p.action, p.description, p.risk, rp.scope::text AS scope,
               rp.condition_key, rp.requires_flag::text AS requires_flag, rp.limit_kind::text AS limit_kind,
               rp.legacy
        FROM org_role_permissions rp JOIN permissions p ON p.id = rp.permission_id
        WHERE rp.role_id = %s ORDER BY p.id
        """, (role_id,)).fetchall()
    role["member_count"] = conn.execute("""
        SELECT count(*) FROM org_member_roles mr JOIN org_members m ON m.id = mr.member_id
        WHERE mr.role_id = %s AND mr.revoked_at IS NULL AND mr.valid_from <= now()
          AND (mr.valid_until IS NULL OR mr.valid_until > now()) AND m.status = 'active'
        """, (role_id,)).fetchone()["count"]
    return role


def role_history(conn, org_id, role_id):
    return conn.execute("""
        SELECT a.id, a.occurred_at, a.action, a.metadata, u.full_name AS actor_name
        FROM audit_log a LEFT JOIN users u ON u.id = a.actor_user_id
        WHERE a.entity_type = 'org_role' AND a.entity_id = %s
          AND (a.on_behalf_of_org_id = %s OR a.actor_user_id IN (SELECT user_id FROM org_members WHERE org_id = %s))
        ORDER BY a.occurred_at DESC, a.id DESC LIMIT 100
        """, (role_id, org_id, org_id)).fetchall()


def affected_members(conn, org_id, role_id):
    return conn.execute("""
        SELECT DISTINCT m.id, u.full_name AS name, mr.branch_id, b.name AS branch
        FROM org_member_roles mr JOIN org_members m ON m.id = mr.member_id
        JOIN users u ON u.id = m.user_id
        LEFT JOIN org_branches b ON b.id = mr.branch_id
        WHERE mr.role_id = %s AND mr.org_id = %s AND mr.revoked_at IS NULL
          AND mr.valid_from <= now() AND (mr.valid_until IS NULL OR mr.valid_until > now())
          AND m.status = 'active'
        ORDER BY u.full_name, m.id
        """, (role_id, org_id)).fetchall()


def summary(conn, grants):
    """A plain-language sentence built from the catalog descriptions."""
    if not grants:
        return "This role can do nothing yet."
    entries = catalog(conn, [g["key"] for g in grants])
    parts = []
    for grant in grants:
        entry = entries.get(grant["key"])
        if entry is None:
            continue
        where = {"own": "their own", "branch": "their branch", "organization": "the company"}.get(grant["scope"], "")
        parts.append(f"{entry['description'].rstrip('.')} in {where}" if where else entry["description"].rstrip("."))
    text = "; ".join(parts[:8])
    if len(parts) > 8:
        text += f"; and {len(parts) - 8} more"
    return "Can " + text[0].lower() + text[1:] + "."


def who_has(conn, org_id, key):
    """Roles and people who hold a permission, including the owner and direct overrides."""
    perm = conn.execute("SELECT id, owner_only FROM permissions WHERE key = %s AND module IS NOT NULL", (key,)).fetchone()
    if perm is None:
        return None
    roles = conn.execute("""
        SELECT r.id, r.name, rp.scope::text AS scope, rp.condition_key, count(DISTINCT mr.member_id) AS members
        FROM org_role_permissions rp
        JOIN org_roles r ON r.id = rp.role_id AND r.org_id = %s AND r.archived_at IS NULL
        LEFT JOIN org_member_roles mr ON mr.role_id = r.id AND mr.revoked_at IS NULL
          AND mr.valid_from <= now() AND (mr.valid_until IS NULL OR mr.valid_until > now())
        WHERE rp.permission_id = %s
        GROUP BY r.id, r.name, rp.scope, rp.condition_key ORDER BY r.name
        """, (org_id, perm["id"])).fetchall()
    people = conn.execute("""
        SELECT DISTINCT m.id AS member_id, u.full_name AS name, r.name AS role_name,
               mr.branch_id, b.name AS branch, rp.scope::text AS scope
        FROM org_role_permissions rp
        JOIN org_roles r ON r.id = rp.role_id AND r.org_id = %s AND r.archived_at IS NULL
        JOIN org_member_roles mr ON mr.role_id = r.id AND mr.revoked_at IS NULL
          AND mr.valid_from <= now() AND (mr.valid_until IS NULL OR mr.valid_until > now())
        JOIN org_members m ON m.id = mr.member_id AND m.status = 'active'
        JOIN users u ON u.id = m.user_id
        LEFT JOIN org_branches b ON b.id = mr.branch_id
        WHERE rp.permission_id = %s
        ORDER BY u.full_name, m.id
        """, (org_id, perm["id"])).fetchall()
    owner = conn.execute("""
        SELECT m.id AS member_id, u.full_name AS name, 'Owner' AS role_name, NULL::uuid AS branch_id,
               NULL::text AS branch, 'organization' AS scope
        FROM organizations o JOIN org_members m ON m.org_id = o.id AND m.user_id = o.owner_user_id
        JOIN users u ON u.id = m.user_id
        WHERE o.id = %s AND m.status = 'active'
        """, (org_id,)).fetchone()
    if owner:
        people = [owner, *[p for p in people if p["member_id"] != owner["member_id"]]]
    overrides = conn.execute("""
        SELECT m.id AS member_id, u.full_name AS name, 'Direct grant' AS role_name, x.branch_id,
               b.name AS branch, x.scope::text AS scope
        FROM org_member_permission_overrides x
        JOIN org_members m ON m.id = x.member_id AND m.status = 'active'
        JOIN users u ON u.id = m.user_id
        LEFT JOIN org_branches b ON b.id = x.branch_id
        WHERE x.org_id = %s AND x.permission_id = %s AND x.effect = 'allow'
          AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until > now())
        ORDER BY u.full_name
        """, (org_id, perm["id"])).fetchall()
    return {"key": key, "roles": roles, "members": [*people, *overrides]}