"""Company audit log: filters and a permission-gated, rate-limited, audited export (flow v3, 10.17 and 19.13).

What a person sees is the union of: their own actions (org.audit.own.view), and each category they hold the key for
(activity, payments, security; migration 0020). Branch-scoped keys show only people from the holder's branches.
"""
import csv
import io
from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from modules.rbac import keys as k
from modules.workspace.access import Context, missing, org_grant, require_org
from modules.workspace.common import audit, consume_step_up, membership
from modules.workspace.contract_access import hidden_deal_ids
from modules.workspace.schemas import Input
from modules.workspace.team_admin import require_proof

from .common import member_branches, setting_values

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["company audit"])
# The export is logged and capped per day below, which is what these conditions promise.
EXPORT_CONDITIONS = ("logged_rate_limited", "logged_and_rate_limited")
COLUMNS = ("occurred_at", "category", "action", "actor", "actor_capacity", "entity_type", "entity_id", "deal_id", "details")
SELECT = """
SELECT a.id,a.occurred_at,fn_audit_category(a.action) AS category,a.action,a.entity_type,a.entity_id,a.deal_id,
       a.actor_user_id,u.full_name AS actor_name,a.actor_capacity::text AS actor_capacity,a.metadata
FROM audit_log a LEFT JOIN users u ON u.id=a.actor_user_id"""


class ExportRequest(Input):
    category: str | None = None
    action: str | None = None
    actor_id: UUID | None = None
    entity_type: str | None = None
    deal_id: UUID | None = None
    q: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    step_up_event_id: UUID | None = None


def granted_categories(conn, uid, org_id):
    """{category key: grant} the caller may see. A limiting condition (payments_only) maps the grant to its category."""
    limits = {r["condition_key"]: r["category_key"] for r in conn.execute(
        "SELECT condition_key, category_key FROM audit_condition_limits").fetchall()}
    harmless = tuple(r["key"] for r in conn.execute("SELECT key FROM permission_conditions").fetchall()
                     if r["key"] not in limits)
    found = {}
    for cat in conn.execute("SELECT key,view_permission FROM audit_categories ORDER BY sort_order").fetchall():
        grant = org_grant(conn, uid, org_id, cat["view_permission"], collection=True, conditions=harmless)
        if grant:
            found[cat["key"]] = grant
            continue
        for condition, target in limits.items():
            narrowed = org_grant(conn, uid, org_id, cat["view_permission"], collection=True, conditions=(condition,))
            if narrowed and target not in found:
                found[target] = narrowed
                break
    return found


def visible_clause(conn, uid, org_id):
    """(sql, params) limiting audit_log rows to what the caller may see. 404 when they may see nothing."""
    member = membership(conn, uid, org_id)
    parts, params = [], []
    if org_grant(conn, uid, org_id, k.ORG_AUDIT_OWN_VIEW, collection=True, owners=(member["id"],)):
        parts.append("a.actor_user_id=%s")
        params.append(uid)
    for key, grant in granted_categories(conn, uid, org_id).items():
        if grant["scope"] == "branch":
            parts.append("(fn_audit_category(a.action)=%s AND a.actor_user_id IN "
                         "(SELECT m.user_id FROM org_members m WHERE m.org_id=%s AND m.home_branch_id=ANY(%s)))")
            params += [key, org_id, member_branches(conn, member["id"], member["home_branch_id"])]
        else:
            parts.append("fn_audit_category(a.action)=%s")
            params.append(key)
    if not parts:
        raise missing()
    scope = "(a.on_behalf_of_org_id=%s OR a.deal_id IN (SELECT id FROM deals WHERE org_id=%s))"
    return f"{scope} AND ({' OR '.join(parts)})", [org_id, org_id, *params]


def categories_for(conn, uid, org_id):
    granted = granted_categories(conn, uid, org_id)
    return [c for c in conn.execute("SELECT key,label FROM audit_categories ORDER BY sort_order").fetchall()
            if c["key"] in granted]

def filter_clause(*, category, action, actor_id, entity_type, deal_id, q, date_from, date_to):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "The start date cannot be after the end date.")
    sql, params = "", []
    if category:
        sql += " AND fn_audit_category(a.action)=%s"
        params.append(category)
    if action:
        sql += " AND a.action=%s"
        params.append(action)
    if actor_id:
        sql += " AND a.actor_user_id=%s"
        params.append(actor_id)
    if entity_type:
        sql += " AND a.entity_type=%s"
        params.append(entity_type)
    if deal_id:
        sql += " AND a.deal_id=%s"
        params.append(deal_id)
    if q and q.strip():
        like = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += " AND (a.action ILIKE %s OR u.full_name ILIKE %s)"
        params += [like, like]
    if date_from:
        sql += " AND a.occurred_at >= %s"
        params.append(date_from)
    if date_to:
        sql += " AND a.occurred_at < %s"
        params.append(date_to + timedelta(days=1))
    return sql, params


@router.get("/audit-log")
def audit_entries(org_id: UUID, ctx: Context, category: str | None = None, action: str | None = None,
                  actor_id: UUID | None = None, entity_type: str | None = None, deal_id: UUID | None = None,
                  q: str | None = Query(None, max_length=100), date_from: date | None = None, date_to: date | None = None,
                  limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    visible, params = visible_clause(conn, uid, org_id)
    extra, extra_params = filter_clause(category=category, action=action, actor_id=actor_id, entity_type=entity_type,
                                        deal_id=deal_id, q=q, date_from=date_from, date_to=date_to)
    rows = conn.execute(f"{SELECT} WHERE {visible}{extra} ORDER BY a.occurred_at DESC, a.id DESC LIMIT %s OFFSET %s",
                        (*params, *extra_params, limit + 1, offset)).fetchall()
    hidden = set(hidden_deal_ids(conn, uid, org_id))
    for row in rows:  # a confidential contract's amounts can sit in the details of its entries
        if row["deal_id"] in hidden:
            row.pop("metadata")
    return {"entries": rows[:limit], "next_offset": offset + limit if len(rows) > limit else None}


@router.get("/audit-log/filters")
def audit_filters(org_id: UUID, ctx: Context):
    """Values for the filter controls, limited to what the caller can see."""
    conn, uid = ctx
    visible, params = visible_clause(conn, uid, org_id)
    recent = f"SELECT a.* FROM audit_log a WHERE {visible} ORDER BY a.id DESC LIMIT 5000"
    actions = [r["action"] for r in conn.execute(f"SELECT DISTINCT action FROM ({recent}) a ORDER BY action", params)]
    actors = conn.execute(f"""
        SELECT DISTINCT u.id, u.full_name AS name FROM ({recent}) a JOIN users u ON u.id=a.actor_user_id ORDER BY u.full_name
        """, params).fetchall()
    entity_types = [r["entity_type"] for r in conn.execute(
        f"SELECT DISTINCT entity_type FROM ({recent}) a ORDER BY entity_type", params)]
    can_export = org_grant(conn, uid, org_id, k.ORG_AUDIT_LOG_EXPORT, step_up_gap=True,
                           conditions=EXPORT_CONDITIONS) is not None
    return {"categories": [{"key": c["key"], "label": c["label"]} for c in categories_for(conn, uid, org_id)],
            "actions": actions, "actors": actors, "entity_types": entity_types, "can_export": can_export}


def safe_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@router.post("/audit-log/export")
def export_audit(org_id: UUID, data: ExportRequest, ctx: Context):
    conn, uid = ctx
    visible, params = visible_clause(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_AUDIT_LOG_EXPORT, step_up_gap=True, conditions=EXPORT_CONDITIONS)
    require_proof(data)
    settings = setting_values(conn, org_id)
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"audit-export:{org_id}",))
    today = conn.execute("""
        SELECT count(*) AS n FROM audit_log WHERE on_behalf_of_org_id=%s AND action='audit.exported'
          AND occurred_at > now() - interval '24 hours'
        """, (org_id,)).fetchone()["n"]
    if today >= settings["audit_export_daily_limit"]:
        raise HTTPException(429, "The daily limit for audit exports is reached. Try again tomorrow.")
    filters = data.model_dump(mode="json", exclude={"step_up_event_id"}, exclude_none=True)
    extra, extra_params = filter_clause(category=data.category, action=data.action, actor_id=data.actor_id,
                                        entity_type=data.entity_type, deal_id=data.deal_id, q=data.q,
                                        date_from=data.date_from, date_to=data.date_to)
    cap = settings["audit_export_max_rows"]
    rows = conn.execute(f"{SELECT} WHERE {visible}{extra} ORDER BY a.occurred_at DESC, a.id DESC LIMIT %s",
                        (*params, *extra_params, cap + 1)).fetchall()
    consume_step_up(conn, uid, data.step_up_event_id, "export_data", "organization", org_id)
    truncated = len(rows) > cap
    rows = rows[:cap]
    hidden = set(hidden_deal_ids(conn, uid, org_id))
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    for r in rows:
        writer.writerow([safe_cell(v) for v in (r["occurred_at"].isoformat(), r["category"], r["action"], r["actor_name"],
                                                r["actor_capacity"], r["entity_type"], r["entity_id"], r["deal_id"],
                                                None if r["deal_id"] in hidden else r["metadata"])])
    audit(conn, uid, "audit.exported", "organization", org_id, org_id=org_id,
          metadata={"filters": filters, "rows": len(rows), "truncated": truncated})
    stamp = conn.execute("SELECT to_char(now(), 'YYYYMMDD-HH24MI') AS s").fetchone()["s"]
    return {"filename": f"audit-log-{stamp}.csv", "content_type": "text/csv", "content": out.getvalue(),
            "row_count": len(rows), "truncated": truncated}
