"""Discover search, company side: every filter, the sort and the pages run in the database.

One function (`search`) serves the Discover page, saved searches and their match alerts, so a saved filter
object means the same thing in all three. Values reach SQL only as bound parameters; the SQL text is assembled
from fixed fragments. Option lists, sort options, presets and limits are rows (migration 0090, module_limits).

A filter evaluates to TRUE, FALSE or NULL per creator. NULL means the creator shares no data for it.
Mandatory filters remove creators (Strict: FALSE and NULL both remove; Flexible: one FALSE is allowed and NULL stays),
Preferred filters only rank. Relationship filters use the status chip rules (v_outreach_chip plus the manager
contact rule of collisions.py) inside the caller's own company.
"""
import json
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal, get_origin
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, StringConstraints, ValidationError, model_validator

from modules.rbac import keys as k

from .access import Context, org_grant, require_org
from .collisions import _CONTACTS, rules
from .common import membership
from .creators import PROFILE
from .schemas import Input, Platform

router = APIRouter(prefix="/api/v1", tags=["discover search"])

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]
Codes = Annotated[list[Code], Field(max_length=30)]
Int = Annotated[int, Field(ge=0, le=2147483647)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=6, decimal_places=2)]
LIST_FIELDS = ("genre", "platform", "city", "segment", "language", "verification", "representation", "account",
               "audience_geo", "audience_age", "format", "relationship", "ownership", "listed", "deals", "handoff",
               "exclude", "preferred")
NUMBER_FIELDS = ("min_followers", "max_followers", "min_er", "max_er", "min_views", "max_views", "joined_within_days",
                 "rate_max", "min_completed", "max_completed", "limit", "offset")


class FilterFields(Input):
    """The filters themselves. A group of an advanced rule holds these too."""
    genre: Codes = []                      # genre slug or name
    platform: Annotated[list[Platform], Field(max_length=12)] = []
    city: Codes = []
    min_followers: Int | None = None       # followers of one platform (one of the selected platforms, if any)
    max_followers: Int | None = None
    segment: Codes = []                    # follower bands from discover_filter_options
    min_er: Percent | None = None          # engagement rate, averaged over the selected platforms (all if none)
    max_er: Percent | None = None
    min_views: Int | None = None           # average views per post, same averaging
    max_views: Int | None = None
    language: Codes = []                   # language code or name
    verification: Codes = []
    representation: Codes = []
    joined_within_days: Annotated[int, Field(ge=1, le=3650)] | None = None
    account: Codes = []
    audience_geo: Codes = []               # audience country or city holding a minimum share
    audience_age: Codes = []
    rate_max: Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)] | None = None   # needs rate permission
    rate_format: Code | None = None
    format: Codes = []                     # deliverable types on the public rate card (needs rate permission)
    min_completed: Int | None = None       # reviewed collaborations
    max_completed: Int | None = None
    relationship: Codes = []
    ownership: Codes = []
    listed: Codes = []
    deals: Codes = []
    handoff: Codes = []

    @model_validator(mode="before")
    @classmethod
    def tidy(cls, data):
        """Query strings and old saved searches: one value instead of a list, blanks, and the old verified_only."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        if "verified_only" in data:
            if str(data.pop("verified_only")).lower() in ("true", "1"):
                data["verification"] = [*_listed(data.get("verification")), "verified"]
        for name in LIST_FIELDS:
            if name in data:
                data[name] = _listed(data[name])
        for name in NUMBER_FIELDS:
            if name in data and data[name] in ("", None):
                data.pop(name)
        return data

    @model_validator(mode="after")
    def ranges(self):
        for low, high in (("min_followers", "max_followers"), ("min_er", "max_er"), ("min_views", "max_views"),
                          ("min_completed", "max_completed")):
            a, b = getattr(self, low), getattr(self, high)
            if a is not None and b is not None and a > b:
                raise ValueError(f"{low} cannot be above {high}")
        return self


def _listed(value):
    if value is None:
        return []
    items = [value] if isinstance(value, str) else list(value)
    return [i.strip() if isinstance(i, str) else i for i in items if not (isinstance(i, str) and not i.strip())]


class Group(Input):
    op: Literal["AND", "OR"]
    items: Annotated[list["Group | FilterFields"], Field(min_length=1, max_length=25)]


class SearchFilters(FilterFields):
    """What a saved search stores and what the Discover page sends."""
    q: Annotated[str, Field(max_length=120)] = ""
    exclude: Codes = []
    hide_unavailable: bool = False
    tab: Code = "recommended"
    strict: bool = True
    preferred: Codes = []                  # filter ids that only rank
    advanced: Group | None = None

    @model_validator(mode="before")
    @classmethod
    def advanced_text(cls, data):
        if isinstance(data, dict) and isinstance(data.get("advanced"), str):
            data = dict(data)
            try:
                data["advanced"] = json.loads(data["advanced"]) if data["advanced"].strip() else None
            except ValueError:
                raise ValueError("advanced must be JSON") from None
        return data


class SearchRequest(SearchFilters):
    sort: Code | None = None
    limit: Annotated[int, Field(ge=1, le=100)] = 30
    offset: Annotated[int, Field(ge=0, le=100000)] = 0


Group.model_rebuild()


@dataclass(frozen=True)
class Viewer:
    uid: UUID
    org_id: UUID
    member_id: UUID
    home_branch_id: UUID | None
    currency: str


# ---------------------------------------------------------------- SQL pieces
class Build:
    """Collects bound parameters under unique names."""

    def __init__(self, viewer, platforms):
        self.platforms = [p for p in platforms]
        self.params = {"org": viewer.org_id, "member": viewer.member_id, "home": viewer.home_branch_id,
                       "currency": viewer.currency}
        self.count = 0

    def add(self, value):
        name = f"v{self.count}"
        self.count += 1
        self.params[name] = value
        return f"%({name})s"

    def lower(self, values):
        return self.add([v.lower() for v in values])

    def plats(self, alias="p"):
        """Condition on creator_platforms rows the creator is judged by: the selected platforms, or all of them."""
        sql = f"{alias}.creator_id=c.id"
        if self.platforms:
            sql += f" AND {alias}.platform=ANY({self.add(self.platforms)}::social_platform[])"
        return sql


def known(b, extra=""):
    return f"EXISTS (SELECT 1 FROM creator_platforms p WHERE {b.plats()}{extra})"


def bounds(column, low, high, b):
    parts = []
    if low is not None:
        parts.append(f"{column}>={b.add(low)}")
    if high is not None:
        parts.append(f"{column}<={b.add(high)}")
    return " AND ".join(parts)


def sql_genre(f, b):
    v = b.lower(f.genre)
    return ("EXISTS (SELECT 1 FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id WHERE cg.creator_id=c.id "
            f"AND (lower(g.slug::text)=ANY({v}) OR lower(g.name)=ANY({v})))")


def sql_platform(f, b):
    return (f"EXISTS (SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id "
            f"AND p.platform=ANY({b.add(list(f.platform))}::social_platform[]))")


def sql_city(f, b):
    return f"CASE WHEN c.city IS NULL THEN NULL ELSE lower(c.city)=ANY({b.lower(f.city)}) END"


def sql_followers(f, b):
    test = bounds("p.follower_count", f.min_followers or None, f.max_followers, b)
    return (f"CASE WHEN {known(b, ' AND p.follower_count IS NOT NULL')} THEN "
            f"EXISTS (SELECT 1 FROM creator_platforms p WHERE {b.plats()} AND {test}) END")


def sql_segment(f, b):
    return (f"CASE WHEN {known(b, ' AND p.follower_count IS NOT NULL')} THEN EXISTS (SELECT 1 FROM creator_platforms p "
            "JOIN discover_filter_options o ON o.filter_id='segment' AND o.value=ANY(" + b.add(list(f.segment)) + ") "
            f"AND p.follower_count>=o.min_value AND (o.max_value IS NULL OR p.follower_count<=o.max_value) WHERE {b.plats()}) END")


def sql_er(f, b):
    return f"CASE WHEN pm.er IS NULL THEN NULL ELSE {bounds('pm.er', f.min_er, f.max_er, b)} END"


def sql_views(f, b):
    return f"CASE WHEN pm.views IS NULL THEN NULL ELSE {bounds('pm.views', f.min_views, f.max_views, b)} END"


def sql_language(f, b):
    v = b.lower(f.language)
    return ("CASE WHEN cardinality(c.languages)=0 THEN NULL ELSE EXISTS (SELECT 1 FROM unnest(c.languages) l WHERE "
            f"lower(l)=ANY({v}) OR lower(l) IN (SELECT lower(o.code) FROM creator_language_options o WHERE lower(o.label)=ANY({v})) "
            f"OR lower(l) IN (SELECT lower(o.label) FROM creator_language_options o WHERE lower(o.code)=ANY({v}))) END")


def sql_verification(f, b):
    v = b.add(list(f.verification))
    return f"CASE WHEN c.verification_status='verified' THEN 'verified'=ANY({v}) ELSE 'not_verified'=ANY({v}) END"


MANAGED = ("EXISTS (SELECT 1 FROM creator_managers cm WHERE cm.creator_id=c.id AND cm.status='active' "
           "AND cm.revoked_at IS NULL AND (cm.access_ends_at IS NULL OR cm.access_ends_at>now()))")


def sql_representation(f, b):
    return f"(CASE WHEN {MANAGED} THEN 'managed' ELSE 'independent' END)=ANY({b.add(list(f.representation))})"


def sql_joined(f, b):
    return f"c.created_at>=now()-make_interval(days=>{b.add(f.joined_within_days)})"


def sql_account(f, b):
    return (f"CASE WHEN {known(b)} THEN EXISTS (SELECT 1 FROM creator_platforms p WHERE {b.plats()} AND "
            "(CASE WHEN p.is_verified THEN 'verified' WHEN p.last_synced_at IS NOT NULL THEN 'connected' ELSE 'manual' END)"
            f"=ANY({b.add(list(f.account))})) END")


def audience(dimensions, limit_key, values, b):
    joined = ("FROM creator_platforms p JOIN creator_audience_breakdown a ON a.platform_id=p.id "
              f"WHERE {b.plats()} AND a.dimension IN ({dimensions})")
    return (f"CASE WHEN EXISTS (SELECT 1 {joined}) THEN EXISTS (SELECT 1 {joined} AND lower(a.bucket)=ANY({b.lower(values)}) "
            f"AND a.share>=(SELECT int_value FROM module_limits WHERE key='{limit_key}')) END")


def sql_audience_geo(f, b):
    return audience("'country','city'", "audience_geo_min_share", f.audience_geo, b)


def sql_audience_age(f, b):
    return audience("'age'", "audience_age_min_share", f.audience_age, b)


def rate_band(b, deliverable=None):
    """The band the Media Kit shows (creators.read_kit): the lowest public rate in the company's currency,
    rounded down to a power of ten. Filters and sorting see the band, never the exact amount."""
    kind = f" AND lower(r.deliverable_type)=lower({b.add(deliverable)})" if deliverable else ""
    return ("(SELECT floor(m.amount/w.width)*w.width FROM (SELECT min(r.amount) AS amount FROM creator_rates r "
            f"WHERE r.creator_id=c.id AND r.is_public AND r.currency=%(currency)s::char(3){kind}) m "
            "CROSS JOIN LATERAL (SELECT power(10::numeric, greatest(1, floor(log(greatest(1, m.amount))))) AS width) w "
            "WHERE m.amount IS NOT NULL)")


def sql_rate(f, b):
    return f"(SELECT CASE WHEN x.band IS NULL THEN NULL ELSE x.band<={b.add(f.rate_max)} END FROM (SELECT {rate_band(b, f.rate_format)} AS band) x)"


def sql_format(f, b):
    kinds = "FROM creator_rates r WHERE r.creator_id=c.id AND r.is_public"
    return (f"CASE WHEN EXISTS (SELECT 1 {kinds}) THEN EXISTS (SELECT 1 {kinds} "
            f"AND lower(r.deliverable_type)=ANY({b.lower(f.format)})) END")


def sql_completed(f, b):
    return bounds("COALESCE(rs.review_count,0)", f.min_completed, f.max_completed, b)


VISIBLE_LISTS = ("l.org_id=%(org)s AND (l.owner_member_id=%(member)s OR l.visibility='organization' "
                 "OR (l.visibility='branch' AND l.branch_id IS NOT NULL AND l.branch_id=%(home)s::uuid))")
IN_ANY_LIST = ("EXISTS (SELECT 1 FROM creator_list_items i JOIN creator_lists l ON l.id=i.list_id "
               f"WHERE i.creator_id=c.id AND {VISIBLE_LISTS})")
IN_MY_LIST = ("EXISTS (SELECT 1 FROM creator_list_items i JOIN creator_lists l ON l.id=i.list_id "
              "WHERE i.creator_id=c.id AND l.org_id=%(org)s AND l.owner_member_id=%(member)s)")
HAS_DEAL = "EXISTS (SELECT 1 FROM deals d WHERE d.org_id=%(org)s AND d.creator_id=c.id AND d.status {} )"
EVENT_GUEST = ("EXISTS (SELECT 1 FROM event_registrations er JOIN events e ON e.id=er.event_id WHERE e.org_id=%(org)s "
               "AND er.creator_id=c.id AND er.status IN ('confirmed','attended'))")
AWAITING = ("EXISTS (SELECT 1 FROM outreach_handoff_requests h WHERE h.org_id=%(org)s AND h.creator_id=c.id "
            "AND h.status IN ('pending','escalated') AND h.kind<>'notify_when_free')")
DELEGATED = ("EXISTS (SELECT 1 FROM outreach_delegations d JOIN outreach_claims oc ON oc.id=d.claim_id "
             "WHERE d.org_id=%(org)s AND oc.creator_id=c.id AND d.delegate_member_id=%(member)s AND d.status='active' "
             "AND oc.released_at IS NULL)")
SAME_BRANCH = "(%(home)s::uuid IS NULL OR chip.branch_id=%(home)s::uuid)"


def any_of(values, cases):
    """OR of the SQL for each chosen option. Options without SQL are ignored (the API rejects unknown ones)."""
    parts = [cases[v] for v in values if v in cases]
    return "(" + " OR ".join(parts) + ")" if parts else "false"


def sql_relationship(f, b):
    states = b.add([v for v in f.relationship if v != "saved"])
    saved = f" OR {IN_ANY_LIST}" if "saved" in f.relationship else ""
    return f"(rel.state=ANY({states}){saved})"


def sql_ownership(f, b):
    return ("(rel.state IN ('being_contacted','engaged') AND " + any_of(f.ownership, {
        "mine": "chip.owner_member_id=%(member)s", "branch": SAME_BRANCH, "other": f"NOT {SAME_BRANCH}"}) + ")")


def sql_listed(f, b):
    return any_of(f.listed, {"any": IN_ANY_LIST, "mine": IN_MY_LIST})


def sql_deals(f, b):
    return any_of(f.deals, {"in_progress": HAS_DEAL.format("NOT IN ('completed','cancelled')"),
                            "previous_campaign": HAS_DEAL.format("='completed'"), "event_participant": EVENT_GUEST})


def sql_handoff(f, b):
    return any_of(f.handoff, {"awaiting": AWAITING, "delegated": DELEGATED})


@dataclass(frozen=True)
class Filter:
    tier: Callable                         # "basic", "advanced" or "rates" for these values
    active: Callable
    sql: Callable


def tier(name):
    return lambda f: name


REGISTRY = {
    "genre": Filter(tier("basic"), lambda f: bool(f.genre), sql_genre),
    "platform": Filter(tier("basic"), lambda f: bool(f.platform), sql_platform),
    "city": Filter(tier("basic"), lambda f: bool(f.city), sql_city),
    "followers": Filter(lambda f: "advanced" if f.max_followers is not None else "basic",
                        lambda f: bool(f.min_followers) or f.max_followers is not None, sql_followers),
    "segment": Filter(tier("advanced"), lambda f: bool(f.segment), sql_segment),
    "er": Filter(tier("advanced"), lambda f: f.min_er is not None or f.max_er is not None, sql_er),
    "views": Filter(tier("advanced"), lambda f: f.min_views is not None or f.max_views is not None, sql_views),
    "language": Filter(tier("advanced"), lambda f: bool(f.language), sql_language),
    "verification": Filter(tier("advanced"), lambda f: bool(f.verification), sql_verification),
    "representation": Filter(tier("advanced"), lambda f: bool(f.representation), sql_representation),
    "joined": Filter(tier("advanced"), lambda f: f.joined_within_days is not None, sql_joined),
    "account": Filter(tier("advanced"), lambda f: bool(f.account), sql_account),
    "audience_geo": Filter(tier("advanced"), lambda f: bool(f.audience_geo), sql_audience_geo),
    "audience_age": Filter(tier("advanced"), lambda f: bool(f.audience_age), sql_audience_age),
    "rate": Filter(tier("rates"), lambda f: f.rate_max is not None, sql_rate),
    "format": Filter(tier("rates"), lambda f: bool(f.format), sql_format),
    "completed": Filter(tier("advanced"), lambda f: f.min_completed is not None or f.max_completed is not None, sql_completed),
    "relationship": Filter(tier("basic"), lambda f: bool(f.relationship), sql_relationship),
    "ownership": Filter(tier("advanced"), lambda f: bool(f.ownership), sql_ownership),
    "listed": Filter(tier("advanced"), lambda f: bool(f.listed), sql_listed),
    "deals": Filter(tier("advanced"), lambda f: bool(f.deals), sql_deals),
    "handoff": Filter(tier("advanced"), lambda f: bool(f.handoff), sql_handoff),
}

# Tabs and exclusions, as conditions over the columns of the `scored` query.
TABS = {
    "available": "rel.state IN ('available','worked_with_before')",
    "new": "c.created_at>=now()-make_interval(days=>(SELECT int_value FROM module_limits WHERE key='search_new_days'))",
    "saved": IN_ANY_LIST,
    "worked": "(rel.state='worked_with_before' OR " + HAS_DEAL.format("IS NOT NULL") + ")",
}
EXCLUDES = {
    "in_list": IN_ANY_LIST,
    "invited": ("EXISTS (SELECT 1 FROM invitations i WHERE i.org_id=%(org)s AND i.creator_id=c.id "
                "AND i.status='invited' AND i.expires_at>now())"),
    "busy": "rel.state IN ('engaged','being_contacted','manager_in_contact')",
    "cooling": "rel.state='cooling_down'",
}
HAYSTACK = ("CROSS JOIN LATERAL (SELECT lower(concat_ws(' ',c.display_name,c.handle,c.headline,c.city,c.bio,"
            "(SELECT string_agg(g.name,' ') FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id "
            "WHERE cg.creator_id=c.id))) AS text) hay")
AVAILABLE_STATES = "('available','worked_with_before')"
BUSY_STATES = "('being_contacted','engaged','manager_in_contact')"
HIDE_KEEPS = "('available','worked_with_before','cooling_down')"
SORTS = {  # key: ORDER BY expression
    "relevant": "met DESC, rating DESC NULLS LAST",
    "name": "display_name",
    "er": "pm_er DESC NULLS LAST",
    "views": "pm_views DESC NULLS LAST",
    "size": "pm_size DESC NULLS LAST",
    "experience": "reviews DESC",
    "rate": "rate_band ASC NULLS LAST",
    "active": "pm_active DESC NULLS LAST",
    "joined": "created_at DESC",
}


# ---------------------------------------------------------------- validation and permissions
def leaves(filters):
    """The top-level filters and every group member of the advanced rule."""
    found = [filters]
    stack = [filters.advanced] if filters.advanced else []
    while stack:
        node = stack.pop()
        for item in node.items:
            stack.append(item) if isinstance(item, Group) else found.append(item)
    return found


def depth(node):
    return 1 + max((depth(i) for i in node.items if isinstance(i, Group)), default=0)


def tiers(filters, sort_needs_rates=False):
    used = {"rates"} if sort_needs_rates else set()
    for leaf in leaves(filters):
        used |= {flt.tier(leaf) for flt in REGISTRY.values() if flt.active(leaf)}
    if filters.exclude or filters.advanced:
        used.add("advanced")
    return used


def option_values(conn):
    out = {}
    for row in conn.execute("SELECT filter_id,value FROM discover_filter_options"):
        out.setdefault(row["filter_id"], set()).add(row["value"])
    return out


def check_filters(conn, filters, sort=None):
    """Reject values the option tables do not list, oversized rules and unknown filter ids. Returns the sort row."""
    options = option_values(conn)
    for leaf in leaves(filters):
        for name in ("segment", "verification", "representation", "account", "relationship", "ownership", "listed",
                     "deals", "handoff"):
            bad = [v for v in getattr(leaf, name) if v not in options.get(name, set())]
            if bad:
                raise HTTPException(422, f"Unknown {name}: {bad[0]}")
    if filters.tab not in options.get("tab", set()):
        raise HTTPException(422, f"Unknown tab: {filters.tab}")
    bad = [v for v in filters.exclude if v not in options.get("exclude", set())]
    if bad:
        raise HTTPException(422, f"Unknown exclusion: {bad[0]}")
    bad = [v for v in filters.preferred if v not in REGISTRY]
    if bad:
        raise HTTPException(422, f"Unknown filter: {bad[0]}")
    limit = conn.execute("SELECT int_value FROM module_limits WHERE key='search_max_advanced'").fetchone()["int_value"]
    if filters.advanced and (len(leaves(filters)) - 1 > limit or depth(filters.advanced) > 4):
        raise HTTPException(422, "The advanced rule is too large")
    row = conn.execute("SELECT key,needs_rates FROM discover_sorts WHERE key=COALESCE(%s,(SELECT key FROM discover_sorts WHERE is_default))",
                       (sort,)).fetchone()
    if row is None:
        raise HTTPException(422, f"Unknown sort: {sort}")
    return row


def check_access(conn, uid, org_id, filters, sort=None):
    """Search needs the search permission; advanced filters, exclusions and rules need the advanced one; filtering or
    sorting by rates needs the rate permission, because a threshold search would reveal them."""
    sort_row = check_filters(conn, filters, sort)
    used = tiers(filters, sort_row["needs_rates"])
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCH_RUN, collection=True, conditions=("view_only",))
    if "advanced" in used:
        require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCH_ADVANCED, collection=True, conditions=("view_only",))
    if "rates" in used:
        require_org(conn, uid, org_id, k.ORG_DISCOVER_MEDIAKIT_VIEW_RATES, collection=True)
    return sort_row["key"]


def viewer_of(conn, uid, org_id):
    member = membership(conn, uid, org_id)
    currency = conn.execute("SELECT base_currency::text AS c FROM organizations WHERE id=%s", (org_id,)).fetchone()["c"]
    return Viewer(uid, org_id, member["id"], member["home_branch_id"], currency)


# ---------------------------------------------------------------- the search
def group_sql(node, b):
    parts = []
    for item in node.items:
        part = group_sql(item, b) if isinstance(item, Group) else leaf_sql(item, b)
        if part:
            parts.append(part)
    return "(" + f" {node.op} ".join(parts) + ")" if parts else None


def leaf_sql(leaf, b):
    parts = [f"(({flt.sql(leaf, b)}) IS TRUE)" for flt in REGISTRY.values() if flt.active(leaf)]
    return "(" + " AND ".join(parts) + ")" if parts else None


def count_of(names, test):
    return "(0" + "".join(f" + ({n} {test})::int" for n in names) + ")"


def search(conn, viewer, filters, *, sort=None, limit=30, offset=0, created_after=None, scope=None, scope_params=None):
    """Run one search. Returns the page of creators (Discover card rows) and the counts the page shows.

    `scope` is a fixed SQL condition from another directory (creator Network, agency talent) that narrows the same
    search to its visible creators. It is never user text; `scope_params` are its bound values.
    """
    sort = sort or conn.execute("SELECT key FROM discover_sorts WHERE is_default").fetchone()["key"]
    b = Build(viewer, filters.platform)
    if scope_params:
        b.params.update(scope_params)
    cap = conn.execute("SELECT int_value FROM module_limits WHERE key='search_max_results'").fetchone()["int_value"]
    tokens = filters.q.lower().split()
    if len(tokens) > conn.execute("SELECT int_value FROM module_limits WHERE key='search_max_tokens'").fetchone()["int_value"]:
        raise HTTPException(422, "Too many words in the search text")
    active = {fid: flt for fid, flt in REGISTRY.items() if flt.active(filters)}
    mandatory = [fid for fid in active if fid not in filters.preferred]
    columns = [f"({flt.sql(filters, b)}) AS m_{fid}" for fid, flt in active.items()]
    adv = group_sql(filters.advanced, b) if filters.advanced else None
    excluded = " OR ".join(f"({EXCLUDES[e]})" for e in filters.exclude if e in EXCLUDES) or "false"
    lock = rules(conn, viewer.org_id)["manager_contact_lock"] if viewer.org_id else "off"
    b.params["lock_on"] = lock != "off"
    sort_sql = SORTS.get(sort, SORTS["relevant"])
    rate = rate_band(b) if sort == "rate" else "NULL::numeric"
    text = ""
    for token in tokens:
        text += f" AND position({b.add(token)}::text IN hay.text)>0"
    since = ""
    if created_after is not None:
        since = f" AND c.created_at>{b.add(created_after)}"
    haystack = HAYSTACK if tokens else ""
    tab_columns = ", ".join(f"({sql}) AS t_{name}" for name, sql in TABS.items())
    ids = list(active)
    miss = count_of([f"m_{f}" for f in mandatory], "IS FALSE")
    nodata = count_of([f"m_{f}" for f in mandatory], "IS NULL")
    ok = f"{miss}=0 AND {nodata}=0" if filters.strict else f"{miss}<=1"
    hide = f" AND rel_state IN {HIDE_KEEPS}" if filters.hide_unavailable else ""
    selected = f"t_{filters.tab}" if filters.tab in TABS else "true"
    cte = f"""
    WITH scored AS (
      SELECT c.id,c.display_name,c.created_at,rs.avg_rating AS rating,COALESCE(rs.review_count,0) AS reviews,
             pm.er AS pm_er,pm.views AS pm_views,pm.size AS pm_size,pm.active AS pm_active,{rate} AS rate_band,
             rel.state AS rel_state,(c.verification_status IS DISTINCT FROM 'verified') AS unverified,chip.owner_member_id,chip.branch_id AS owner_branch_id,
             {", ".join(columns + [f"({adv or 'true'}) AS adv_ok"] + [f"({excluded}) AS excluded"])},
             {tab_columns}
      FROM creators c
      JOIN users u ON u.id=c.owner_user_id AND u.status='active' AND u.deleted_at IS NULL
      LEFT JOIN v_creator_rating_summary rs ON rs.creator_id=c.id
      LEFT JOIN LATERAL (SELECT avg(p.engagement_rate) AS er,avg(p.avg_views) AS views,max(p.follower_count) AS size,
                                max(p.last_synced_at) AS active
                         FROM creator_platforms p WHERE {b.plats()}) pm ON true
      LEFT JOIN v_outreach_chip chip ON chip.org_id=%(org)s AND chip.creator_id=c.id
      CROSS JOIN LATERAL (SELECT CASE
          WHEN chip.chip IS NOT NULL AND chip.chip<>'worked_with_before' THEN chip.chip
          WHEN %(lock_on)s::boolean AND EXISTS (SELECT 1 {_CONTACTS} AND cm.creator_id=c.id) THEN 'manager_in_contact'
          ELSE COALESCE(chip.chip,'available') END AS state) rel
      {haystack}
      WHERE c.status='active' AND c.is_discoverable{text}{since}{scope or ''}
    ), tally AS (
      SELECT s.*,{miss} AS miss,{nodata} AS nodata,{count_of([f"m_{f}" for f in ids], "IS TRUE")} AS met,
             {ok} AS ok
      FROM scored s WHERE s.adv_ok AND NOT s.excluded{hide}
    )"""
    tabs = ",".join(f"count(*) FILTER (WHERE ok AND t_{name}) AS tab_{name}" for name in TABS)
    blockers = "".join(
        f",count(*) FILTER (WHERE {selected} AND ({miss}-(m_{f} IS FALSE)::int)=0 AND ({nodata}-(m_{f} IS NULL)::int)=0) AS gain_{f}"
        for f in mandatory)
    absent = "".join(f",count(*) FILTER (WHERE {selected} AND miss=0 AND nodata>0 AND m_{f} IS NULL) AS absent_{f}" for f in mandatory)
    totals = conn.execute(cte + f"""
        SELECT count(*) FILTER (WHERE ok AND {selected}) AS total,
               count(*) FILTER (WHERE ok) AS everyone,{tabs},
               count(*) FILTER (WHERE ok AND {selected} AND rel_state IN {AVAILABLE_STATES}) AS g_available,
               count(*) FILTER (WHERE ok AND {selected} AND rel_state IN {BUSY_STATES}) AS g_busy,
               count(*) FILTER (WHERE ok AND {selected} AND unverified) AS g_unverified,
               count(*) FILTER (WHERE miss=0 AND nodata>0 AND {selected}) AS hidden_no_data{blockers}{absent}
        FROM tally""", b.params).fetchone()
    total = totals["total"]
    room = max(0, min(limit, cap - offset))
    missing = count_list(mandatory, "IS FALSE")
    unknown = count_list(mandatory, "IS NULL")
    page = conn.execute(cte + f"""
        SELECT id,rel_state,owner_member_id,miss,nodata,met,{len(ids)} AS applied,{missing} AS missing,{unknown} AS no_data
        FROM tally WHERE ok AND {selected}
        ORDER BY {sort_sql},display_name,id LIMIT %(page_limit)s OFFSET %(page_offset)s
        """, {**b.params, "page_limit": room, "page_offset": offset}).fetchall() if room else []
    rows = creators_of(conn, page)
    groups = {"available": totals["g_available"], "busy": totals["g_busy"], "unverified": totals["g_unverified"]}
    groups["other"] = total - groups["available"] - groups["busy"]
    gains = {f: totals[f"gain_{f}"] for f in mandatory}
    best = max(gains, key=gains.get) if gains and total == 0 else None
    return {
        "creators": rows, "total": total, "sort": sort, "max_results": cap,
        "next_offset": offset + room if room and offset + room < min(total, cap) else None,
        "tabs": {name: totals[f"tab_{name}"] for name in TABS} | {"recommended": totals["everyone"]},
        "groups": groups,
        "no_data": {"count": totals["hidden_no_data"] if filters.strict else 0,
                    "filters": [f for f in mandatory if filters.strict and totals[f"absent_{f}"]]},
        "blocker": {"id": best, "gain": gains[best]} if best and gains[best] > 0 else None,
    }


def count_list(ids, test):
    names = ", ".join(f"CASE WHEN m_{f} {test} THEN '{f}' END" for f in ids)  # ids are REGISTRY keys, not user input
    return f"array_remove(ARRAY[{names}]::text[], NULL)" if ids else "'{}'::text[]"


def creators_of(conn, page):
    """The Discover card rows for one page, in page order, with the relationship status and match details."""
    if not page:
        return []
    found = {r["id"]: r for r in conn.execute(
        "SELECT result.*,cr.created_at AS joined_at FROM (" + PROFILE + " WHERE c.id=ANY(%s::uuid[])) result "
        "JOIN creators cr ON cr.id=result.id", ([p["id"] for p in page],)).fetchall()}
    out = []
    for p in page:
        row = found.get(p["id"])
        if row is None:
            continue
        status = "match" if not p["miss"] and not p["nodata"] else "close" if p["miss"] else "nodata"
        out.append({**row, "outreach_status": p["rel_state"], "outreach_owner_member_id": p["owner_member_id"],
                    "match": {"status": status, "met": p["met"], "total": p["applied"], "missing": p["missing"],
                              "no_data": p["no_data"]}})
    return out


# ---------------------------------------------------------------- endpoints
def parse_query(request: Request) -> SearchRequest:
    """Query parameters to a validated SearchRequest. Repeat a parameter for a list; `advanced` is JSON."""
    lists = {name for name, field in SearchRequest.model_fields.items() if get_origin(field.annotation) is list}
    data = {}
    for key, value in request.query_params.multi_items():
        if key in lists:
            data.setdefault(key, []).append(value)
        elif key in data:
            raise HTTPException(422, f"{key} was sent twice")
        else:
            data[key] = value
    try:
        return SearchRequest.model_validate(data)
    except ValidationError as error:
        raise HTTPException(422, json.loads(error.json(include_url=False, include_context=False, include_input=False))) from None


@router.get("/organizations/{org_id}/creators")
def discover(org_id: UUID, request: Request, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCH_RUN, collection=True, conditions=("view_only",))
    query = parse_query(request)
    sort = check_access(conn, uid, org_id, query, query.sort)
    return search(conn, viewer_of(conn, uid, org_id), query, sort=sort, limit=query.limit, offset=query.offset)


@router.get("/organizations/{org_id}/discover/filters")
def filter_options(org_id: UUID, ctx: Context):
    """Everything the filter panel offers, read from the database. Rate-derived lists need the rate permission."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_DISCOVER_SEARCH_RUN, collection=True, conditions=("view_only",))
    advanced = bool(org_grant(conn, uid, org_id, k.ORG_DISCOVER_SEARCH_ADVANCED, collection=True, conditions=("view_only",)))
    rates = bool(org_grant(conn, uid, org_id, k.ORG_DISCOVER_MEDIAKIT_VIEW_RATES, collection=True))
    viewer = viewer_of(conn, uid, org_id)
    options = {}
    for row in conn.execute("SELECT * FROM discover_filter_options ORDER BY filter_id,position,value"):
        entry = {"value": row["value"], "label": row["label"]}
        if row["min_value"] is not None or row["max_value"] is not None:
            entry |= {"min": row["min_value"], "max": row["max_value"]}
        options.setdefault(row["filter_id"], []).append(entry)
    visible = "c.status='active' AND c.is_discoverable"
    options["genre"] = conn.execute("SELECT slug::text AS value,name AS label FROM genres ORDER BY name,id").fetchall()
    options["platform"] = conn.execute(
        "SELECT code AS value,label FROM creator_platform_options WHERE is_active ORDER BY sort_order,code").fetchall()
    options["language"] = conn.execute(
        "SELECT code AS value,label FROM creator_language_options WHERE is_active ORDER BY sort_order,code").fetchall()
    options["city"] = conn.execute(f"SELECT DISTINCT c.city AS value,c.city AS label FROM creators c WHERE {visible} "
                                   "AND c.city IS NOT NULL ORDER BY c.city").fetchall()
    for name, dimensions in (("audience_geo", ("country", "city")), ("audience_age", ("age",))):
        options[name] = conn.execute(f"""
            SELECT DISTINCT a.bucket AS value,a.bucket AS label FROM creator_audience_breakdown a
            JOIN creator_platforms p ON p.id=a.platform_id JOIN creators c ON c.id=p.creator_id
            WHERE {visible} AND a.dimension=ANY(%s) ORDER BY a.bucket""", (list(dimensions),)).fetchall()
    if rates:
        options["format"] = conn.execute(f"""
            SELECT DISTINCT lower(r.deliverable_type) AS value,lower(r.deliverable_type) AS label FROM creator_rates r
            JOIN creators c ON c.id=r.creator_id WHERE {visible} AND r.is_public ORDER BY 1""").fetchall()
    sorts = [dict(r, allowed=rates or not r["needs_rates"]) for r in conn.execute(
        "SELECT key,label,needs_rates,is_default FROM discover_sorts ORDER BY position")]
    limits = {r["key"]: r["int_value"] for r in conn.execute(
        "SELECT key,int_value FROM module_limits WHERE module='discover'")}
    return {"options": options, "sorts": sorts, "limits": limits, "currency": viewer.currency,
            "presets": conn.execute("SELECT key,label,filters FROM discover_presets ORDER BY position").fetchall(),
            "filters": list(REGISTRY), "can": {"advanced": advanced, "rates": rates}}
