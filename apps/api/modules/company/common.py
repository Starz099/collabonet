"""Helpers shared by the company-centre routers (notifications, audit, settings, dashboard, owner)."""
from psycopg.types.json import Jsonb

from modules.workspace.access import missing

SCOPE_RANK = {"own": 0, "branch": 1, "organization": 2}


def narrowest(*grants):
    """The most restrictive scope among the grants (a metric needs both its widget's key and its own key)."""
    return min((g["scope"] for g in grants), key=lambda s: SCOPE_RANK.get(s, 0))


def member_branches(conn, member_id, home_branch_id):
    rows = conn.execute("""
        SELECT DISTINCT branch_id FROM org_member_roles WHERE member_id=%s AND branch_id IS NOT NULL
          AND revoked_at IS NULL AND valid_from<=now() AND (valid_until IS NULL OR valid_until>now())
        """, (member_id,)).fetchall()
    return sorted({r["branch_id"] for r in rows} | ({home_branch_id} if home_branch_id else set()))


def scope_args(conn, scope, grant):
    """(own_only, branch_ids) for a scope. (False, None) means the whole company."""
    if scope == "own":
        return True, None
    if scope == "branch":
        return False, member_branches(conn, grant["member_id"], grant["home_branch_id"])
    return False, None


def setting_values(conn, org_id):
    """Every setting for the company: stored value, or the default from the definition."""
    rows = conn.execute("""
        SELECT d.key, COALESCE(v.value, d.default_value) AS value FROM company_setting_definitions d
        LEFT JOIN company_setting_values v ON v.org_id=%s AND v.key=d.key
        """, (org_id,)).fetchall()
    return {r["key"]: r["value"] for r in rows}


def emit(conn, kind, org_id, *, owners=(), exclude=(), permission=None, branch_id=None, entity_type=None,
         entity_id=None, deal_id=None, payload=None):
    """Queue a notification event. The API turns it into notifications for the named owners and permission holders."""
    conn.execute("""
        INSERT INTO notification_outbox(type,org_id,branch_id,entity_type,entity_id,deal_id,owner_member_ids,
            exclude_member_ids,permission_key,payload)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (kind, org_id, branch_id, entity_type, entity_id, deal_id, list(owners), list(exclude), permission,
              Jsonb(payload or {})))


__all__ = ["emit", "member_branches", "missing", "narrowest", "scope_args", "setting_values"]
