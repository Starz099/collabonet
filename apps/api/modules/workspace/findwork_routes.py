"""Find Work, creator side: filter options, brief and event detail pages, brand files, saved searches with alerts,
recent searches and pitch templates.

The feed itself is GET /creators/{id}/opportunities with parameters (campaigns.py -> findwork_search.run).
Saved searches copy the company model (discover_lists.py), scoped to one creator. Alerts count new matches by
`published_at` with the same search function the feed uses. Pushing alerts as notifications is behind the
`findwork_alert_push` limit (0 = off): creators have no notification centre page yet, so the feed's left rail shows the
counts instead.
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

from modules.rbac import keys as k

from . import findwork_search as fw
from . import uploads
from .access import Context, conflict, missing, require_creator
from .schemas import Input, Name, Note

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator find work"])


# ---------------------------------------------------------------- options
def option_lists(conn):
    """The option lists of both kinds, read from the database: {"briefs": {filter_id: [{value, label}]}, "events": {...}}."""
    out = {"briefs": {}, "events": {}}
    for row in conn.execute("SELECT * FROM findwork_filter_options ORDER BY kind,filter_id,position,value"):
        out[row["kind"]].setdefault(row["filter_id"], []).append({"value": row["value"], "label": row["label"]})
    shared = {
        "genre": conn.execute("SELECT slug::text AS value,name AS label FROM genres ORDER BY name,id").fetchall(),
        "platform": conn.execute("SELECT code AS value,label FROM creator_platform_options WHERE is_active ORDER BY sort_order,code").fetchall(),
    }
    out["briefs"] |= shared | {
        "format": conn.execute("SELECT code AS value,label FROM deliverable_formats ORDER BY sort_order").fetchall(),
        "language": conn.execute("SELECT code AS value,label FROM creator_language_options WHERE is_active ORDER BY sort_order,code").fetchall(),
        "currency": conn.execute("SELECT DISTINCT currency::text AS value,currency::text AS label FROM briefs WHERE status='open' ORDER BY 1").fetchall(),
    }
    out["events"] |= shared | {
        "city": conn.execute("""SELECT DISTINCT city AS value,city AS label FROM events WHERE mode='walk_in'
                                AND status IN ('published','full') AND starts_at>now() AND city IS NOT NULL ORDER BY 1""").fetchall(),
    }
    return out


@router.get("/opportunities/options")
def options(creator_id: UUID, ctx: Context):
    """Everything the filter panel offers, read from the database."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    out = option_lists(conn)
    sorts = {"briefs": [], "events": []}
    for row in conn.execute("SELECT kind,key,label,is_default FROM findwork_sorts ORDER BY kind,position"):
        sorts[row["kind"]].append({"key": row["key"], "label": row["label"], "default": row["is_default"]})
    limits = {r["key"]: r["int_value"] for r in conn.execute("SELECT key,int_value FROM module_limits WHERE module='findwork'")}
    return {"options": out, "sorts": sorts, "limits": limits, "filters": {"briefs": list(fw.BRIEFS), "events": list(fw.EVENTS)}}


# ---------------------------------------------------------------- detail pages
def calendar_between(conn, me, start, end):
    if not me.calendar or start is None:
        return []
    return conn.execute("""
        SELECT ce.id,ce.kind::text AS kind,ce.title,ce.starts_at,ce.ends_at,ce.all_day FROM calendar_entries ce
        WHERE ce.party='creator' AND ce.creator_id=%s AND ce.starts_at>=%s AND ce.starts_at<=%s
        ORDER BY ce.starts_at,ce.id LIMIT 50""", (me.creator_id, start, end)).fetchall()


def brand_about(conn, org_id):
    org = conn.execute("""
        SELECT o.id,o.name,o.tagline,o.description,o.industry,o.website_url,o.logo_file_id,
            o.verification_status='verified' AS verified FROM organizations o WHERE o.id=%s""", (org_id,)).fetchone()
    # v_org_rating_summary is per branch; the brand-wide rating averages the reviews themselves, not branch averages.
    rating = conn.execute("""SELECT round(avg(overall_rating),2) AS rating,count(*) AS reviews FROM v_public_reviews
                             WHERE org_id=%s AND direction='creator_to_brand'""", (org_id,)).fetchone()
    pay = conn.execute("""
        SELECT count(*) AS milestones,count(*) FILTER (WHERE m.released_at<=m.due_at+interval '1 day') AS on_time
        FROM milestones m JOIN deals d ON d.id=m.deal_id
        WHERE d.org_id=%s AND m.due_at IS NOT NULL AND m.released_at IS NOT NULL""", (org_id,)).fetchone()
    deals = conn.execute("SELECT count(*) AS n FROM deals WHERE org_id=%s AND status='completed'", (org_id,)).fetchone()["n"]
    return {**org, **rating, "pays": pay, "completed_deals": deals}


@router.get("/opportunities/briefs/{brief_id}")
def brief_detail(creator_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    me = fw.me_of(conn, uid, creator_id)
    rows = fw.rows_for(conn, me, "briefs", [brief_id])
    if not rows or (rows[0]["my_status"] is None and not rows[0]["saved"] and not conn.execute(
            "SELECT 1 FROM briefs WHERE id=%s AND status='open'", (brief_id,)).fetchone()):
        raise missing()
    card = fw.brief_cards(conn, me, rows)[0]
    card["attachments"] = conn.execute("""
        SELECT f.id,f.original_name AS name,f.mime_type,f.size_bytes FROM brief_attachments a JOIN files f ON f.id=a.file_id
        WHERE a.brief_id=%s AND f.scan_status='clean' ORDER BY a.created_at,f.id""", (brief_id,)).fetchall()
    card["about_brand"] = brand_about(conn, card["org_id"])
    span = conn.execute("""SELECT now() AS start,GREATEST(b.deadline,(SELECT max(d.due_at) FROM brief_deliverables d
                           WHERE d.brief_id=b.id)) AS "end" FROM briefs b WHERE b.id=%s""", (brief_id,)).fetchone()
    card["calendar"] = calendar_between(conn, me, span["start"], span["end"]) if span["end"] else []
    card["calendar_visible"] = me.calendar
    similar = fw.search(conn, me, fw.Filters(kind="briefs", genre=card["genres"], hide_applied=True) if card["genres"]
                        else fw.Filters(kind="briefs", hide_applied=True), limit=5, facets=False)
    card["similar"] = [c for c in fw.brief_cards(conn, me, similar["rows"]) if c["id"] != brief_id][:4]
    card["last_pitch"] = conn.execute("""
        SELECT a.pitch,a.created_at,b.title AS brief_title FROM applications a JOIN briefs b ON b.id=a.brief_id
        WHERE a.creator_id=%s AND a.org_id=%s ORDER BY a.created_at DESC LIMIT 1""", (creator_id, card["org_id"])).fetchone()
    card["rates"] = conn.execute("""SELECT platform::text AS platform,deliverable_type,amount,currency FROM creator_rates
                                    WHERE creator_id=%s ORDER BY amount""", (creator_id,)).fetchall() if me.rates else []
    card["portfolio"] = conn.execute("""SELECT id,title,platform::text AS platform,external_url FROM creator_portfolio_items
                                        WHERE creator_id=%s ORDER BY sort_order,created_at""", (creator_id,)).fetchall() if me.rates else []
    card["rate_floor"] = me.floor
    card["viewer"] = {"can": me.can, "manager": me.manager}
    return card


@router.get("/opportunities/events/{event_id}")
def event_detail(creator_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_VIEW)
    me = fw.me_of(conn, uid, creator_id)
    rows = fw.rows_for(conn, me, "events", [event_id])
    if not rows:
        raise missing()
    card = fw.event_cards(conn, me, rows)[0]
    card["about_brand"] = brand_about(conn, card["org_id"])
    card["calendar"] = calendar_between(conn, me, card["starts_at"].replace(hour=0, minute=0, second=0, microsecond=0),
                                        card["ends_at"].replace(hour=23, minute=59, second=59))
    card["calendar_visible"] = me.calendar
    card["waitlist"] = conn.execute("SELECT count(*) AS n FROM event_registrations WHERE event_id=%s AND status='waitlisted'",
                                    (event_id,)).fetchone()["n"]
    card["viewer"] = {"can": me.can, "manager": me.manager}
    return card


@router.get("/opportunities/files/{file_id}")
def brand_file(creator_id: UUID, file_id: UUID, ctx: Context):
    """A short-lived link to a brand logo (of a brand with an open brief or event) or an image or file attached to an
    open brief the creator may see."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    used = conn.execute("""
        SELECT 1 FROM organizations o WHERE o.logo_file_id=%(f)s AND o.status='active' AND (
            EXISTS (SELECT 1 FROM briefs b WHERE b.org_id=o.id AND b.status='open')
            OR EXISTS (SELECT 1 FROM events e WHERE e.org_id=o.id AND e.status IN ('published','full')))
        UNION SELECT 1 FROM brief_attachments a JOIN briefs b ON b.id=a.brief_id
        WHERE a.file_id=%(f)s AND (b.status='open' OR EXISTS (SELECT 1 FROM applications x WHERE x.brief_id=b.id AND x.creator_id=%(c)s))
          AND (b.audience<>'invited_only' OR EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id=b.id AND i.creator_id=%(c)s))
        """, {"f": file_id, "c": creator_id}).fetchone()
    if used is None:
        raise missing()
    return uploads.download_url(conn, file_id, inline=True)


# ---------------------------------------------------------------- saved searches
SEARCH_SQL = """SELECT id,name,kind,filters,sort,alerts_enabled,alerts_seen_at,created_at,updated_at
FROM creator_saved_searches"""


class SearchIn(Input):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    filters: fw.Filters
    sort: Annotated[str, Field(max_length=40)] | None = None
    alerts_enabled: bool = False


class SearchPatch(Input):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)] | None = None
    filters: fw.Filters | None = None
    sort: Annotated[str, Field(max_length=40)] | None = None
    alerts_enabled: bool | None = None


def stored(filters):
    return Jsonb(filters.model_dump(mode="json", exclude_defaults=True) | {"kind": filters.kind})


def load_search(conn, creator_id, search_id, *, lock=False):
    row = conn.execute(SEARCH_SQL + " WHERE id=%s AND creator_id=%s" + (" FOR UPDATE" if lock else ""),
                       (search_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    return row


def name_taken(conn, creator_id, name, other=None):
    return conn.execute("SELECT 1 FROM creator_saved_searches WHERE creator_id=%s AND lower(name)=lower(%s) AND id IS DISTINCT FROM %s",
                        (creator_id, name, other)).fetchone() is not None


@router.get("/findwork/searches")
def saved_searches(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    return {"saved_searches": conn.execute(SEARCH_SQL + " WHERE creator_id=%s ORDER BY lower(name),id", (creator_id,)).fetchall()}


@router.post("/findwork/searches", status_code=201)
def create_search(creator_id: UUID, data: SearchIn, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    sort = fw.check_filters(conn, data.filters, data.sort)
    cap = fw.limit_of(conn, "findwork_saved_searches")
    if conn.execute("SELECT count(*) AS n FROM creator_saved_searches WHERE creator_id=%s", (creator_id,)).fetchone()["n"] >= cap:
        raise conflict(f"You can save up to {cap} searches")
    if name_taken(conn, creator_id, data.name.strip()):
        raise conflict("You already saved a search with this name")
    new_id = conn.execute("""
        INSERT INTO creator_saved_searches(creator_id,name,kind,filters,sort,alerts_enabled,created_by_user_id,created_via_manager_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (creator_id, data.name.strip(), data.filters.kind, stored(data.filters), sort, data.alerts_enabled, uid,
         actor["manager_id"])).fetchone()["id"]
    return conn.execute(SEARCH_SQL + " WHERE id=%s", (new_id,)).fetchone()


@router.patch("/findwork/searches/{search_id}")
def update_search(creator_id: UUID, search_id: UUID, data: SearchPatch, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    row = load_search(conn, creator_id, search_id, lock=True)
    name = data.name.strip() if data.name else row["name"]
    if data.name and name_taken(conn, creator_id, name, search_id):
        raise conflict("A saved search with this name already exists")
    filters = data.filters or fw.validate(fw.Filters, row["filters"])
    sort = fw.check_filters(conn, filters, data.sort if data.sort is not None else row["sort"])
    alerts = row["alerts_enabled"] if data.alerts_enabled is None else data.alerts_enabled
    conn.execute("""UPDATE creator_saved_searches SET name=%s,kind=%s,filters=%s,sort=%s,alerts_enabled=%s,
                    alerts_seen_at=CASE WHEN %s AND NOT alerts_enabled THEN now() ELSE alerts_seen_at END,updated_at=now()
                    WHERE id=%s""", (name, filters.kind, stored(filters), sort, alerts, alerts, search_id))
    return conn.execute(SEARCH_SQL + " WHERE id=%s", (search_id,)).fetchone()


@router.delete("/findwork/searches/{search_id}")
def delete_search(creator_id: UUID, search_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    load_search(conn, creator_id, search_id, lock=True)
    conn.execute("DELETE FROM creator_saved_searches WHERE id=%s", (search_id,))
    return {"deleted": True}


@router.post("/findwork/searches/{search_id}/duplicate", status_code=201)
def duplicate_search(creator_id: UUID, search_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    row = load_search(conn, creator_id, search_id)
    cap = fw.limit_of(conn, "findwork_saved_searches")
    if conn.execute("SELECT count(*) AS n FROM creator_saved_searches WHERE creator_id=%s", (creator_id,)).fetchone()["n"] >= cap:
        raise conflict(f"You can save up to {cap} searches")
    name, n = f"{row['name']} copy"[:80], 1
    while name_taken(conn, creator_id, name):
        n += 1
        name = f"{row['name'][:70]} copy {n}"
    new_id = conn.execute("""
        INSERT INTO creator_saved_searches(creator_id,name,kind,filters,sort,created_by_user_id,created_via_manager_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
        (creator_id, name, row["kind"], Jsonb(row["filters"]), row["sort"], uid, actor["manager_id"])).fetchone()["id"]
    return conn.execute(SEARCH_SQL + " WHERE id=%s", (new_id,)).fetchone()


class AlertToggle(Input):
    enabled: bool


@router.put("/findwork/searches/{search_id}/alerts")
def toggle_alerts(creator_id: UUID, search_id: UUID, data: AlertToggle, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    load_search(conn, creator_id, search_id, lock=True)
    # Turning alerts on starts counting from now: only items published after this point are "new".
    conn.execute("""UPDATE creator_saved_searches SET alerts_enabled=%s,
                    alerts_seen_at=CASE WHEN %s THEN now() ELSE alerts_seen_at END,updated_at=now() WHERE id=%s""",
                 (data.enabled, data.enabled, search_id))
    return conn.execute(SEARCH_SQL + " WHERE id=%s", (search_id,)).fetchone()


def new_matches(conn, me, row, preview=3):
    """Items published after the alert baseline that match the saved filters, by the function the feed uses."""
    try:
        filters = fw.validate(fw.Filters, row["filters"])
        sort = fw.check_filters(conn, filters, "newest" if filters.kind == "briefs" else "soonest")
    except (HTTPException, ValueError):
        return None
    found = fw.search(conn, me, filters, sort=sort, limit=preview, published_after=row["alerts_seen_at"], facets=False)
    return found["total"], [{"id": r["id"], "org_name": r["org_name"], "published_at": r["published_at"]} for r in found["rows"]]


@router.get("/findwork/searches/alerts")
def alerts(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    me = fw.me_of(conn, uid, creator_id)
    out = []
    for row in conn.execute(SEARCH_SQL + " WHERE creator_id=%s AND alerts_enabled ORDER BY lower(name)", (creator_id,)).fetchall():
        if row["kind"] == "events" and not me.can.get("events"):
            out.append({"id": row["id"], "name": row["name"], "new_count": 0, "items": [], "restricted": True})
            continue
        found = new_matches(conn, me, row)
        if found is None:
            out.append({"id": row["id"], "name": row["name"], "new_count": 0, "items": [], "restricted": True})
        else:
            out.append({"id": row["id"], "name": row["name"], "kind": row["kind"], "new_count": found[0], "items": found[1]})
    return {"alerts": out, "push": bool(fw.limit_of(conn, "findwork_alert_push"))}


@router.post("/findwork/searches/{search_id}/alerts/seen")
def alerts_seen(creator_id: UUID, search_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    load_search(conn, creator_id, search_id, lock=True)
    conn.execute("UPDATE creator_saved_searches SET alerts_seen_at=now() WHERE id=%s", (search_id,))
    return {"seen": True}


# ---------------------------------------------------------------- recent searches
class RecentIn(Input):
    q: Annotated[str, Field(max_length=120)] = ""
    filters: fw.Filters


@router.get("/findwork/recent")
def recent(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    return {"recent": conn.execute("""SELECT id,kind,q,filters,searched_at FROM creator_recent_searches
                                      WHERE creator_id=%s ORDER BY searched_at DESC,id""", (creator_id,)).fetchall()}


@router.post("/findwork/recent", status_code=201)
def add_recent(creator_id: UUID, data: RecentIn, ctx: Context):
    """Remember a search. The same search moves to the top; only the newest `findwork_recent_searches` stay."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    fw.check_filters(conn, data.filters)
    filters = stored(data.filters)
    conn.execute("DELETE FROM creator_recent_searches WHERE creator_id=%s AND kind=%s AND q=%s AND filters=%s",
                 (creator_id, data.filters.kind, data.q.strip(), filters))
    conn.execute("INSERT INTO creator_recent_searches(creator_id,kind,q,filters) VALUES (%s,%s,%s,%s)",
                 (creator_id, data.filters.kind, data.q.strip(), filters))
    conn.execute("""DELETE FROM creator_recent_searches WHERE creator_id=%s AND id NOT IN (
                        SELECT id FROM creator_recent_searches WHERE creator_id=%s ORDER BY searched_at DESC,id LIMIT %s)""",
                 (creator_id, creator_id, fw.limit_of(conn, "findwork_recent_searches")))
    return recent(creator_id, ctx)


@router.delete("/findwork/recent")
def clear_recent(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    conn.execute("DELETE FROM creator_recent_searches WHERE creator_id=%s", (creator_id,))
    return {"recent": []}


# ---------------------------------------------------------------- pitch templates
class TemplateIn(Input):
    name: Name
    body: Note


@router.get("/findwork/pitch-templates")
def pitch_templates(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_APPLY)
    return {"templates": conn.execute("""SELECT id,name,body,created_at FROM creator_pitch_templates WHERE creator_id=%s
                                         ORDER BY created_at DESC,id""", (creator_id,)).fetchall()}


@router.post("/findwork/pitch-templates", status_code=201)
def add_template(creator_id: UUID, data: TemplateIn, ctx: Context):
    conn, uid = ctx
    # Saving a reusable pitch template is not a binding application, so don't queue it behind Ask me first.
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    cap = fw.limit_of(conn, "findwork_pitch_templates")
    if conn.execute("SELECT count(*) AS n FROM creator_pitch_templates WHERE creator_id=%s", (creator_id,)).fetchone()["n"] >= cap:
        raise conflict(f"You can keep up to {cap} pitch templates")
    return conn.execute("""INSERT INTO creator_pitch_templates(creator_id,name,body,created_by_user_id) VALUES (%s,%s,%s,%s)
                           RETURNING id,name,body,created_at""", (creator_id, data.name, data.body, uid)).fetchone()


@router.delete("/findwork/pitch-templates/{template_id}")
def delete_template(creator_id: UUID, template_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    if not conn.execute("DELETE FROM creator_pitch_templates WHERE id=%s AND creator_id=%s RETURNING 1",
                        (template_id, creator_id)).fetchone():
        raise missing()
    return {"deleted": True}

