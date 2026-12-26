"""Discover, company side: shortlists, saved searches with match alerts, compare and list export.

Everything is stored in the database, so a shortlist or a saved search follows the person to any browser.
Limits (list size, compare size, daily export count) and option lists come from module_limits,
list_visibilities and org_settings; /discover/config sends them to the UI.
"""
import json
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field, field_validator

from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up, membership
from .creators import read_kit
from .discover_search import REGISTRY, SearchFilters as Filters, check_access, search as run_search, viewer_of
from .schemas import Input, Name

router = APIRouter(prefix="/api/v1", tags=["discover lists"])

# The filter object of a saved search is discover_search.SearchFilters: the same one the Discover page sends.


class ListIn(Input):
    name: Name
    visibility: str = "private"
    creator_ids: list[UUID] = Field(default_factory=list, max_length=500)


class ListPatch(Input):
    name: Name | None = None
    visibility: str | None = None


class ListItems(Input):
    creator_ids: list[UUID] = Field(min_length=1, max_length=500)


class SearchIn(Input):
    name: Name
    visibility: str = "private"
    filters: Filters = Field(default_factory=Filters)
    ui_state: dict = Field(default_factory=dict)
    alerts_enabled: bool = False

    @field_validator("ui_state")
    @classmethod
    def small_state(cls, value):
        if len(json.dumps(value)) > 20000:
            raise ValueError("The search state is too large")
        return value


class SearchPatch(Input):
    name: Name | None = None
    visibility: str | None = None
    filters: Filters | None = None
    ui_state: dict | None = None


class AlertToggle(Input):
    enabled: bool


class ExportIn(Input):
    step_up_event_id: UUID


class CompareIn(Input):
    creator_ids: list[UUID] = Field(min_length=1, max_length=50)


def limits(conn, module):
    return {r["key"]: r["int_value"] for r in conn.execute(
        "SELECT key,int_value FROM module_limits WHERE module=%s", (module,)).fetchall()}


def visibility_options(conn, uid, org_id, member, branch):
    """Visibilities this member may choose: sharing needs its own permission."""
    out = []
    for row in conn.execute("SELECT code,label,requires_permission FROM list_visibilities ORDER BY position").fetchall():
        need = row["requires_permission"]
        if need is None or org_grant(conn, uid, org_id, need, branch=branch, owners=(member["id"],)):
            out.append({"code": row["code"], "label": row["label"]})
    return out


def check_visibility(conn, uid, org_id, member, branch, visibility):
    if visibility not in {v["code"] for v in visibility_options(conn, uid, org_id, member, branch)}:
        if conn.execute("SELECT 1 FROM list_visibilities WHERE code=%s", (visibility,)).fetchone() is None:
            raise HTTPException(422, "Unknown visibility")
        raise missing()


def require_search(conn, uid, org_id):
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCH_RUN, collection=True)


def can_see(row, member):
    if row["owner_member_id"] == member["id"] or row["visibility"] == "organization":
        return True
    return row["visibility"] == "branch" and row["branch_id"] is not None and row["branch_id"] == member["home_branch_id"]


def daily_export(conn, org_id, member_id, kind):
    limit = conn.execute("SELECT discover_export_daily_limit AS n FROM org_settings WHERE org_id=%s",
                         (org_id,)).fetchone()
    limit = limit["n"] if limit else 3
    used = conn.execute("""
        SELECT count(*) AS n FROM creator_exports WHERE org_id=%s AND member_id=%s AND kind=%s
          AND created_at>=date_trunc('day', now())
        """, (org_id, member_id, kind)).fetchone()["n"]
    return {"daily_limit": limit, "used_today": used, "remaining": max(limit - used, 0)}


# ---------------------------------------------------------------- config
@router.get("/organizations/{org_id}/discover/config")
def config(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_search(conn, uid, org_id)
    member = membership(conn, uid, org_id)
    branch = member["home_branch_id"]
    can = {name: bool(org_grant(conn, uid, org_id, key, branch=branch, owners=(member["id"],), collection=True))
           for name, key in (("search_advanced", k.ORG_DISCOVER_SEARCH_ADVANCED),
                             ("search_smart", k.ORG_DISCOVER_SEARCH_SMART),
                             ("mediakit", k.ORG_DISCOVER_MEDIAKIT_VIEW),
                             ("rates", k.ORG_DISCOVER_MEDIAKIT_VIEW_RATES),
                             ("create_list", k.ORG_DISCOVER_SHORTLISTS_CREATE),
                             ("edit_list", k.ORG_DISCOVER_SHORTLISTS_EDIT),
                             ("share_list", k.ORG_DISCOVER_SHORTLISTS_SHARE),
                             ("save_search", k.ORG_DISCOVER_SEARCHES_SAVE),
                             ("alerts", k.ORG_DISCOVER_SEARCHES_ALERTS),
                             ("compare", k.ORG_DISCOVER_COMPARE_USE),
                             ("export", k.ORG_DISCOVER_LIST_EXPORT))}
    return {"limits": limits(conn, "discover"), "visibilities": visibility_options(conn, uid, org_id, member, branch),
            "filters": list(REGISTRY), "export": daily_export(conn, org_id, member["id"], "discover_list"),
            "can": can}


# ---------------------------------------------------------------- shortlists
LIST_SQL = """
SELECT l.id,l.name,l.visibility,l.branch_id,l.owner_member_id,u.full_name AS owner_name,l.created_at,l.updated_at,
    ARRAY(SELECT i.creator_id FROM creator_list_items i WHERE i.list_id=l.id ORDER BY i.added_at,i.creator_id) AS creator_ids
FROM creator_lists l JOIN org_members m ON m.id=l.owner_member_id JOIN users u ON u.id=m.user_id"""


def read_list(conn, list_id):
    return conn.execute(LIST_SQL + " WHERE l.id=%s", (list_id,)).fetchone()


def load_list(conn, uid, org_id, list_id, member, *, edit=False, lock=False):
    row = conn.execute("SELECT * FROM creator_lists WHERE id=%s AND org_id=%s" + (" FOR UPDATE" if lock else ""),
                       (list_id, org_id)).fetchone()
    if row is None or not can_see(row, member):
        raise missing()
    if edit:
        require_org(conn, uid, org_id, k.ORG_DISCOVER_SHORTLISTS_EDIT, branch=row["branch_id"],
                    owners=(row["owner_member_id"],))
    return row


@router.get("/organizations/{org_id}/shortlists")
def shortlists(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_search(conn, uid, org_id)
    member = membership(conn, uid, org_id)
    rows = conn.execute(LIST_SQL + " WHERE l.org_id=%s ORDER BY l.name,l.id", (org_id,)).fetchall()
    return {"shortlists": [dict(r, mine=r["owner_member_id"] == member["id"]) for r in rows if can_see(r, member)]}


def add_items(conn, org_id, list_id, member_id, creator_ids, cap):
    ids = list(dict.fromkeys(creator_ids))
    found = conn.execute("""
        SELECT id FROM creators WHERE id=ANY(%s) AND status='active' AND is_discoverable
        """, (ids,)).fetchall()
    if len(found) != len(ids):
        raise missing()
    have = conn.execute("SELECT count(*) AS n FROM creator_list_items WHERE list_id=%s", (list_id,)).fetchone()["n"]
    new = conn.execute("SELECT count(*) AS n FROM unnest(%s::uuid[]) c WHERE c NOT IN "
                       "(SELECT creator_id FROM creator_list_items WHERE list_id=%s)", (ids, list_id)).fetchone()["n"]
    if have + new > cap:
        raise conflict(f"A shortlist holds at most {cap} creators")
    for creator_id in ids:
        conn.execute("""
            INSERT INTO creator_list_items(list_id,creator_id,added_by_member_id) VALUES (%s,%s,%s)
            ON CONFLICT DO NOTHING
            """, (list_id, creator_id, member_id))
    conn.execute("UPDATE creator_lists SET updated_at=now() WHERE id=%s", (list_id,))


@router.post("/organizations/{org_id}/shortlists", status_code=201)
def create_shortlist(org_id: UUID, data: ListIn, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    branch = member["home_branch_id"]
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SHORTLISTS_CREATE, branch=branch, owners=(member["id"],))
    check_visibility(conn, uid, org_id, member, branch, data.visibility)
    cap = limits(conn, "discover")
    mine = conn.execute("SELECT count(*) AS n FROM creator_lists WHERE org_id=%s AND owner_member_id=%s",
                        (org_id, member["id"])).fetchone()["n"]
    if mine >= cap["lists_per_member"]:
        raise conflict(f"You can own at most {cap['lists_per_member']} shortlists")
    if conn.execute("SELECT 1 FROM creator_lists WHERE org_id=%s AND owner_member_id=%s AND lower(name)=lower(%s)",
                    (org_id, member["id"], data.name)).fetchone():
        raise conflict("You already have a shortlist with this name")
    list_id = conn.execute("""
        INSERT INTO creator_lists(org_id,branch_id,owner_member_id,name,visibility) VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, branch, member["id"], data.name, data.visibility)).fetchone()["id"]
    if data.creator_ids:
        add_items(conn, org_id, list_id, member["id"], data.creator_ids, cap["list_max_creators"])
    audit(conn, uid, "shortlist.created", "creator_list", list_id, org_id=org_id)
    return read_list(conn, list_id)


@router.patch("/organizations/{org_id}/shortlists/{list_id}")
def update_shortlist(org_id: UUID, list_id: UUID, data: ListPatch, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_list(conn, uid, org_id, list_id, member, edit=True, lock=True)
    if data.visibility is not None and data.visibility != row["visibility"]:
        if row["owner_member_id"] != member["id"]:
            raise missing()
        check_visibility(conn, uid, org_id, member, row["branch_id"], data.visibility)
    name = data.name or row["name"]
    if data.name and conn.execute("""
            SELECT 1 FROM creator_lists WHERE org_id=%s AND owner_member_id=%s AND lower(name)=lower(%s) AND id<>%s
            """, (org_id, row["owner_member_id"], name, list_id)).fetchone():
        raise conflict("A shortlist with this name already exists")
    conn.execute("UPDATE creator_lists SET name=%s,visibility=%s,updated_at=now() WHERE id=%s",
                 (name, data.visibility or row["visibility"], list_id))
    return read_list(conn, list_id)


@router.delete("/organizations/{org_id}/shortlists/{list_id}")
def delete_shortlist(org_id: UUID, list_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    load_list(conn, uid, org_id, list_id, member, edit=True, lock=True)
    conn.execute("DELETE FROM creator_lists WHERE id=%s", (list_id,))
    audit(conn, uid, "shortlist.deleted", "creator_list", list_id, org_id=org_id)
    return {"deleted": True}


@router.post("/organizations/{org_id}/shortlists/{list_id}/items")
def add_shortlist_items(org_id: UUID, list_id: UUID, data: ListItems, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    load_list(conn, uid, org_id, list_id, member, edit=True, lock=True)
    add_items(conn, org_id, list_id, member["id"], data.creator_ids, limits(conn, "discover")["list_max_creators"])
    return read_list(conn, list_id)


@router.delete("/organizations/{org_id}/shortlists/{list_id}/items/{creator_id}")
def remove_shortlist_item(org_id: UUID, list_id: UUID, creator_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    load_list(conn, uid, org_id, list_id, member, edit=True, lock=True)
    conn.execute("DELETE FROM creator_list_items WHERE list_id=%s AND creator_id=%s", (list_id, creator_id))
    conn.execute("UPDATE creator_lists SET updated_at=now() WHERE id=%s", (list_id,))
    return read_list(conn, list_id)


@router.post("/organizations/{org_id}/shortlists/{list_id}/export")
def export_shortlist(org_id: UUID, list_id: UUID, data: ExportIn, ctx: Context):
    """Names, handles, cities and genres only: never contact details or rates. Counted against the daily limit."""
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_list(conn, uid, org_id, list_id, member, lock=True)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_LIST_EXPORT, branch=row["branch_id"], owners=(row["owner_member_id"],),
                step_up=True)
    # Serialize concurrent exports of one member so the limit cannot be passed by racing requests.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"export:{org_id}:{member['id']}",))
    quota = daily_export(conn, org_id, member["id"], "discover_list")
    if quota["remaining"] <= 0:
        raise HTTPException(429, f"Export limit reached: {quota['daily_limit']} per day")
    consume_step_up(conn, uid, data.step_up_event_id, "export_data", "creator_list", list_id)
    rows = conn.execute("""
        SELECT c.display_name AS name,c.handle,c.city,c.country,
               array_to_string(ARRAY(SELECT g.name FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id
                                     WHERE cg.creator_id=c.id ORDER BY g.name), '; ') AS genres
        FROM creator_list_items i JOIN creators c ON c.id=i.creator_id WHERE i.list_id=%s ORDER BY c.display_name,c.id
        """, (list_id,)).fetchall()
    conn.execute("INSERT INTO creator_exports(org_id,member_id,kind,list_id,item_count) VALUES (%s,%s,'discover_list',%s,%s)",
                 (org_id, member["id"], list_id, len(rows)))
    audit(conn, uid, "shortlist.exported", "creator_list", list_id, org_id=org_id, metadata={"creators": len(rows)})
    return {"name": row["name"], "columns": ["name", "handle", "city", "country", "genres"], "rows": rows,
            "export": daily_export(conn, org_id, member["id"], "discover_list")}


# ---------------------------------------------------------------- saved searches and alerts
SEARCH_SQL = """
SELECT s.id,s.name,s.visibility,s.branch_id,s.owner_member_id,u.full_name AS owner_name,s.filters,s.ui_state,s.alerts_enabled,
       s.alerts_checked_at,s.created_at
FROM saved_searches s JOIN org_members m ON m.id=s.owner_member_id JOIN users u ON u.id=m.user_id"""


def load_search(conn, uid, org_id, search_id, member, *, edit=False, lock=False):
    row = conn.execute("SELECT * FROM saved_searches WHERE id=%s AND org_id=%s" + (" FOR UPDATE" if lock else ""),
                       (search_id, org_id)).fetchone()
    if row is None or not can_see(row, member):
        raise missing()
    if edit and row["owner_member_id"] != member["id"]:
        raise missing()
    return row


@router.get("/organizations/{org_id}/saved-searches")
def saved_searches(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_search(conn, uid, org_id)
    member = membership(conn, uid, org_id)
    rows = conn.execute(SEARCH_SQL + " WHERE s.org_id=%s ORDER BY s.name,s.id", (org_id,)).fetchall()
    return {"saved_searches": [dict(r, mine=r["owner_member_id"] == member["id"]) for r in rows if can_see(r, member)]}


@router.post("/organizations/{org_id}/saved-searches", status_code=201)
def create_search(org_id: UUID, data: SearchIn, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    branch = member["home_branch_id"]
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_SAVE, branch=branch, owners=(member["id"],))
    check_visibility(conn, uid, org_id, member, branch, data.visibility)
    check_access(conn, uid, org_id, data.filters)  # a saved search cannot hold filters its owner may not run
    if data.alerts_enabled:
        require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_ALERTS, branch=branch, owners=(member["id"],))
    cap = limits(conn, "discover")["saved_searches_per_member"]
    if conn.execute("SELECT count(*) AS n FROM saved_searches WHERE org_id=%s AND owner_member_id=%s",
                    (org_id, member["id"])).fetchone()["n"] >= cap:
        raise conflict(f"You can save at most {cap} searches")
    if conn.execute("SELECT 1 FROM saved_searches WHERE org_id=%s AND owner_member_id=%s AND lower(name)=lower(%s)",
                    (org_id, member["id"], data.name)).fetchone():
        raise conflict("You already saved a search with this name")
    search_id = conn.execute("""
        INSERT INTO saved_searches(org_id,branch_id,owner_member_id,name,visibility,filters,ui_state,alerts_enabled)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, branch, member["id"], data.name, data.visibility,
              Jsonb(data.filters.model_dump(mode="json", exclude_defaults=True)),
              Jsonb(data.ui_state), data.alerts_enabled)).fetchone()["id"]
    return conn.execute(SEARCH_SQL + " WHERE s.id=%s", (search_id,)).fetchone()


@router.patch("/organizations/{org_id}/saved-searches/{search_id}")
def update_search(org_id: UUID, search_id: UUID, data: SearchPatch, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_search(conn, uid, org_id, search_id, member, edit=True, lock=True)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_SAVE, branch=row["branch_id"], owners=(member["id"],))
    if data.visibility is not None and data.visibility != row["visibility"]:
        check_visibility(conn, uid, org_id, member, row["branch_id"], data.visibility)
    name = data.name or row["name"]
    if data.name and conn.execute("""
            SELECT 1 FROM saved_searches WHERE org_id=%s AND owner_member_id=%s AND lower(name)=lower(%s) AND id<>%s
            """, (org_id, member["id"], name, search_id)).fetchone():
        raise conflict("A saved search with this name already exists")
    if data.filters is not None:
        check_access(conn, uid, org_id, data.filters)
    filters = (Jsonb(data.filters.model_dump(mode="json", exclude_defaults=True)) if data.filters is not None
               else Jsonb(row["filters"]))
    ui_state = Jsonb(data.ui_state) if data.ui_state is not None else Jsonb(row["ui_state"])
    conn.execute("UPDATE saved_searches SET name=%s,visibility=%s,filters=%s,ui_state=%s,updated_at=now() WHERE id=%s",
                 (name, data.visibility or row["visibility"], filters, ui_state, search_id))
    return conn.execute(SEARCH_SQL + " WHERE s.id=%s", (search_id,)).fetchone()


@router.delete("/organizations/{org_id}/saved-searches/{search_id}")
def delete_search(org_id: UUID, search_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_search(conn, uid, org_id, search_id, member, edit=True, lock=True)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_SAVE, branch=row["branch_id"], owners=(member["id"],))
    conn.execute("DELETE FROM saved_searches WHERE id=%s", (search_id,))
    return {"deleted": True}


@router.post("/organizations/{org_id}/saved-searches/{search_id}/duplicate", status_code=201)
def duplicate_search(org_id: UUID, search_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_search(conn, uid, org_id, search_id, member)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_SAVE, branch=member["home_branch_id"], owners=(member["id"],))
    name, n = f"{row['name']} copy", 1
    while conn.execute("SELECT 1 FROM saved_searches WHERE org_id=%s AND owner_member_id=%s AND lower(name)=lower(%s)",
                       (org_id, member["id"], name)).fetchone():
        n += 1
        name = f"{row['name']} copy {n}"
    new_id = conn.execute("""
        INSERT INTO saved_searches(org_id,branch_id,owner_member_id,name,visibility,filters,ui_state)
        VALUES (%s,%s,%s,%s,'private',%s,%s) RETURNING id
        """, (org_id, member["home_branch_id"], member["id"], name[:120], Jsonb(row["filters"]),
              Jsonb(row["ui_state"]))).fetchone()["id"]
    return conn.execute(SEARCH_SQL + " WHERE s.id=%s", (new_id,)).fetchone()


@router.put("/organizations/{org_id}/saved-searches/{search_id}/alerts")
def toggle_alerts(org_id: UUID, search_id: UUID, data: AlertToggle, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_search(conn, uid, org_id, search_id, member, edit=True, lock=True)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_ALERTS, branch=row["branch_id"], owners=(member["id"],))
    # Turning alerts on starts counting from now: only creators who match after this point are "new".
    conn.execute("""
        UPDATE saved_searches SET alerts_enabled=%s,alerts_checked_at=CASE WHEN %s THEN now() ELSE alerts_checked_at END,
               updated_at=now() WHERE id=%s
        """, (data.enabled, data.enabled, search_id))
    return conn.execute(SEARCH_SQL + " WHERE s.id=%s", (search_id,)).fetchone()


def new_matches(conn, uid, org_id, search_row, preview):
    """Creators who joined after the alert baseline and match the saved filters, by the same function the page uses.
    Returns None when the owner no longer holds a permission the saved filters need."""
    since = search_row["alerts_checked_at"]
    if since is None:
        return 0, []
    try:
        filters = Filters.model_validate({**search_row["filters"], "tab": "recommended"})
        check_access(conn, uid, org_id, filters)
    except (HTTPException, ValueError):
        return None
    found = run_search(conn, viewer_of(conn, uid, org_id), filters, sort="joined", limit=preview, created_after=since)
    return found["total"], [{"id": r["id"], "display_name": r["display_name"], "handle": r["handle"], "city": r["city"],
                             "created_at": r["joined_at"]} for r in found["creators"]]


@router.get("/organizations/{org_id}/saved-searches/alerts")
def alerts(org_id: UUID, ctx: Context):
    """New matches for the caller's own searches that have alerts on."""
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_ALERTS, branch=member["home_branch_id"], owners=(member["id"],))
    preview = limits(conn, "discover")["alert_preview_limit"]
    out = []
    for s in conn.execute(SEARCH_SQL + " WHERE s.org_id=%s AND s.owner_member_id=%s AND s.alerts_enabled ORDER BY s.name",
                          (org_id, member["id"])).fetchall():
        found = new_matches(conn, uid, org_id, s, preview)
        if found is None:
            out.append({"id": s["id"], "name": s["name"], "new_count": 0, "creators": [], "restricted": True})
        else:
            out.append({"id": s["id"], "name": s["name"], "new_count": found[0], "creators": found[1]})
    return {"alerts": out}


@router.post("/organizations/{org_id}/saved-searches/{search_id}/alerts/seen")
def alerts_seen(org_id: UUID, search_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row = load_search(conn, uid, org_id, search_id, member, edit=True, lock=True)
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCHES_ALERTS, branch=row["branch_id"], owners=(member["id"],))
    conn.execute("UPDATE saved_searches SET alerts_checked_at=now() WHERE id=%s", (search_id,))
    return {"seen": True}


# ---------------------------------------------------------------- compare
@router.post("/organizations/{org_id}/discover/compare")
def compare(org_id: UUID, data: CompareIn, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_DISCOVER_COMPARE_USE, collection=True)
    cap = limits(conn, "discover")
    ids = list(dict.fromkeys(data.creator_ids))
    if not cap["compare_min_creators"] <= len(ids) <= cap["compare_max_creators"]:
        raise HTTPException(422, f"Compare {cap['compare_min_creators']} to {cap['compare_max_creators']} creators")
    return {"creators": [read_kit(conn, uid, org_id, creator_id) for creator_id in ids]}

