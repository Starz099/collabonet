"""Fail closed: active, explicitly assigned participants only, with live permission checks.
Privileged non-participant read, and scoped override grants, require a later audited access flow.
"""
from fastapi import HTTPException

def allowed(conn, thread_id, user_id, write=False):
    row = conn.execute("""
      SELECT p.*, t.org_id, t.creator_id, t.other_creator_id, t.thread_type,
             t.archived_at, u.full_name
      FROM chat_participants p JOIN chat_threads t ON t.id=p.thread_id
      JOIN users u ON u.id=p.user_id
      WHERE p.thread_id=%s AND p.user_id=%s AND p.removed_at IS NULL
        AND u.status='active' AND u.deleted_at IS NULL
        AND EXISTS(SELECT 1 FROM chat_thread_origins o WHERE o.thread_id=t.id)
    """, (thread_id,user_id)).fetchone()
    if not row or (write and row["archived_at"]):
        return None
    if row["side"] == "brand":
        key = "brand.chat.participate" if write else "brand.chat.view"
        ok = conn.execute("""SELECT 1 FROM v_org_member_permissions v
          JOIN organizations o ON o.id=v.org_id AND o.status='active'
          LEFT JOIN org_branches b ON b.id=v.role_branch_id AND b.org_id=v.org_id
          WHERE v.member_id=%s AND v.user_id=%s AND v.org_id=%s
          AND (v.role_branch_id IS NULL OR b.status='active')
          AND NOT v.requires_step_up AND v.permission_key=%s AND v.requires_flag IS NULL AND v.limit_kind IS NULL
          AND (v.condition_key IS NULL OR v.condition_key IN ('own_engagements','view_only'))
          AND ((v.role_branch_id IS NULL AND v.scope='organization') OR v.role_branch_id=%s)
          AND NOT EXISTS(SELECT 1 FROM org_member_permission_overrides x JOIN permissions k ON k.id=x.permission_id
             WHERE x.member_id=v.member_id AND k.key=v.permission_key AND x.effect='deny'
             AND (x.valid_until IS NULL OR x.valid_until>now()) AND (x.branch_id IS NULL OR x.branch_id=%s))
          LIMIT 1""", (row["org_member_id"],user_id,row["org_id"],key,row["branch_id"],row["branch_id"])).fetchone()
        return row if ok else None
    key = "creator.chat.send" if write else "creator.chat.read"
    if row["creator_manager_id"]:
        ok = conn.execute("""SELECT 1 FROM v_creator_manager_permissions v
          JOIN creator_managers cm ON cm.id=v.manager_id
          JOIN creators c ON c.id=cm.creator_id AND c.status='active'
          JOIN creator_roles cr ON cr.id=cm.role_id AND cr.archived_at IS NULL AND (cr.creator_id IS NULL OR cr.creator_id=c.id)
          JOIN permissions perm ON perm.key=v.permission_key AND perm.is_delegable AND NOT perm.requires_step_up
          WHERE v.manager_id=%s AND v.manager_user_id=%s AND v.creator_id IN (%s,%s)
          AND v.permission_key=%s AND v.deal_id IS NULL AND v.source='role'
          AND NOT EXISTS(SELECT 1 FROM creator_manager_overrides x JOIN permissions k ON k.id=x.permission_id
             WHERE x.manager_id=v.manager_id AND k.key=v.permission_key AND x.effect='deny'
             AND (x.valid_until IS NULL OR x.valid_until>now()))
          LIMIT 1""",(row["creator_manager_id"],user_id,row["creator_id"],row["other_creator_id"],key)).fetchone()
    else:
        ok = conn.execute("SELECT 1 FROM creators WHERE owner_user_id=%s AND status='active' AND id IN (%s,%s)",
                          (user_id,row["creator_id"],row["other_creator_id"])).fetchone()
    return row if ok else None

def require(conn, thread_id, user_id, write=False):
    row = allowed(conn,thread_id,user_id,write)
    if row is None:
        raise HTTPException(404, "Conversation unavailable")
    return row
