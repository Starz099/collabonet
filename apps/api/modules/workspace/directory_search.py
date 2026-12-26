"""Creator directories that reuse the company Discover search: creator Network and agency Find Creators.

Both are the same search as Discover (discover_search.search) with a narrower set of public filters and a fixed
scope: creators who made themselves discoverable (Network), or who are open to agencies and have no agency yet
(agency talent). The page sees the same option lists, filter semantics (TRUE/FALSE/NULL, Strict/Flexible, Preferred),
advanced AND/OR, blocker and match details as Discover.

No rate, audience-demographic, ownership or outreach filter is allowed here. The scope is a fixed SQL fragment from
the calling module, never user text.
"""
from . import discover_search as ds

# Public creator facts a directory may filter on.
ALLOWED = ("genre", "platform", "city", "followers", "segment", "language", "verification", "account", "joined")
SORTS = ("relevant", "name", "er", "views", "size", "experience", "active", "joined")


def validate(filters, sort=None):
    """Reject filters a directory does not offer and keep Discover-only tabs/exclusions out of the query."""
    if filters.exclude or filters.hide_unavailable or filters.tab != "recommended":
        raise ValueError("This directory does not have tabs or exclusions")
    for leaf in ds.leaves(filters):
        for fid, flt in ds.REGISTRY.items():
            if flt.active(leaf) and fid not in ALLOWED:
                raise ValueError(f"The {fid} filter is not available here")
    bad = [v for v in filters.preferred if v not in ALLOWED]
    if bad:
        raise ValueError(f"Unknown filter: {bad[0]}")
    if sort is not None and sort not in SORTS:
        raise ValueError(f"Unknown sort: {sort}")
    return filters.model_copy(update={"tab": "recommended", "exclude": [], "hide_unavailable": False}), sort or "relevant"


def viewer(uid, org_id=None):
    return ds.Viewer(uid, org_id, None, None, "INR")


def run(conn, view, filters, *, scope, scope_params, sort=None, limit=24, offset=0):
    filters, sort = validate(filters, sort)
    return ds.search(conn, view, filters, sort=sort, limit=limit, offset=offset, scope=scope, scope_params=scope_params)


def options(conn, *, scope, scope_params):
    """The Discover option lists a directory can use, plus the allowed filter ids and sorts."""
    out = {}
    for row in conn.execute("""SELECT filter_id,value,label,min_value,max_value FROM discover_filter_options
                               WHERE filter_id=ANY(%s) ORDER BY filter_id,position,value""", (list(ALLOWED),)):
        entry = {"value": row["value"], "label": row["label"]}
        if row["min_value"] is not None or row["max_value"] is not None:
            entry |= {"min": row["min_value"], "max": row["max_value"]}
        out.setdefault(row["filter_id"], []).append(entry)
    out["genre"] = conn.execute("SELECT slug::text AS value,name AS label FROM genres ORDER BY name,id").fetchall()
    out["platform"] = conn.execute(
        "SELECT code AS value,label FROM creator_platform_options WHERE is_active ORDER BY sort_order,code").fetchall()
    out["language"] = conn.execute(
        "SELECT code AS value,label FROM creator_language_options WHERE is_active ORDER BY sort_order,code").fetchall()
    out["city"] = conn.execute(f"""SELECT DISTINCT c.city AS value,c.city AS label FROM creators c
                                   WHERE c.status='active' AND c.is_discoverable AND c.city IS NOT NULL {scope}
                                   ORDER BY c.city""", scope_params).fetchall()
    sorts = conn.execute("""SELECT key,label,needs_rates,is_default FROM discover_sorts WHERE key=ANY(%s) ORDER BY position""",
                         (list(SORTS),)).fetchall()
    return {"options": out, "sorts": [dict(s, allowed=not s["needs_rates"]) for s in sorts], "limits": {},
            "currency": "INR", "presets": [], "filters": list(ALLOWED), "can": {"advanced": True, "rates": False}}


def checked(filters, sort=None):
    """`validate`, raising the API's 422 instead of a ValueError."""
    from fastapi import HTTPException
    try:
        return validate(filters, sort)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def parse(request):
    return ds.parse_query(request)
