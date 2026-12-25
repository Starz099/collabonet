import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException
from modules.rbac import keys as k
from modules.rbac.legacy import OLD_FOR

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
    """Expose current assigned scopes, not role names provided by a client."""
    uid=row["id"]
    brands=conn.execute("""SELECT DISTINCT m.org_id AS id,o.name,m.id AS member_id,r.name AS role,
       r.system_key AS role_key,r.id AS role_id,mr.branch_id,b.name AS branch
       FROM org_members m JOIN organizations o ON o.id=m.org_id AND o.status='active'
       JOIN org_member_roles mr ON mr.member_id=m.id AND mr.org_id=m.org_id AND mr.revoked_at IS NULL
        AND mr.valid_from<=now() AND (mr.valid_until IS NULL OR mr.valid_until>now())
       JOIN org_roles r ON r.id=mr.role_id AND r.archived_at IS NULL AND (r.org_id IS NULL OR r.org_id=m.org_id)
       LEFT JOIN org_branches b ON b.id=mr.branch_id AND b.org_id=m.org_id
       WHERE m.user_id=%s AND m.status='active' AND (mr.branch_id IS NULL OR b.status='active')""",(uid,)).fetchall()
    for w in brands:
        grants=conn.execute("""SELECT p.key AS permission_key,rp.scope,rp.condition_key,rp.requires_flag,rp.limit_kind,p.requires_step_up
          FROM org_role_permissions rp JOIN permissions p ON p.id=rp.permission_id
          WHERE rp.role_id=%s
          AND NOT EXISTS(SELECT 1 FROM org_member_permission_overrides x
             WHERE x.member_id=%s AND x.permission_id=rp.permission_id AND x.effect='deny'
             AND (x.valid_until IS NULL OR x.valid_until>now()) AND (x.branch_id IS NULL OR x.branch_id=%s OR %s::uuid IS NULL))""",
          (w["role_id"],w["member_id"],w["branch_id"],w["branch_id"])).fetchall()
        w.update(side="brand", permissions=grants)
    creators=conn.execute("""SELECT c.id,c.display_name AS name,'Creator (owner)' AS role,'creator' AS role_key,NULL::uuid AS manager_id
        FROM creators c WHERE c.owner_user_id=%s AND c.status='active'
        UNION ALL SELECT c.id,c.display_name,r.name,cm.preset::text,cm.id FROM creator_managers cm
        JOIN creators c ON c.id=cm.creator_id AND c.status='active'
        JOIN creator_roles r ON r.id=cm.role_id AND r.archived_at IS NULL AND (r.creator_id IS NULL OR r.creator_id=c.id)
        WHERE cm.manager_user_id=%s AND cm.status='active' AND cm.revoked_at IS NULL""",(uid,uid)).fetchall()
    for w in creators:
        if w["manager_id"]:
            grants=conn.execute("""SELECT DISTINCT v.permission_key,p.requires_step_up
                FROM v_creator_manager_permissions v JOIN permissions p ON p.key=v.permission_key
                WHERE v.manager_id=%s AND v.source='role' AND p.is_delegable
                AND NOT EXISTS(SELECT 1 FROM creator_manager_overrides x WHERE x.manager_id=v.manager_id
                    AND x.permission_id=p.id AND x.effect='deny' AND (x.valid_until IS NULL OR x.valid_until>now()))""",(w["manager_id"],)).fetchall()
        else:
            grants=conn.execute("SELECT key AS permission_key,requires_step_up FROM permissions WHERE side='creator' AND module IS NULL").fetchall()
        w.update(side="creator",permissions=grants)
    row["workspaces"]=brands+creators
    row["sides"]=list(dict.fromkeys(w["side"] for w in row["workspaces"]))
    for w in row["workspaces"]:
        w["can_inbox"]=any(
            g["permission_key"]==(OLD_FOR[k.ORG_INBOX_THREADS_VIEW] if w["side"]=="brand" else OLD_FOR[k.CREATOR_INBOX_THREADS_VIEW])
            and not g.get("requires_flag") and not g.get("limit_kind") and not g.get("requires_step_up")
            and g.get("condition_key") in (None,"own_engagements","view_only")
            and (g.get("scope") in (None,"organization") or w.get("branch_id"))
            for g in w["permissions"])
    row["inbox_sides"]=list(dict.fromkeys(w["side"] for w in row["workspaces"] if w["can_inbox"]))
    return row

def event(conn, thread_id, kind):
    conn.execute("INSERT INTO chat_outbox(thread_id,event_type) VALUES (%s,%s)", (thread_id,kind))

def throttle(conn, user_id):
    row = conn.execute("""INSERT INTO chat_rate_limits(user_id,bucket)
        VALUES (%s,date_trunc('minute',now())) ON CONFLICT(user_id,bucket)
        DO UPDATE SET count=chat_rate_limits.count+1 RETURNING count""", (user_id,)).fetchone()
    if row["count"] > 60:
        raise HTTPException(429, "Too many messaging actions; try again shortly")
