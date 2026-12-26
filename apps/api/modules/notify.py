"""Writes notifications. Recipients come from ownership (pass user ids) or from a permission (holders)."""
from modules.rbac.engine import org_grant


def notify(conn, user_ids, kind, title, *, body=None, org_id=None, creator_id=None, entity_type=None,
           entity_id=None, deal_id=None, deep_link=None, reason=None, dedupe_key=None):
    party = "brand" if org_id else ("creator" if creator_id else None)
    for user_id in dict.fromkeys(u for u in user_ids if u):
        conn.execute("""
            INSERT INTO notifications(recipient_user_id,context_party,org_id,creator_id,type,title,body,
                entity_type,entity_id,deal_id,deep_link,routed_reason,dedupe_key)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (recipient_user_id, dedupe_key) WHERE dedupe_key IS NOT NULL DO NOTHING
            """, (user_id, party, org_id, creator_id, kind, title, body, entity_type, entity_id, deal_id,
                  deep_link, reason, dedupe_key))


def member_users(conn, member_ids):
    return [r["user_id"] for r in conn.execute(
        "SELECT user_id FROM org_members WHERE id=ANY(%s) AND status='active'", (list(member_ids),)).fetchall()]


def holders(conn, org_id, key, *, branch=None, owners=()):
    """User ids of active members whose roles grant `key` here."""
    members = conn.execute("""
        SELECT m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (org_id,)).fetchall()
    return [m["user_id"] for m in members
            if org_grant(conn, m["user_id"], org_id, key, branch=branch, owners=owners, step_up_gap=True)]
