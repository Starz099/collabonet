"""Dashboard widgets by permission, and the setup checklist computed from real data.

Widgets, their metrics, the permission each needs and the checklist steps are rows in dashboard_widgets,
dashboard_widget_metrics and setup_checklist_items (migration 0020). The numbers come from fn_dashboard_metric
and fn_setup_check, scoped by the caller's own, branch or company-wide grant.
"""
from uuid import UUID

from fastapi import APIRouter

from modules.rbac import keys as k
from modules.rbac.engine import org_member
from modules.workspace.access import Context, org_grant, require_org
from modules.workspace.common import membership
from modules.workspace.contract_access import hidden_deal_ids

from .common import narrowest, scope_args

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["company dashboard"])


@router.get("/dashboard")
def dashboard(org_id: UUID, ctx: Context):
    conn, uid = ctx
    home = require_org(conn, uid, org_id, k.ORG_DASHBOARD_HOME_VIEW, collection=True)
    member = membership(conn, uid, org_id)
    currency = conn.execute("SELECT base_currency::text AS c FROM organizations WHERE id=%s", (org_id,)).fetchone()["c"]
    hidden = hidden_deal_ids(conn, uid, org_id)  # confidential contracts stay out of the money sums
    widgets = []
    for w in conn.execute("""
            SELECT * FROM dashboard_widgets WHERE %s=ANY(org_kinds) ORDER BY sort_order
            """, (home["org_kind"],)).fetchall():
        widget_grant = org_grant(conn, uid, org_id, w["permission_key"], collection=True, owners=(member["id"],))
        if widget_grant is None:
            continue
        metrics = []
        for m in conn.execute("SELECT * FROM dashboard_widget_metrics WHERE widget_key=%s ORDER BY sort_order",
                              (w["key"],)).fetchall():
            grants = [widget_grant]
            if m["permission_key"]:
                extra = org_grant(conn, uid, org_id, m["permission_key"], collection=True, owners=(member["id"],))
                if extra is None:
                    continue
                grants.append(extra)
            scope = narrowest(*grants)
            own, branches = scope_args(conn, scope, home)
            value = conn.execute("SELECT fn_dashboard_metric(%s,%s,%s,%s,%s,%s,%s) AS v",
                                 (org_id, m["metric_key"], uid, member["id"], own, branches, hidden)).fetchone()["v"]
            metrics.append({"key": m["metric_key"], "label": m["label"], "format": m["format"], "link": m["link"],
                            "scope": scope, "value": None if value is None else float(value)})
        if metrics:
            widgets.append({"key": w["key"], "label": w["label"], "description": w["description"], "link": w["link"],
                            "metrics": metrics})
    return {"currency": currency, "widgets": widgets}


@router.get("/setup-checklist")
def setup_checklist(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    me = org_member(conn, uid, org_id)
    items = []
    for item in conn.execute("SELECT * FROM setup_checklist_items WHERE %s=ANY(org_kinds) ORDER BY sort_order",
                             (me["org_kind"],)).fetchall():
        key = item["permission_key"]
        allowed = me["is_owner"] if key is None else org_grant(conn, uid, org_id, key, collection=True,
                                                                step_up_gap=True) is not None
        if not allowed:
            continue
        done = conn.execute("SELECT fn_setup_check(%s,%s) AS done", (org_id, item["key"])).fetchone()["done"]
        items.append({"key": item["key"], "label": item["label"], "hint": item["hint"], "link": item["link"],
                      "done": bool(done)})
    finished = sum(1 for i in items if i["done"])
    return {"items": items, "done_count": finished, "total": len(items), "complete": bool(items) and finished == len(items)}
