import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException
from modules.rbac import keys as k

@contextmanager
def connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise HTTPException(503, "Database not configured")
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=5) as conn:
        yield conn

def user(conn, subject):
    row = conn.execute("""SELECT id, full_name FROM users
        WHERE neon_auth_subject=%s AND status='active' AND deleted_at IS NULL""", (subject,)).fetchone()
    if not row:
        raise HTTPException(403, "Account not provisioned for messaging")
    return row

def account(conn, row):
    """Expose the caller's workspaces and effective permissions.

    A workspace exists because of an active membership (or creator ownership), never because of a
    role. Owners with zero roles are included, and so are members whose roles were all removed:
    they can sign in, see the workspace, and are told that they have no access yet.
    """
    from modules.rbac.engine import effective_permissions

    uid = row["id"]
    brands = conn.execute("""
        SELECT m.org_id AS id, o.name, o.kind::text AS kind, m.id AS member_id, o.owner_user_id = m.user_id AS is_owner
        FROM org_members m JOIN organizations o ON o.id = m.org_id AND o.status = 'active'
        WHERE m.user_id = %s AND m.status = 'active'
        ORDER BY o.name, m.id
        """, (uid,)).fetchall()
    for w in brands:
        assignments = conn.execute("""
            SELECT r.id, r.name, mr.branch_id, b.name AS branch, mr.valid_until
            FROM org_member_roles mr JOIN org_roles r ON r.id = mr.role_id AND r.archived_at IS NULL
            LEFT JOIN org_branches b ON b.id = mr.branch_id AND b.org_id = mr.org_id
            WHERE mr.member_id = %s AND mr.revoked_at IS NULL AND mr.valid_from <= now()
              AND (mr.valid_until IS NULL OR mr.valid_until > now())
              AND (mr.branch_id IS NULL OR b.status = 'active')
            ORDER BY r.name, r.id
            """, (w["member_id"],)).fetchall()
        effective = effective_permissions(conn, uid, w["id"])
        w["roles"] = [{"id": a["id"], "name": a["name"], "branch_id": a["branch_id"], "branch": a["branch"],
                       "valid_until": a["valid_until"]} for a in assignments]
        w["role"] = "Owner" if w["is_owner"] else (" + ".join(a["name"] for a in assignments) or "No access yet")
        w["role_key"] = None
        w["branch"] = assignments[0]["branch"] if assignments else None
        w["branch_id"] = assignments[0]["branch_id"] if assignments else None
        w["side"] = "brand"
        w["owner"] = w["is_owner"]
        w["permissions"] = [{"permission_key": p["key"], **{key: p[key] for key in
                            ("scope", "branch_id", "condition_key", "requires_flag", "limit_kind", "requires_step_up")}}
                           for p in (effective or {"permissions": []})["permissions"]]
        w["effective"] = (effective or {"permissions": []})["permissions"]

    creators = conn.execute("""
        SELECT c.id, c.display_name AS name, 'Creator (owner)' AS role, NULL::uuid AS manager_id,
               NULL::uuid AS role_id, true AS is_owner
        FROM creators c WHERE c.owner_user_id = %s AND c.status = 'active'
        UNION ALL
        SELECT c.id, c.display_name, r.name, cm.id, r.id, false
        FROM creator_managers cm
        JOIN creators c ON c.id = cm.creator_id AND c.status = 'active'
        JOIN creator_roles r ON r.id = cm.role_id AND r.archived_at IS NULL AND r.creator_id = c.id
        WHERE cm.manager_user_id = %s AND cm.status = 'active' AND cm.revoked_at IS NULL
          AND (cm.access_ends_at IS NULL OR cm.access_ends_at > now())
        """, (uid, uid)).fetchall()
    for w in creators:
        effective = effective_permissions(conn, uid, w["id"])
        w["side"] = "creator"
        w["role_key"] = "creator" if w["is_owner"] else None
        w["owner"] = w["is_owner"]
        w["permissions"] = [{"permission_key": p["key"], **{key: p[key] for key in
                            ("deal_id", "requires_step_up") if key in p}}
                           for p in (effective or {"permissions": []})["permissions"]]
        w["effective"] = (effective or {"permissions": []})["permissions"]

    row["workspaces"] = brands + creators
    row["sides"] = list(dict.fromkeys(w["side"] for w in row["workspaces"]))
    for w in row["workspaces"]:
        key = k.ORG_INBOX_THREADS_VIEW if w["side"] == "brand" else k.CREATOR_INBOX_THREADS_VIEW
        w["can_inbox"] = any(
            g["key"] == key and not g.get("requires_flag") and not g.get("limit_kind")
            and not g.get("requires_step_up") and g.get("condition_key") in (None, "own_engagements", "view_only")
            and (g.get("scope") in (None, "organization") or w.get("branch_id"))
            for g in w["effective"])
    row["inbox_sides"] = list(dict.fromkeys(w["side"] for w in row["workspaces"] if w["can_inbox"]))
    # Work waiting for this persona outside any workspace: invites to manage a creator (GET /me/manager-invites).
    from modules.workspace.creator_team import pending_invite_count
    row["pending_manager_invites"] = pending_invite_count(conn, uid)
    return row

def event(conn, thread_id, kind):
    conn.execute("INSERT INTO chat_outbox(thread_id,event_type) VALUES (%s,%s)", (thread_id,kind))

def throttle(conn, user_id):
    row = conn.execute("""INSERT INTO chat_rate_limits(user_id,bucket)
        VALUES (%s,date_trunc('minute',now())) ON CONFLICT(user_id,bucket)
        DO UPDATE SET count=chat_rate_limits.count+1 RETURNING count""", (user_id,)).fetchone()
    if row["count"] > 60:
        raise HTTPException(429, "Too many messaging actions; try again shortly")
