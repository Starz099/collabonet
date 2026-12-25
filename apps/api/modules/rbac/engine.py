"""Permission engine: the company check (8.2) and the creator check (8.3) of collabonet-flow-v3.

`org_grant` and `creator_grant` return the grant that allows the action, or None. `require_org` and
`require_creator` raise 404 instead, so a refusal never reveals that the resource exists.

Call-site arguments describe the resource and what the endpoint handles itself:
  branch      branch of the resource (None = company-wide resource)
  owners      member ids that make the resource the caller's "own" (owner, backup, participant, delegate)
  collection  listing: any grant counts at the grant's own branch; rows are filtered one by one after
  conditions  condition keys this endpoint enforces; a grant carrying any other condition does not count
  flag/limit  the flag or limit kind the endpoint checks; a grant needing another one does not count
  step_up     the endpoint consumes a fresh step-up proof for this action
  step_up_gap the endpoint does not verify step-up yet although the key needs it (tracked gap, see report)
"""
from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import HTTPException

from .legacy import LEGACY

SCOPES = ("own", "branch", "organization")  # narrow to wide
ACTIVE_ASSIGNMENT = ("mr.revoked_at IS NULL AND mr.valid_from<=now() "
                     "AND (mr.valid_until IS NULL OR mr.valid_until>now())")


def missing():
    return HTTPException(404, "Resource unavailable")


@dataclass(frozen=True)
class Permission:
    key: str
    side: str
    risk: int
    owner_only: bool
    requires_step_up: bool
    org_kinds: tuple[str, ...]
    allowed_scopes: tuple[str, ...]
    binding: bool = False  # permissions.is_binding: waits for the creator under Ask me first


_CACHE: dict[str, Permission] = {}  # the catalog only changes through migrations


def permission(conn, key: str) -> Permission:
    """Catalog entry of a new key. Old three-part keys and typos are programming errors."""
    if key not in _CACHE:
        row = conn.execute("""
            SELECT key, side::text, risk, owner_only, requires_step_up, org_kinds, allowed_scopes::text[], is_binding
            FROM permissions WHERE key=%s AND module IS NOT NULL
            """, (key,)).fetchone()
        if row is None:
            raise ValueError(f"Unknown permission key: {key}")
        values = list(row.values()) if isinstance(row, dict) else list(row)
        values[5], values[6] = tuple(values[5]), tuple(values[6])
        _CACHE[key] = Permission(*values)
    return _CACHE[key]


def _keys(key: str) -> tuple[list[str], dict[str, str | None]]:
    """Keys whose grants count for `key`, and the scope cap of each old one."""
    caps = {old: cap for old, cap in LEGACY.get(key, ())}
    return [key, *caps], caps


def _clamp(scope: str, allowed: tuple[str, ...]) -> str | None:
    """A grant never reaches wider than the permission allows. None: no allowed scope is this narrow."""
    if not allowed or scope in allowed:
        return scope
    narrower = [s for s in allowed if SCOPES.index(s) <= SCOPES.index(scope)]
    return max(narrower, key=SCOPES.index) if narrower else None


def _step_up_ok(perm: Permission, step_up: bool, step_up_gap: bool) -> bool:
    return not perm.requires_step_up or step_up or step_up_gap


# ======================================================================================== company side
def org_member(conn, user_id, org_id):
    """The caller's active membership with authority, owner status and company kind. None: no access."""
    return conn.execute("""
        SELECT m.id AS member_id, m.home_branch_id, o.kind::text AS org_kind,
               a.is_authorized_signatory, a.is_funder, a.approval_limit, a.signing_limit, a.release_limit,
               a.spend_limit, a.member_id AS authority_member_id,
               o.owner_user_id = m.user_id AS is_owner
        FROM org_members m
        JOIN organizations o ON o.id=m.org_id AND o.status='active'
        JOIN users u ON u.id=m.user_id AND u.status='active' AND u.deleted_at IS NULL
        LEFT JOIN org_member_authority a ON a.member_id=m.id
        WHERE m.user_id=%s AND m.org_id=%s AND m.status='active'
        """, (user_id, org_id)).fetchone()


def _org_candidates(conn, member_id, keys, allow_overrides):
    # Company-wide grants first, then unconditioned and unlimited ones: the least restrictive grant wins.
    return conn.execute("""
        SELECT * FROM (
        SELECT v.permission_key, v.role_branch_id, v.role_name, v.scope::text AS scope, v.condition_key,
               v.requires_flag::text AS requires_flag, v.limit_kind::text AS limit_kind, 'role' AS via, v.legacy
        FROM v_org_member_permissions v
        LEFT JOIN org_branches b ON b.id=v.role_branch_id AND b.org_id=v.org_id
        WHERE v.member_id=%(member)s AND v.permission_key=ANY(%(keys)s)
          AND (v.role_branch_id IS NULL OR b.status='active')
        UNION ALL
        SELECT p.key, x.branch_id, NULL, x.scope::text, NULL, NULL, NULL, 'override', false
        FROM org_member_permission_overrides x JOIN permissions p ON p.id=x.permission_id
        LEFT JOIN org_branches b ON b.id=x.branch_id AND b.org_id=x.org_id
        WHERE %(overrides)s AND x.member_id=%(member)s AND x.effect='allow' AND p.key=ANY(%(keys)s)
          AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now()) AND (x.branch_id IS NULL OR b.status='active')
        ) g
        ORDER BY (g.role_branch_id IS NULL) DESC, g.role_branch_id, (g.condition_key IS NULL) DESC,
                 (g.limit_kind IS NULL) DESC, g.role_name NULLS LAST
        """, {"member": member_id, "keys": keys, "overrides": allow_overrides}).fetchall()


def _denied_branches(conn, member_id, keys):
    """Branches with an unexpired deny override on the key. None in the set: denied everywhere."""
    return {row["branch_id"] for row in conn.execute("""
        SELECT x.branch_id FROM org_member_permission_overrides x JOIN permissions p ON p.id=x.permission_id
        WHERE x.member_id=%s AND x.effect='deny' AND p.key=ANY(%s) AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())
        """, (member_id, keys)).fetchall()}


def org_grant(conn, user_id, org_id, key, *, branch=None, owners=(), collection=False, conditions=(),
              flag=None, limit=None, step_up=False, step_up_gap=False, allow_overrides=True):
    perm = permission(conn, key)
    if perm.side != "org":
        raise ValueError(f"{key} is not a company permission")
    me = org_member(conn, user_id, org_id)
    if me is None or me["org_kind"] not in perm.org_kinds:
        return None
    if me["is_owner"]:
        # Owner: every permission company-wide, every flag, no limits. Step-up still applies (8.2 step 3).
        if not _step_up_ok(perm, step_up, step_up_gap):
            return None
        return {**me, "key": key, "owner": True, "via": "owner", "role_branch_id": None, "role_name": "Owner",
                "scope": "organization", "condition_key": None, "requires_flag": None, "limit_kind": None}
    if perm.owner_only or not _step_up_ok(perm, step_up, step_up_gap):
        return None
    keys, caps = _keys(key)
    denied = _denied_branches(conn, me["member_id"], keys)
    if None in denied:
        return None
    for grant in _org_candidates(conn, me["member_id"], keys, allow_overrides):
        role_branch = grant["role_branch_id"]
        target = role_branch if collection else branch
        if role_branch and target != role_branch:
            continue
        scope = grant["scope"]
        if grant["permission_key"] == key:
            if not grant.get("legacy"):
                scope = _clamp(scope, perm.allowed_scopes)
        elif caps.get(grant["permission_key"]) == "own":
            scope = "own"
        if scope is None or scope == "branch" and not role_branch:
            continue
        if scope == "own" and me["member_id"] not in owners:
            continue
        if grant["condition_key"] is not None and grant["condition_key"] not in conditions:
            continue
        if grant["requires_flag"] not in (None, flag) or grant["limit_kind"] not in (None, limit):
            continue
        if grant["requires_flag"] == "authorized_signatory" and not me["is_authorized_signatory"]:
            continue
        if grant["requires_flag"] == "funder" and not me["is_funder"]:
            continue
        if target in denied:
            continue
        return {**me, **grant, "key": key, "owner": False, "scope": scope}
    return None


def require_org(*args, **kwargs):
    grant = org_grant(*args, **kwargs)
    if grant is None:
        raise missing()
    return grant


# ======================================================================================== creator side
def creator_grant(conn, user_id, creator_id, key, *, deal_id=None, item_key=None, step_up=False,
                  step_up_gap=False, allow_overrides=True):
    perm = permission(conn, key)
    if perm.side != "creator":
        raise ValueError(f"{key} is not a creator permission")
    creator = conn.execute("""
        SELECT c.id, c.owner_user_id FROM creators c JOIN users u ON u.id=c.owner_user_id
        WHERE c.id=%s AND c.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (creator_id,)).fetchone()
    if creator is None:
        return None
    if creator["owner_user_id"] == user_id:
        if not _step_up_ok(perm, step_up, step_up_gap):
            return None
        return {**creator, "key": key, "owner": True, "manager_id": None, "ask_me_first": False, "via": "owner"}
    if perm.owner_only or not _step_up_ok(perm, step_up, step_up_gap):
        return None
    keys, _caps = _keys(key)
    manager = conn.execute("""
        SELECT cm.id AS manager_id, cm.ask_me_first, cm.delegated_signing_enabled,
               cm.delegated_signing_cap, cm.delegated_signing_currency,
               CASE WHEN EXISTS (SELECT 1 FROM creator_role_permissions rp JOIN permissions p ON p.id=rp.permission_id
                                 WHERE rp.role_id=r.id AND p.key=ANY(%(keys)s)) THEN 'role' ELSE 'override' END AS via
        FROM creator_managers cm
        JOIN creator_roles r ON r.id=cm.role_id AND r.archived_at IS NULL AND r.creator_id=cm.creator_id
        WHERE cm.creator_id=%(creator)s AND cm.manager_user_id=%(user)s AND cm.status='active' AND cm.revoked_at IS NULL
          AND (cm.access_ends_at IS NULL OR cm.access_ends_at>now())
          AND (EXISTS (SELECT 1 FROM creator_role_permissions rp JOIN permissions p ON p.id=rp.permission_id
                       WHERE rp.role_id=r.id AND p.key=ANY(%(keys)s) AND p.is_delegable)
            OR %(overrides)s AND EXISTS (SELECT 1 FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
              WHERE x.manager_id=cm.id AND p.key=ANY(%(keys)s) AND p.is_delegable AND x.effect='allow'
                AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now()) AND (x.deal_id IS NULL OR x.deal_id=%(deal)s)
                AND (x.item_key IS NULL OR x.item_key=%(item)s) AND x.cap_amount IS NULL))
          AND NOT EXISTS (SELECT 1 FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
            WHERE x.manager_id=cm.id AND p.key=ANY(%(keys)s) AND x.effect='deny'
              AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now()) AND (x.deal_id IS NULL OR x.deal_id=%(deal)s)
              AND (x.item_key IS NULL OR x.item_key=%(item)s))
        """, {"keys": keys, "creator": creator_id, "user": user_id, "deal": deal_id, "item": item_key,
              "overrides": allow_overrides}).fetchone()
    return {**creator, **manager, "key": key, "owner": False} if manager else None


def is_creator_manager(conn, user_id, creator_id):
    return conn.execute("""
        SELECT 1 FROM creator_managers WHERE creator_id=%s AND manager_user_id=%s AND status='active'
          AND revoked_at IS NULL AND (access_ends_at IS NULL OR access_ends_at>now())
        """, (creator_id, user_id)).fetchone() is not None


def require_creator(conn, user_id, creator_id, key, **kwargs):
    """Like creator_grant, but refuses. A manager asking for a creator-only action gets 403 (they already know
    the creator), and a binding action waits for the creator when Ask me first is on (8.3 steps 3 and 8)."""
    grant = creator_grant(conn, user_id, creator_id, key, **kwargs)
    if grant is None:
        if permission(conn, key).owner_only and is_creator_manager(conn, user_id, creator_id):
            raise HTTPException(403, "Only the creator can do this")
        raise missing()
    if grant["manager_id"] and grant["ask_me_first"] and permission(conn, key).binding:
        approved = APPROVED_ACTION.get()
        if approved is None or approved != (grant["manager_id"], key):
            raise AskMeFirst(grant, key)
    return grant


class AskMeFirst(HTTPException):
    """A binding manager action while Ask me first is on. Unhandled it is a 403; the manager action
    queue (modules/workspace/manager_actions.py) catches it and stores the request for the creator."""

    def __init__(self, grant, key):
        super().__init__(403, "The creator must confirm this action")
        self.grant, self.key = grant, key


# Set only while an approved queued action is replayed: (manager_id, permission key) it may pass.
APPROVED_ACTION: ContextVar[tuple | None] = ContextVar("approved_manager_action", default=None)


# ======================================================================================== effective view
def _catalog(conn, side, kind=None):
    return conn.execute("""
        SELECT key, owner_only, requires_step_up, allowed_scopes::text[] AS allowed_scopes FROM permissions
        WHERE side=%s::perm_side AND module IS NOT NULL AND (%s::text IS NULL OR %s::text = ANY(org_kinds))
        ORDER BY id
        """, (side, kind, kind)).fetchall()


def _sources():
    """old key -> [(new key, cap)]"""
    out: dict[str, list[tuple[str, str | None]]] = {}
    for new, olds in LEGACY.items():
        for old, cap in olds:
            out.setdefault(old, []).append((new, cap))
    return out


def effective_permissions(conn, user_id, workspace_id):
    """What the caller holds in one workspace (a company or a creator), as new keys with scope and limits.

    Row filters (own items, conditions, amounts) still apply per action; this is the menu, not the decision.
    Returns None when the caller has no access to the workspace.
    """
    me = org_member(conn, user_id, workspace_id)
    if me is not None:
        catalog = _catalog(conn, "org", me["org_kind"])
        head = {"workspace": workspace_id, "side": "org", "kind": me["org_kind"], "owner": me["is_owner"]}
        if me["is_owner"]:
            return {**head, "permissions": [
                {"key": p["key"], "scope": "organization", "branch_id": None, "condition_key": None,
                 "requires_flag": None, "limit_kind": None, "requires_step_up": p["requires_step_up"], "via": "owner"}
                for p in catalog]}
        by_key = {p["key"]: p for p in catalog if not p["owner_only"]}
        sources = _sources()
        grants = _org_candidates(conn, me["member_id"], list(by_key) + list(sources), True)
        denied: dict[str, set] = {}
        for row in conn.execute("""
            SELECT p.key, x.branch_id FROM org_member_permission_overrides x JOIN permissions p ON p.id=x.permission_id
            WHERE x.member_id=%s AND x.effect='deny' AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())
            """, (me["member_id"],)).fetchall():
            for key in [row["key"], *(new for new, _ in sources.get(row["key"], ()))]:
                denied.setdefault(key, set()).add(row["branch_id"])
        out, seen = [], set()
        for grant in grants:
            targets = ([(grant["permission_key"], None)] if grant["permission_key"] in by_key
                       else sources.get(grant["permission_key"], []))
            for key, cap in targets:
                perm = by_key.get(key)
                if perm is None:
                    continue
                scope = (_clamp(grant["scope"], tuple(perm["allowed_scopes"]))
                         if key == grant["permission_key"] and not grant.get("legacy")
                         else "own" if cap == "own" else grant["scope"])
                blocked = denied.get(key, set())
                if scope is None or None in blocked or grant["role_branch_id"] in blocked:
                    continue
                entry = {"key": key, "scope": scope, "branch_id": grant["role_branch_id"],
                         "condition_key": grant["condition_key"], "requires_flag": grant["requires_flag"],
                         "limit_kind": grant["limit_kind"], "requires_step_up": perm["requires_step_up"],
                         "via": grant["via"]}
                marker = tuple(entry.values())
                if marker not in seen:
                    seen.add(marker)
                    out.append(entry)
        order = {key: i for i, key in enumerate(by_key)}
        return {**head, "permissions": sorted(out, key=lambda e: order[e["key"]])}

    creator = conn.execute("""
        SELECT c.id, c.owner_user_id = %s AS is_owner FROM creators c JOIN users u ON u.id=c.owner_user_id
        WHERE c.id=%s AND c.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (user_id, workspace_id)).fetchone()
    if creator is None:
        return None
    catalog = _catalog(conn, "creator")
    head = {"workspace": workspace_id, "side": "creator", "kind": None, "owner": creator["is_owner"]}
    if creator["is_owner"]:
        return {**head, "permissions": [{"key": p["key"], "deal_id": None, "requires_step_up": p["requires_step_up"],
                                         "via": "owner"} for p in catalog]}
    manager = conn.execute("""
        SELECT cm.id, cm.role_id FROM creator_managers cm
        JOIN creator_roles r ON r.id=cm.role_id AND r.archived_at IS NULL AND r.creator_id=cm.creator_id
        WHERE cm.creator_id=%s AND cm.manager_user_id=%s AND cm.status='active' AND cm.revoked_at IS NULL
          AND (cm.access_ends_at IS NULL OR cm.access_ends_at>now())
        """, (workspace_id, user_id)).fetchone()
    if manager is None:
        return None
    rows = conn.execute("""
        SELECT p.key, NULL::uuid AS deal_id, 'role' AS via FROM creator_role_permissions rp
        JOIN permissions p ON p.id=rp.permission_id WHERE rp.role_id=%(role)s AND p.is_delegable
        UNION ALL
        SELECT p.key, x.deal_id, 'override' FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
        WHERE x.manager_id=%(manager)s AND x.effect='allow' AND p.is_delegable AND x.cap_amount IS NULL
          AND x.item_key IS NULL AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())
        """, {"role": manager["role_id"], "manager": manager["id"]}).fetchall()
    denied = {row["key"] for row in conn.execute("""
        SELECT p.key FROM creator_manager_overrides x JOIN permissions p ON p.id=x.permission_id
        WHERE x.manager_id=%s AND x.effect='deny' AND x.deal_id IS NULL AND x.item_key IS NULL
          AND x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())
        """, (manager["id"],)).fetchall()}
    by_key = {p["key"]: p for p in catalog if not p["owner_only"]}
    sources = _sources()
    held: dict[tuple, dict] = {}
    for row in rows:
        if row["key"] in denied:
            continue
        for key in ([row["key"]] if row["key"] in by_key else [new for new, _ in sources.get(row["key"], ())]):
            if key in by_key and key not in denied:
                held.setdefault((key, row["deal_id"]), {"key": key, "deal_id": row["deal_id"],
                                                        "requires_step_up": by_key[key]["requires_step_up"],
                                                        "via": row["via"]})
    order = {key: i for i, key in enumerate(by_key)}
    return {**head, "permissions": sorted(held.values(), key=lambda e: (order[e["key"]], str(e["deal_id"])))}
