"""Agency helpers shared by the talent, visibility and campaign routers, and the agency dashboard.

Day counts come from the agency_rules table and dashboard labels from agency_dashboard_metrics (migration 0120).
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException

from modules.rbac import keys as k
from modules.company.common import narrowest, scope_args

from .access import Context, org_grant, require_org
from .common import membership

router = APIRouter(prefix="/api/v1/organizations/{org_id}/agency", tags=["agency"])


def rule(conn, key):
    """A number from agency_rules."""
    return conn.execute("SELECT value FROM agency_rules WHERE key=%s", (key,)).fetchone()["value"]


def verified_agency(conn, org_id):
    """Only verified agencies may search creators or see brands. A fake agency could otherwise harvest data."""
    row = conn.execute("SELECT verification_status::text AS v FROM organizations WHERE id=%s AND kind='agency'",
                       (org_id,)).fetchone()
    if row is None or row["v"] != "verified":
        raise HTTPException(403, "Your agency must be verified before it can do this.")


def branch_filter(conn, grant):
    """Branch ids a branch-scoped grant is limited to, or None for the whole agency."""
    own, branches = scope_args(conn, grant["scope"], grant)
    return None if branches is None and not own else (branches or [])


def expire_stale(conn):
    """Close requests and swaps nobody answered in time. Cheap and idempotent, so reads call it first."""
    conn.execute("SELECT * FROM fn_expire_agency_requests()").fetchall()


def notice(conn, key):
    return conn.execute("SELECT text FROM agency_notices WHERE key=%s", (key,)).fetchone()["text"]


def agency_source(conn, deal):
    """Who sourced a deal and on what fee terms, for both parties (15A.2). None for a deal no agency sourced.
    conflict is true when the creator is also represented by that agency (15A.9)."""
    if not deal.get("source_mandate_id"):
        return None
    row = conn.execute("""
        SELECT m.id AS mandate_id, m.status, m.agency_org_id, ao.name AS agency_name, m.fee_payer, m.brand_fee_terms,
               m.creator_fee_percent,
               EXISTS (SELECT 1 FROM agency_representations r WHERE r.creator_id=%s AND r.agency_org_id=m.agency_org_id
                       AND r.status='active') AS conflict
        FROM agency_mandates m JOIN organizations ao ON ao.id=m.agency_org_id WHERE m.id=%s
        """, (deal["creator_id"], deal["source_mandate_id"])).fetchone()
    if row is not None and row["conflict"]:
        row["conflict_banner"] = notice(conn, "conflict_banner")
    return row


# ---------------------------------------------------------------- dashboard
def _count(conn, org_id, key, filters):
    queries = {
        "represented_creators": "SELECT count(*) AS n FROM agency_representations r "
                                "JOIN org_members sm ON sm.id=COALESCE(r.staffer_member_id,r.proposed_member_id) "
                                "WHERE r.agency_org_id=%(org)s AND r.status='active' "
                                "AND (%(branches)s::uuid[] IS NULL OR sm.home_branch_id=ANY(%(branches)s))",
        "requests_waiting": "SELECT count(*) AS n FROM agency_representations r "
                            "JOIN org_members sm ON sm.id=r.proposed_member_id "
                            "WHERE r.agency_org_id=%(org)s AND r.status='pending' "
                            "AND (%(branches)s::uuid[] IS NULL OR sm.home_branch_id=ANY(%(branches)s))",
        "swaps_waiting": "SELECT count(*) AS n FROM agency_representation_swaps s "
                         "JOIN agency_representations r ON r.id=s.representation_id "
                         "JOIN org_members sm ON sm.id=s.proposed_member_id "
                         "WHERE r.agency_org_id=%(org)s AND s.status='pending' "
                         "AND (%(branches)s::uuid[] IS NULL OR sm.home_branch_id=ANY(%(branches)s))",
        "creators_open": "SELECT count(*) AS n FROM creators c WHERE c.status='active' AND c.open_to_agencies "
                         "AND NOT EXISTS (SELECT 1 FROM agency_representations x "
                         "WHERE x.creator_id=c.id AND x.status='active')",
        "open_pitches": "SELECT count(*) AS n FROM agency_mandates m WHERE m.agency_org_id=%(org)s AND m.status='submitted'",
        "active_campaigns": "SELECT count(*) AS n FROM agency_mandates m WHERE m.agency_org_id=%(org)s AND m.status='active'",
        "creator_replies": "SELECT count(*) AS n FROM mandate_creators s JOIN agency_mandates m ON m.id=s.mandate_id "
                           "WHERE m.agency_org_id=%(org)s AND s.status='invited' AND s.expires_at>now()",
        "active_members": "SELECT count(*) AS n FROM org_members m WHERE m.org_id=%(org)s AND m.status='active' "
                          "AND (%(branches)s::uuid[] IS NULL OR m.home_branch_id=ANY(%(branches)s))",
    }
    query = queries.get(key)
    if query is None:
        return None
    return conn.execute(query, {"org": org_id, **filters}).fetchone()["n"]


@router.get("/dashboard")
def dashboard(org_id: UUID, ctx: Context):
    """The agency home: the numbers the caller's roles allow, each from the database."""
    conn, uid = ctx
    home = require_org(conn, uid, org_id, k.ORG_DASHBOARD_HOME_VIEW, collection=True)
    if home["org_kind"] != "agency":
        raise HTTPException(404, "Resource unavailable")
    member = membership(conn, uid, org_id)
    expire_stale(conn)
    metrics = []
    for row in conn.execute("SELECT * FROM agency_dashboard_metrics ORDER BY sort_order").fetchall():
        grant = org_grant(conn, uid, org_id, row["permission_key"], collection=True, owners=(member["id"],))
        if grant is None:
            continue
        scope = narrowest(grant)
        filters = {"branches": branch_filter(conn, grant)}
        value = _count(conn, org_id, row["key"], filters)
        if value is None:
            continue
        metrics.append({"key": row["key"], "label": row["label"], "link": row["link"], "scope": scope,
                        "value": value})
    org = conn.execute("""
        SELECT id, name, tagline, verification_status::text AS verification_status FROM organizations WHERE id=%s
        """, (org_id,)).fetchone()
    return {"organization": org, "verified": org["verification_status"] == "verified", "metrics": metrics}



