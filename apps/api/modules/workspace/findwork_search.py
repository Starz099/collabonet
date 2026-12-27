"""Find Work search, creator side: open briefs and walk-in events, filtered, sorted and paged in the database.

The same engine shape as the company Discover search (discover_search.py). A filter evaluates to TRUE, FALSE or NULL per
brief or event; NULL means the brief or event does not say (no genre, no deadline) or the creator has not shared the
data (no follower count, no rates). Mandatory filters remove items (Strict: FALSE and NULL both remove; Flexible: one
FALSE is allowed and NULL stays). Preferred filters only rank. An advanced AND/OR rule (depth 4, at most
`findwork_max_advanced` conditions) runs on top. Values reach SQL only as bound parameters; SQL text is assembled from
fixed fragments. Option lists, sorts and limits are rows (migration 0130).

`search` serves the Find Work feed and the saved-search alerts, so a saved filter object means the same in both.
"""
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal, get_origin
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import Field, StringConstraints, ValidationError, model_validator

from modules.rbac import keys as k

from .access import creator_grant, require_creator
from .schemas import Input, Platform

Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]
Codes = Annotated[list[Code], Field(max_length=30)]
Ids = Annotated[list[UUID], Field(max_length=30)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Days = Annotated[int, Field(ge=0, le=3650)]
Int = Annotated[int, Field(ge=0, le=2147483647)]
KINDS = ("briefs", "events")
LIST_FIELDS = ("genre", "genre_not", "status", "platform", "brand", "brand_not", "currency", "compensation", "format",
               "workload", "language", "location", "time_of_day", "duration", "city", "preferred")
OPTIONAL_FIELDS = ("min_rating", "pay_min", "pay_max", "budget_min", "budget_max", "deadline_days", "deadline_from",
                   "deadline_to", "posted_days", "first_due_days", "max_required_followers", "date_days", "date_from",
                   "date_to", "paid", "approval", "sort", "limit", "offset")


def _listed(value):
    if value is None:
        return []
    items = [value] if isinstance(value, str) else list(value)
    return [i.strip() if isinstance(i, str) else i for i in items if not (isinstance(i, str) and not i.strip())]


class Fields(Input):
    """Every filter. A group of an advanced rule holds these too. Filters of the other kind are rejected."""
    negate: bool = False                                # NOT this condition (an advanced rule only; top level ignores it)
    # both kinds
    my_genres: bool = False
    genre: Codes = []                       # genre slug or name, include
    genre_not: Codes = []                   # exclude
    genre_mode: Literal["any", "all"] = "any"
    genre_none: bool = False                # include items that give no genre
    no_clash: bool = False
    status: Codes = []
    platform: Annotated[list[Platform], Field(max_length=12)] = []
    brand: Ids = []
    brand_not: Ids = []
    min_rating: Annotated[Decimal, Field(ge=0, le=5, max_digits=3, decimal_places=2)] | None = None
    has_spots: bool = False
    # briefs
    eligible: bool = False
    my_platforms: bool = False
    pays_rate: bool = False
    worked_with: bool = False
    hide_applied: bool = False
    pay_min: Amount | None = None
    pay_max: Amount | None = None
    budget_min: Amount | None = None
    budget_max: Amount | None = None
    currency: Codes = []
    compensation: Codes = []
    format: Codes = []
    workload: Codes = []
    has_criteria: bool = False
    has_attachments: bool = False
    language: Codes = []
    deadline_days: Days | None = None
    deadline_from: date | None = None
    deadline_to: date | None = None
    posted_days: Days | None = None
    first_due_days: Days | None = None
    max_required_followers: Int | None = None
    pays_on_time: bool = False
    location: Codes = []                    # remote, onsite, hybrid or a city
    # events
    can_join: bool = False
    date_days: Days | None = None
    date_from: date | None = None
    date_to: date | None = None
    time_of_day: Codes = []
    duration: Codes = []
    city: Codes = []
    my_city: bool = False
    online: bool = False
    paid: Literal["paid", "unpaid"] | None = None
    approval: Literal["instant", "host"] | None = None

    @model_validator(mode="before")
    @classmethod
    def tidy(cls, data):
        """Query strings and saved searches: one value instead of a list, and blanks."""
        if not isinstance(data, dict):
            return data
        data = dict(data)
        for name in LIST_FIELDS:
            if name in data:
                data[name] = _listed(data[name])
        for name in OPTIONAL_FIELDS:
            if name in data and data[name] in ("", None):
                data.pop(name)
        return data

    @model_validator(mode="after")
    def ranges(self):
        for low, high in (("pay_min", "pay_max"), ("budget_min", "budget_max"), ("deadline_from", "deadline_to"),
                          ("date_from", "date_to")):
            a, b = getattr(self, low), getattr(self, high)
            if a is not None and b is not None and a > b:
                raise ValueError(f"{low} cannot be above {high}")
        return self


class Group(Input):
    op: Literal["AND", "OR"]
    negate: bool = False
    items: Annotated[list["Group | Fields"], Field(min_length=1, max_length=25)]


class Filters(Fields):
    """What a saved search stores and what the Find Work page sends."""
    kind: Literal["briefs", "events"] = "briefs"
    q: Annotated[str, Field(max_length=120)] = ""
    strict: bool = True
    preferred: Codes = []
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


class Query(Filters):
    sort: Code | None = None
    limit: Annotated[int, Field(ge=1, le=50)] = 12
    offset: Annotated[int, Field(ge=0, le=100000)] = 0


Group.model_rebuild()


# ---------------------------------------------------------------- the viewer
@dataclass
class Me:
    """What the search knows about the creator. Rates, calendar and the rate floor only with their own keys."""
    creator_id: UUID
    city: str | None
    verified: bool
    genre_ids: list[int]
    genres: list[str]
    followers: dict           # platform -> follower count (None when not shared)
    platforms: list[str]
    rates: bool               # may read the creator's rate card
    calendar: bool            # may read the creator's calendar
    floor: dict | None        # {"amount", "currency"} with creator.profile.rate_floor.view
    can: dict = field(default_factory=dict)
    manager: dict | None = None

    @property
    def max_followers(self):
        known = [n for n in self.followers.values() if n is not None]
        return max(known) if known else None


def me_of(conn, uid, creator_id):
    row = conn.execute("""
        SELECT c.city,c.verification_status='verified' AS verified,
            ARRAY(SELECT cg.genre_id FROM creator_genres cg WHERE cg.creator_id=c.id ORDER BY 1) AS genre_ids,
            ARRAY(SELECT g.name FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id WHERE cg.creator_id=c.id
                  ORDER BY g.name) AS genres,
            COALESCE((SELECT jsonb_object_agg(x.platform,x.n) FROM (SELECT p.platform::text AS platform,
                      max(p.follower_count) AS n FROM creator_platforms p WHERE p.creator_id=c.id GROUP BY 1) x),'{}') AS followers
        FROM creators c WHERE c.id=%s""", (creator_id,)).fetchone()
    grant = lambda key: creator_grant(conn, uid, creator_id, key)  # noqa: E731
    floor = None
    if grant(k.CREATOR_PROFILE_RATE_FLOOR_VIEW):
        floor = conn.execute("""SELECT min_rate_floor AS amount,min_rate_currency AS currency FROM creator_private_settings
                                WHERE creator_id=%s AND min_rate_floor IS NOT NULL""", (creator_id,)).fetchone()
    view = grant(k.CREATOR_FINDWORK_BRIEFS_VIEW) or grant(k.CREATOR_FINDWORK_EVENTS_VIEW)
    keys = {"apply": k.CREATOR_FINDWORK_BRIEFS_APPLY, "save": k.CREATOR_FINDWORK_BRIEFS_SAVE,
            "withdraw": k.CREATOR_FINDWORK_APPLICATIONS_WITHDRAW, "events": k.CREATOR_FINDWORK_EVENTS_VIEW,
            "join": k.CREATOR_FINDWORK_EVENTS_JOIN, "leave": k.CREATOR_FINDWORK_EVENTS_LEAVE,
            "briefs": k.CREATOR_FINDWORK_BRIEFS_VIEW}
    can = {name: grant(key) is not None for name, key in keys.items()}
    manager = None
    if view and view["manager_id"]:
        manager = {"id": view["manager_id"], "ask_me_first": bool(view["ask_me_first"])}
    return Me(creator_id, row["city"], row["verified"], list(row["genre_ids"]), list(row["genres"]), row["followers"],
              sorted(row["followers"]), grant(k.CREATOR_PROFILE_MEDIAKIT_VIEW) is not None,
              grant(k.CREATOR_CALENDAR_ENTRIES_VIEW) is not None, floor, can, manager)


# ---------------------------------------------------------------- SQL pieces
class Build:
    """Collects bound parameters under unique names."""

    def __init__(self, conn, me):
        self.conn = conn
        self.me = me
        self.params = {"creator": me.creator_id, "my_genres": me.genre_ids, "my_plats": me.platforms,
                       "cal": me.calendar, "rates": me.rates, "verified": me.verified, "maxfol": me.max_followers,
                       "my_city": (me.city or "").lower() or None}
        self.count = 0

    def add(self, value):
        name = f"v{self.count}"
        self.count += 1
        self.params[name] = value
        return f"%({name})s"

    def lower(self, values):
        return self.add([str(v).lower() for v in values])

    def genre_ids(self, values):
        v = [str(x).lower() for x in values]
        return [r["id"] for r in self.conn.execute(
            "SELECT id FROM genres WHERE lower(slug::text)=ANY(%s) OR lower(name)=ANY(%s)", (v, v)).fetchall()]


def bounds(column, low, high, b):
    parts = []
    if low is not None:
        parts.append(f"{column}>={b.add(low)}")
    if high is not None:
        parts.append(f"{column}<={b.add(high)}")
    return " AND ".join(parts) or "true"


def option_band(kind, filter_id, column, values, b):
    """The column falls inside one of the chosen option rows' [min_value, max_value]."""
    return (f"EXISTS (SELECT 1 FROM findwork_filter_options fo WHERE fo.kind='{kind}' AND fo.filter_id='{filter_id}' "
            f"AND fo.value=ANY({b.add(list(values))}) AND {column}>=fo.min_value AND (fo.max_value IS NULL OR {column}<=fo.max_value))")


def window(column, days, low, high, b):
    """Within `days` from now, and/or between two dates (inclusive)."""
    parts = []
    if days is not None:
        parts.append(f"{column}<=now()+make_interval(days=>{b.add(days)})")
    if low is not None:
        parts.append(f"{column}>={b.add(low)}::date")
    if high is not None:
        parts.append(f"{column}<{b.add(high)}::date+1")
    return " AND ".join(parts) or "true"


# Both kinds use these column names in `scored`: x.genre_ids, x.plats, x.spots_left, rt.rating, st.my_status, fl.saved.
def sql_genre(f, b):
    ids = set(b.genre_ids(f.genre))
    if f.my_genres:
        ids |= set(b.me.genre_ids)
    op = "@>" if f.genre_mode == "all" else "&&"
    none = "TRUE" if f.genre_none else "NULL"
    return f"CASE WHEN cardinality(x.genre_ids)=0 THEN {none} ELSE x.genre_ids {op} {b.add(sorted(ids))}::int[] END"


def sql_genre_not(f, b):
    return f"NOT (x.genre_ids && {b.add(b.genre_ids(f.genre_not))}::int[])"


def sql_platform(f, b):
    return f"CASE WHEN cardinality(x.plats)=0 THEN NULL ELSE x.plats && {b.add(list(f.platform))}::social_platform[] END"


def sql_brand(f, b):
    return f"o.id=ANY({b.add(list(f.brand))}::uuid[])"


def sql_brand_not(f, b):
    return f"o.id<>ALL({b.add(list(f.brand_not))}::uuid[])"


def sql_rating(f, b):
    return f"CASE WHEN rt.rating IS NULL THEN NULL ELSE rt.rating>={b.add(f.min_rating)} END"


def sql_spots(f, b):
    return "x.spots_left>0"


# briefs ------------------------------------------------------------------------------------------
B_FOLLOWERS = ("CASE WHEN b.min_followers IS NULL THEN TRUE WHEN fol.n IS NULL THEN NULL "
               "ELSE fol.n>=b.min_followers END")
B_ELIGIBLE = f"(({B_FOLLOWERS}) AND x.spots_left>0 AND (b.deadline IS NULL OR b.deadline>now()))"
B_RATE = "CASE WHEN ask.amount IS NULL THEN NULL ELSE x.ppc>=ask.amount END"
B_DATES = ("ARRAY(SELECT (d.due_at AT TIME ZONE 'UTC')::date FROM brief_deliverables d WHERE d.brief_id=b.id "
           "AND d.due_at IS NOT NULL) || (b.deadline AT TIME ZONE 'UTC')::date")
B_CLASH = (f"CASE WHEN NOT %(cal)s::boolean OR (b.deadline IS NULL AND x.first_due IS NULL) THEN NULL "
           f"ELSE NOT EXISTS (SELECT 1 FROM busy WHERE busy.day=ANY({B_DATES})) END")
B_MY_PLATFORMS = ("CASE WHEN cardinality(x.plats)=0 THEN NULL "
                  "ELSE x.plats && %(my_plats)s::text[]::social_platform[] END")
B_GENRE_FIT = ("CASE WHEN cardinality(x.genre_ids)=0 OR cardinality(%(my_genres)s::int[])=0 THEN NULL "
               "ELSE x.genre_ids && %(my_genres)s::int[] END")
B_DEADLINE_FIT = "CASE WHEN b.deadline IS NULL THEN NULL ELSE b.deadline>now()+interval '72 hours' END"
DONE = "('applied','shortlisted','accepted','not_selected')"


def b_status(f, b):
    parts = []
    if "saved" in f.status:
        parts.append("fl.saved")
    rest = [s for s in f.status if s != "saved"]
    if rest:
        parts.append(f"st.my_status=ANY({b.add(rest)})")
    return "(" + " OR ".join(parts) + ")" if parts else "false"


def b_workload(f, b):
    return f"CASE WHEN x.qty IS NULL THEN NULL ELSE {option_band('briefs', 'workload', 'x.qty', f.workload, b)} END"


def b_format(f, b):
    return ("CASE WHEN NOT EXISTS (SELECT 1 FROM brief_deliverables d WHERE d.brief_id=b.id AND d.format IS NOT NULL) "
            f"THEN NULL ELSE EXISTS (SELECT 1 FROM brief_deliverables d WHERE d.brief_id=b.id AND d.format=ANY({b.lower(f.format)})) END")


def b_location(f, b):
    v = b.lower(f.location)
    return f"CASE WHEN b.location_mode IS NULL THEN NULL ELSE (b.location_mode=ANY({v}) OR lower(b.location_city)=ANY({v})) END"


def b_pays_on_time(f, b):
    return ("CASE WHEN pt.n=0 THEN NULL ELSE pt.on_time*100>=pt.n*"
            "(SELECT int_value FROM module_limits WHERE key='findwork_on_time_share') END")


@dataclass(frozen=True)
class Filter:
    active: Callable
    sql: Callable
    group: str = "fit"


BRIEFS = {
    "genre": Filter(lambda f: f.my_genres or bool(f.genre), sql_genre, "genre"),
    "genre_not": Filter(lambda f: bool(f.genre_not), sql_genre_not, "genre"),
    "eligible": Filter(lambda f: f.eligible, lambda f, b: B_ELIGIBLE),
    "my_platforms": Filter(lambda f: f.my_platforms, lambda f, b: B_MY_PLATFORMS),
    "pays_rate": Filter(lambda f: f.pays_rate, lambda f, b: B_RATE),
    "no_clash": Filter(lambda f: f.no_clash, lambda f, b: B_CLASH),
    "worked_with": Filter(lambda f: f.worked_with, lambda f, b: (
        "EXISTS (SELECT 1 FROM deals d WHERE d.org_id=b.org_id AND d.creator_id=%(creator)s "
        "AND d.status NOT IN ('draft','cancelled'))")),
    "hide_applied": Filter(lambda f: f.hide_applied and not f.status,
                           lambda f, b: f"(st.my_status IS NULL OR st.my_status NOT IN {DONE})", "status"),
    "status": Filter(lambda f: bool(f.status), b_status, "status"),
    "pay": Filter(lambda f: f.pay_min is not None or f.pay_max is not None,
                  lambda f, b: bounds("x.ppc", f.pay_min, f.pay_max, b), "pay"),
    "budget": Filter(lambda f: f.budget_min is not None or f.budget_max is not None,
                     lambda f, b: bounds("b.budget_amount", f.budget_min, f.budget_max, b), "pay"),
    "currency": Filter(lambda f: bool(f.currency), lambda f, b: f"b.currency=ANY({b.add([c.upper() for c in f.currency])})", "pay"),
    "compensation": Filter(lambda f: bool(f.compensation), lambda f, b: f"b.compensation=ANY({b.lower(f.compensation)})", "pay"),
    "platform": Filter(lambda f: bool(f.platform), sql_platform, "work"),
    "format": Filter(lambda f: bool(f.format), b_format, "work"),
    "workload": Filter(lambda f: bool(f.workload), b_workload, "work"),
    "has_criteria": Filter(lambda f: f.has_criteria, lambda f, b: (
        "EXISTS (SELECT 1 FROM brief_deliverables d WHERE d.brief_id=b.id AND btrim(COALESCE(d.acceptance_criteria,''))<>'')"), "work"),
    "has_attachments": Filter(lambda f: f.has_attachments, lambda f, b: (
        "EXISTS (SELECT 1 FROM brief_attachments a WHERE a.brief_id=b.id)"), "work"),
    "language": Filter(lambda f: bool(f.language), lambda f, b: (
        f"CASE WHEN b.language IS NULL THEN NULL ELSE lower(b.language)=ANY({b.lower(f.language)}) END"), "work"),
    "deadline": Filter(lambda f: f.deadline_days is not None or f.deadline_from is not None or f.deadline_to is not None,
                       lambda f, b: (f"CASE WHEN b.deadline IS NULL THEN NULL ELSE "
                                     f"{window('b.deadline', f.deadline_days, f.deadline_from, f.deadline_to, b)} END"), "time"),
    "posted": Filter(lambda f: f.posted_days is not None,
                     lambda f, b: f"b.published_at>=now()-make_interval(days=>{b.add(f.posted_days)})", "time"),
    "first_due": Filter(lambda f: f.first_due_days is not None, lambda f, b: (
        f"CASE WHEN x.first_due IS NULL THEN NULL ELSE x.first_due<=now()+make_interval(days=>{b.add(f.first_due_days)}) END"), "time"),
    "followers": Filter(lambda f: f.max_required_followers is not None,
                        lambda f, b: f"COALESCE(b.min_followers,0)<={b.add(f.max_required_followers)}", "requirements"),
    "has_spots": Filter(lambda f: f.has_spots, sql_spots, "requirements"),
    "brand": Filter(lambda f: bool(f.brand), sql_brand, "brand"),
    "brand_not": Filter(lambda f: bool(f.brand_not), sql_brand_not, "brand"),
    "rating": Filter(lambda f: f.min_rating is not None, sql_rating, "brand"),
    "pays_on_time": Filter(lambda f: f.pays_on_time, b_pays_on_time, "brand"),
    "location": Filter(lambda f: bool(f.location), b_location, "brand"),
}

BRIEF_FROM = """
FROM briefs b JOIN organizations o ON o.id=b.org_id AND o.status='active'
CROSS JOIN LATERAL (SELECT
    round(b.budget_amount/b.required_creator_count,2) AS ppc,
    b.required_creator_count-(SELECT count(*) FROM applications a WHERE a.brief_id=b.id AND a.status='accepted') AS spots_left,
    (SELECT sum(d.quantity) FROM brief_deliverables d WHERE d.brief_id=b.id) AS qty,
    (SELECT min(d.due_at) FROM brief_deliverables d WHERE d.brief_id=b.id) AS first_due,
    ARRAY(SELECT p.platform FROM brief_platforms p WHERE p.brief_id=b.id ORDER BY 1) AS plats,
    ARRAY(SELECT bg.genre_id FROM brief_genres bg WHERE bg.brief_id=b.id ORDER BY 1) AS genre_ids) x
LEFT JOIN LATERAL (SELECT round(avg(r.overall_rating),2) AS rating,count(*) AS reviews FROM v_public_reviews r
                   WHERE r.org_id=b.org_id AND r.direction='creator_to_brand') rt ON true
LEFT JOIN LATERAL (SELECT count(*) AS n,count(*) FILTER (WHERE m.released_at<=m.due_at+interval '1 day') AS on_time
                   FROM milestones m JOIN deals d ON d.id=m.deal_id
                   WHERE d.org_id=b.org_id AND m.due_at IS NOT NULL AND m.released_at IS NOT NULL) pt ON true
LEFT JOIN LATERAL (SELECT a.id AS application_id,a.status::text AS status,a.shortlisted_at FROM applications a
                   WHERE a.brief_id=b.id AND a.creator_id=%(creator)s ORDER BY a.created_at DESC,a.id LIMIT 1) ap ON true
CROSS JOIN LATERAL (SELECT
    EXISTS (SELECT 1 FROM creator_saved_briefs s WHERE s.brief_id=b.id AND s.creator_id=%(creator)s) AS saved,
    EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id=b.id AND i.creator_id=%(creator)s
            AND (i.status IN ('accepted','held') OR i.status='invited' AND i.expires_at>now())) AS invited,
    EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id=b.id AND i.creator_id=%(creator)s
            AND i.status IN ('invited','accepted')) AS audience_ok) fl
CROSS JOIN LATERAL (SELECT CASE WHEN ap.status='accepted' THEN 'accepted'
    WHEN ap.status='applied' AND ap.shortlisted_at IS NOT NULL THEN 'shortlisted' WHEN ap.status='applied' THEN 'applied'
    WHEN fl.invited THEN 'invited' WHEN ap.status='rejected' THEN 'not_selected' WHEN ap.status='withdrawn' THEN 'withdrawn'
    END AS my_status) st
LEFT JOIN LATERAL (SELECT max(p.follower_count) AS n FROM creator_platforms p WHERE p.creator_id=%(creator)s
                   AND (cardinality(x.plats)=0 OR p.platform=ANY(x.plats))) fol ON true
LEFT JOIN LATERAL (
    -- What the creator would usually charge for this brief: the rate for each deliverable (format, then platform),
    -- times its quantity. Approximate: without a format the lowest rate on that platform is used.
    SELECT CASE WHEN NOT %(rates)s::boolean THEN NULL
        WHEN count(*)=0 THEN (SELECT min(r.amount) FROM creator_rates r WHERE r.creator_id=%(creator)s AND r.currency=b.currency)
        WHEN bool_and(q.rate IS NOT NULL) THEN sum(q.quantity*q.rate) END AS amount
    FROM (SELECT d.quantity,(SELECT min(r.amount) FROM creator_rates r WHERE r.creator_id=%(creator)s AND r.currency=b.currency
              AND (d.platform IS NULL OR r.platform IS NULL OR r.platform=d.platform)
              AND (d.format IS NULL OR lower(r.deliverable_type)=d.format)) AS rate
          FROM brief_deliverables d WHERE d.brief_id=b.id) q) ask ON true"""
BRIEF_WHERE = """b.status='open' AND (b.audience<>'invited_only' OR fl.audience_ok)
    AND NOT EXISTS (SELECT 1 FROM creator_hidden_brands h WHERE h.creator_id=%(creator)s AND h.org_id=b.org_id)
    AND NOT EXISTS (SELECT 1 FROM creator_dismissed_briefs n WHERE n.creator_id=%(creator)s AND n.brief_id=b.id)"""
BRIEF_COLUMNS = f"""b.id,b.org_id,o.name AS org_name,b.currency,b.published_at,b.deadline,b.min_followers,
    b.required_creator_count,x.ppc,x.spots_left,x.qty,x.first_due,x.plats::text[] AS plats,x.genre_ids,rt.rating,
    rt.reviews,b.compensation,st.my_status,fl.saved,ap.application_id,fol.n AS fol_n,ask.amount AS ask,
    ({B_GENRE_FIT}) AS f_genre,({B_FOLLOWERS}) AS f_followers,({B_MY_PLATFORMS}) AS f_platform,({B_RATE}) AS f_rate,
    ({B_DEADLINE_FIT}) AS f_deadline,({B_CLASH}) AS f_clash"""
BRIEF_TEXT = ("(b.title ILIKE {t} OR b.description ILIKE {t} OR o.name ILIKE {t} OR EXISTS (SELECT 1 FROM brief_genres bg "
              "JOIN genres g ON g.id=bg.genre_id WHERE bg.brief_id=b.id AND (g.name ILIKE {t} OR g.slug::text ILIKE {t})))")

# events ------------------------------------------------------------------------------------------
E_FOLLOWERS = ("CASE WHEN e.min_followers IS NULL THEN TRUE WHEN %(maxfol)s::int IS NULL THEN NULL "
               "ELSE %(maxfol)s::int>=e.min_followers END")
E_VERIFIED = "(NOT e.verified_creators_only OR %(verified)s::boolean)"
E_CAN_JOIN = (f"({E_VERIFIED} AND ({E_FOLLOWERS}) AND x.spots_left>0 AND e.status='published' "
              "AND (st.my_status IS NULL OR st.my_status NOT IN ('joined','pending','waitlisted')))")
E_CLASH = """CASE WHEN NOT %(cal)s::boolean THEN NULL ELSE NOT EXISTS (
    SELECT 1 FROM calendar_entries ce WHERE ce.party='creator' AND ce.creator_id=%(creator)s
      AND ce.event_id IS DISTINCT FROM e.id AND ce.kind IN ('deliverable_due','milestone_due','event','manual')
      AND CASE WHEN ce.all_day THEN (ce.starts_at AT TIME ZONE 'UTC')::date=(e.starts_at AT TIME ZONE 'UTC')::date
          ELSE ce.starts_at<e.ends_at AND COALESCE(ce.ends_at,ce.starts_at+interval '1 hour')>e.starts_at END)
  AND NOT EXISTS (SELECT 1 FROM busy WHERE busy.source='deal' AND busy.day=(e.starts_at AT TIME ZONE 'UTC')::date) END"""
E_GENRE_FIT = B_GENRE_FIT
E_CITY_FIT = ("CASE WHEN e.city IS NULL THEN TRUE WHEN %(my_city)s::text IS NULL THEN NULL "
              "ELSE lower(e.city)=%(my_city)s::text END")
E_ONLINE = "(e.online_url IS NOT NULL OR (e.venue_name IS NULL AND e.city IS NULL))"


def e_status(f, b):
    parts = []
    if "saved" in f.status:
        parts.append("fl.saved")
    if "not_joined" in f.status:
        parts.append("st.my_status IS NULL")
    rest = [s for s in f.status if s not in ("saved", "not_joined")]
    if rest:
        parts.append(f"st.my_status=ANY({b.add(rest)})")
    return "(" + " OR ".join(parts) + ")" if parts else "false"


EVENTS = {
    "genre": Filter(lambda f: f.my_genres or bool(f.genre), sql_genre, "genre"),
    "genre_not": Filter(lambda f: bool(f.genre_not), sql_genre_not, "genre"),
    "can_join": Filter(lambda f: f.can_join, lambda f, b: E_CAN_JOIN),
    "no_clash": Filter(lambda f: f.no_clash, lambda f, b: E_CLASH),
    "status": Filter(lambda f: bool(f.status), e_status, "status"),
    "date": Filter(lambda f: f.date_days is not None or f.date_from is not None or f.date_to is not None,
                   lambda f, b: window("e.starts_at", f.date_days, f.date_from, f.date_to, b), "time"),
    "time_of_day": Filter(lambda f: bool(f.time_of_day),
                          lambda f, b: option_band("events", "time_of_day", "x.local_hour", f.time_of_day, b).replace(
                              "x.local_hour<=fo.max_value", "x.local_hour<fo.max_value"), "time"),
    "duration": Filter(lambda f: bool(f.duration), lambda f, b: option_band("events", "duration", "x.minutes", f.duration, b), "time"),
    "city": Filter(lambda f: bool(f.city), lambda f, b: (
        f"CASE WHEN e.city IS NULL THEN NULL ELSE lower(e.city)=ANY({b.lower(f.city)}) END"), "place"),
    "my_city": Filter(lambda f: f.my_city, lambda f, b: (
        "CASE WHEN e.city IS NULL OR %(my_city)s::text IS NULL THEN NULL ELSE lower(e.city)=%(my_city)s::text END"), "place"),
    "online": Filter(lambda f: f.online, lambda f, b: E_ONLINE, "place"),
    "paid": Filter(lambda f: f.paid is not None, lambda f, b: "e.is_paid" if f.paid == "paid" else "NOT e.is_paid", "terms"),
    "approval": Filter(lambda f: f.approval is not None,
                       lambda f, b: "e.requires_approval" if f.approval == "host" else "NOT e.requires_approval", "terms"),
    "has_spots": Filter(lambda f: f.has_spots, lambda f, b: "x.spots_left>0 AND e.status='published'", "terms"),
    "platform": Filter(lambda f: bool(f.platform), sql_platform, "terms"),
    "brand": Filter(lambda f: bool(f.brand), sql_brand, "brand"),
    "brand_not": Filter(lambda f: bool(f.brand_not), sql_brand_not, "brand"),
    "rating": Filter(lambda f: f.min_rating is not None, sql_rating, "brand"),
}

EVENT_FROM = """
FROM events e JOIN organizations o ON o.id=e.org_id AND o.status='active'
LEFT JOIN org_branches obr ON obr.id=e.branch_id
CROSS JOIN LATERAL (SELECT
    e.capacity-(SELECT count(*) FROM event_registrations r WHERE r.event_id=e.id AND r.status IN ('confirmed','attended')) AS spots_left,
    ARRAY(SELECT p.platform FROM event_platforms p WHERE p.event_id=e.id ORDER BY 1) AS plats,
    ARRAY(SELECT g.genre_id FROM event_genres g WHERE g.event_id=e.id ORDER BY 1) AS genre_ids,
    extract(epoch FROM e.ends_at-e.starts_at)/60 AS minutes,
    extract(hour FROM e.starts_at AT TIME ZONE COALESCE(obr.timezone,'UTC')) AS local_hour) x
LEFT JOIN LATERAL (SELECT round(avg(r.overall_rating),2) AS rating,count(*) AS reviews FROM v_public_reviews r
                   WHERE r.org_id=e.org_id AND r.direction='creator_to_brand') rt ON true
LEFT JOIN LATERAL (SELECT r.id AS registration_id,r.status::text AS status FROM event_registrations r
                   WHERE r.event_id=e.id AND r.creator_id=%(creator)s ORDER BY r.requested_at DESC,r.id LIMIT 1) rg ON true
CROSS JOIN LATERAL (SELECT EXISTS (SELECT 1 FROM creator_saved_events s WHERE s.event_id=e.id AND s.creator_id=%(creator)s) AS saved) fl
CROSS JOIN LATERAL (SELECT CASE rg.status WHEN 'confirmed' THEN 'joined' WHEN 'attended' THEN 'joined'
    WHEN 'pending_approval' THEN 'pending' WHEN 'waitlisted' THEN 'waitlisted' WHEN 'rejected' THEN 'not_selected'
    END AS my_status) st"""
EVENT_WHERE = """e.mode='walk_in' AND e.status IN ('published','full') AND e.starts_at>now()
    AND NOT EXISTS (SELECT 1 FROM creator_hidden_brands h WHERE h.creator_id=%(creator)s AND h.org_id=e.org_id)"""
EVENT_COLUMNS = f"""e.id,e.org_id,o.name AS org_name,e.starts_at,e.ends_at,e.capacity,e.city,e.published_at,
    x.spots_left,x.plats::text[] AS plats,x.genre_ids,rt.rating,rt.reviews,st.my_status,fl.saved,rg.registration_id,
    e.min_followers,e.verified_creators_only,
    ({E_GENRE_FIT}) AS f_genre,({E_FOLLOWERS}) AS f_followers,({E_VERIFIED}) AS f_verified,({E_CLASH}) AS f_clash,
    ({E_CITY_FIT}) AS f_city"""
EVENT_TEXT = ("(e.title ILIKE {t} OR e.description ILIKE {t} OR o.name ILIKE {t} OR e.city ILIKE {t} OR e.venue_name ILIKE {t} "
              "OR EXISTS (SELECT 1 FROM event_genres eg JOIN genres g ON g.id=eg.genre_id WHERE eg.event_id=e.id "
              "AND (g.name ILIKE {t} OR g.slug::text ILIKE {t})))")

BUSY = """busy AS (
    SELECT DISTINCT (ce.starts_at AT TIME ZONE 'UTC')::date AS day,'calendar' AS source FROM calendar_entries ce
    WHERE %(cal)s::boolean AND ce.party='creator' AND ce.creator_id=%(creator)s AND ce.starts_at>=now()-interval '1 day'
      AND ce.kind IN ('deliverable_due','milestone_due','event','manual')
    UNION
    SELECT DISTINCT (d.due_at AT TIME ZONE 'UTC')::date,'deal' FROM deliverables d JOIN deals dl ON dl.id=d.deal_id
    WHERE %(cal)s::boolean AND dl.creator_id=%(creator)s
      AND dl.status IN ('negotiating','pending_signature','pending_funding','active')
      AND d.due_at>=now()-interval '1 day' AND d.status NOT IN ('approved','rejected'))"""

FIT_SCORE = {
    "briefs": ("(2*(f_genre IS TRUE)::int+(f_followers IS TRUE)::int+(f_platform IS TRUE)::int+(f_rate IS TRUE)::int"
               "-2*((f_genre IS FALSE)::int+(f_followers IS FALSE)::int+(f_platform IS FALSE)::int+(f_rate IS FALSE)::int)"
               "-(f_clash IS FALSE)::int-(f_deadline IS FALSE)::int)"),
    "events": ("(2*(f_genre IS TRUE)::int+(f_city IS TRUE)::int-2*((f_genre IS FALSE)::int+(f_followers IS FALSE)::int"
               "+(f_verified IS FALSE)::int)-(f_clash IS FALSE)::int-(f_city IS FALSE)::int)"),
}
SORTS = {
    "briefs": {"best_fit": "met DESC,fit DESC,published_at DESC", "newest": "published_at DESC",
               "deadline": "deadline ASC NULLS LAST", "pay": "ppc DESC", "spots": "spots_left DESC",
               "rating": "rating DESC NULLS LAST"},
    "events": {"soonest": "starts_at ASC", "best_fit": "met DESC,fit DESC,starts_at ASC", "spots": "spots_left DESC"},
}
KIND = {
    "briefs": {"registry": BRIEFS, "from": BRIEF_FROM, "where": BRIEF_WHERE, "columns": BRIEF_COLUMNS, "text": BRIEF_TEXT,
               "since": "b.published_at"},
    "events": {"registry": EVENTS, "from": EVENT_FROM, "where": EVENT_WHERE, "columns": EVENT_COLUMNS, "text": EVENT_TEXT,
               "since": "e.published_at"},
}
OTHER = {"briefs": set(EVENTS) - set(BRIEFS), "events": set(BRIEFS) - set(EVENTS)}
REGISTRY_IDS = set(BRIEFS) | set(EVENTS)


# ---------------------------------------------------------------- validation
def leaves(filters):
    found = [filters]
    stack = [filters.advanced] if filters.advanced else []
    while stack:
        node = stack.pop()
        for item in node.items:
            stack.append(item) if isinstance(item, Group) else found.append(item)
    return found


def depth(node):
    return 1 + max((depth(i) for i in node.items if isinstance(i, Group)), default=0)


def limit_of(conn, key):
    return conn.execute("SELECT int_value FROM module_limits WHERE key=%s", (key,)).fetchone()["int_value"]


def option_values(conn, kind):
    out = {}
    for row in conn.execute("SELECT filter_id,value FROM findwork_filter_options WHERE kind=%s", (kind,)):
        out.setdefault(row["filter_id"], set()).add(row["value"])
    return out


def check_filters(conn, filters, sort=None):
    """Reject values the option tables do not list, filters of the other kind, oversized rules and unknown sorts.
    Returns the sort key."""
    kind = filters.kind
    options = option_values(conn, kind)
    registry = KIND[kind]["registry"]
    for leaf in leaves(filters):
        wrong = [fid for fid in OTHER[kind] if KIND["events" if kind == "briefs" else "briefs"]["registry"][fid].active(leaf)]
        if wrong:
            raise HTTPException(422, f"The {wrong[0]} filter does not apply to {kind}")
        for name in ("status", "workload", "compensation", "time_of_day", "duration"):
            bad = [v for v in getattr(leaf, name) if v not in options.get(name, set())]
            if bad:
                raise HTTPException(422, f"Unknown {name}: {bad[0]}")
        if leaf.format:
            known = {r["code"] for r in conn.execute("SELECT code FROM deliverable_formats")}
            bad = [v for v in leaf.format if v.lower() not in known]
            if bad:
                raise HTTPException(422, f"Unknown format: {bad[0]}")
    bad = [v for v in filters.preferred if v not in registry]
    if bad:
        raise HTTPException(422, f"Unknown filter: {bad[0]}")
    if filters.advanced and (len(leaves(filters)) - 1 > limit_of(conn, "findwork_max_advanced") or depth(filters.advanced) > 4):
        raise HTTPException(422, "The advanced rule is too large")
    if len(filters.q.split()) > limit_of(conn, "findwork_max_tokens"):
        raise HTTPException(422, "Too many words in the search text")
    row = conn.execute("""SELECT key FROM findwork_sorts WHERE kind=%s
                          AND key=COALESCE(%s,(SELECT key FROM findwork_sorts WHERE kind=%s AND is_default))""",
                       (kind, sort, kind)).fetchone()
    if row is None:
        raise HTTPException(422, f"Unknown sort: {sort}")
    return row["key"]


def parse_query(request: Request) -> Query:
    """Query parameters to a validated Query. Repeat a parameter for a list; `advanced` is JSON."""
    lists = {name for name, f in Query.model_fields.items() if get_origin(f.annotation) is list}
    data = {}
    for key, value in request.query_params.multi_items():
        if key in lists:
            data.setdefault(key, []).append(value)
        elif key in data:
            raise HTTPException(422, f"{key} was sent twice")
        else:
            data[key] = value
    return validate(Query, data)


def validate(model, data):
    try:
        return model.model_validate(data)
    except ValidationError as error:
        raise HTTPException(422, json.loads(error.json(include_url=False, include_context=False, include_input=False))) from None


# ---------------------------------------------------------------- the search
def group_sql(node, registry, b):
    parts = []
    for item in node.items:
        part = group_sql(item, registry, b) if isinstance(item, Group) else leaf_sql(item, registry, b)
        if part:
            parts.append(part)
    sql = "(" + f" {node.op} ".join(parts) + ")" if parts else None
    # NOT (x IS TRUE) also matches items that do not say (no platform, no genre): "not YouTube" means "not YouTube",
    # not "proved it is not YouTube".
    return f"(NOT {sql})" if sql and node.negate else sql


def leaf_sql(leaf, registry, b):
    parts = [f"(({flt.sql(leaf, b)}) IS TRUE)" for flt in registry.values() if flt.active(leaf)]
    sql = "(" + " AND ".join(parts) + ")" if parts else None
    return f"(NOT {sql})" if sql and leaf.negate else sql


def count_of(names, test):
    return "(0" + "".join(f" + ({n} {test})::int" for n in names) + ")"


def count_list(ids, test):
    names = ", ".join(f"CASE WHEN m_{f} {test} THEN '{f}' END" for f in ids)  # ids are registry keys, not user input
    return f"array_remove(ARRAY[{names}]::text[], NULL)" if ids else "'{}'::text[]"


def escape_like(token):
    return "%" + token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def facet_sql(kind):
    """Option counts per filter value. Each count ignores the facet's own filter, so picking a value never zeroes the
    others. `{ok:<ids>}` is replaced with the ok-test that leaves those filter ids out."""
    common = [
        ("genre", "SELECT 'genre' AS f,g.slug::text AS v,g.name AS label,count(*) AS n FROM tally t JOIN genres g "
                  "ON g.id=ANY(t.genre_ids) WHERE {ok:genre,genre_not} GROUP BY g.slug,g.name"),
        ("platform", "SELECT 'platform',p.v,p.v,count(*) FROM tally t CROSS JOIN LATERAL unnest(t.plats) p(v) "
                     "WHERE {ok:platform,my_platforms} GROUP BY p.v"),
        ("brand", "SELECT 'brand',t.org_id::text,t.org_name,count(*) FROM tally t WHERE {ok:brand,brand_not} "
                  "GROUP BY t.org_id,t.org_name"),
    ]
    if kind == "briefs":
        return common + [
            ("currency", "SELECT 'currency',t.currency::text,t.currency::text,count(*) FROM tally t WHERE {ok:currency} GROUP BY t.currency"),
            ("workload", "SELECT 'workload',fo.value,fo.label,count(*) FROM tally t JOIN findwork_filter_options fo "
                         "ON fo.kind='briefs' AND fo.filter_id='workload' AND t.qty>=fo.min_value "
                         "AND (fo.max_value IS NULL OR t.qty<=fo.max_value) WHERE {ok:workload} GROUP BY fo.value,fo.label"),
            ("status", "SELECT 'status',t.my_status,t.my_status,count(*) FROM tally t WHERE t.my_status IS NOT NULL "
                       "AND {ok:status,hide_applied} GROUP BY t.my_status"),
            ("compensation", "SELECT 'compensation',t.compensation,t.compensation,count(*) FROM tally t "
                             "WHERE {ok:compensation} GROUP BY t.compensation"),
        ]
    return common + [
        ("city", "SELECT 'city',t.city,t.city,count(*) FROM tally t WHERE t.city IS NOT NULL AND {ok:city,my_city} GROUP BY t.city"),
        ("status", "SELECT 'status',t.my_status,t.my_status,count(*) FROM tally t WHERE t.my_status IS NOT NULL "
                   "AND {ok:status} GROUP BY t.my_status"),
    ]


def search(conn, me, filters, *, sort=None, limit=12, offset=0, published_after=None, facets=True):
    """Run one search. Returns the page rows (computed columns only; `cards` adds the card data) and the counts."""
    kind = filters.kind
    spec = KIND[kind]
    registry = spec["registry"]
    sort = sort or conn.execute("SELECT key FROM findwork_sorts WHERE kind=%s AND is_default", (kind,)).fetchone()["key"]
    b = Build(conn, me)
    if filters.my_genres and not me.genre_ids and not filters.genre:
        filters = filters.model_copy(update={"my_genres": False})
    active = {fid: flt for fid, flt in registry.items() if flt.active(filters)}
    mandatory = [fid for fid in active if fid not in filters.preferred]
    columns = [f"({flt.sql(filters, b)}) AS m_{fid}" for fid, flt in active.items()]
    adv = group_sql(filters.advanced, registry, b) if filters.advanced else None
    text = "".join(" AND " + spec["text"].format(t=b.add(escape_like(t))) for t in filters.q.lower().split())
    since = f" AND {spec['since']}>{b.add(published_after)}" if published_after is not None else ""
    miss = count_of([f"m_{f}" for f in mandatory], "IS FALSE")
    nodata = count_of([f"m_{f}" for f in mandatory], "IS NULL")
    ok = f"{miss}=0 AND {nodata}=0" if filters.strict else f"{miss}<=1"
    met = count_of([f"m_{f}" for f in active], "IS TRUE")
    cte = f"""
    WITH {BUSY}, scored AS (
      SELECT {spec['columns']}{''.join(', ' + c for c in columns)}, ({adv or 'true'}) AS adv_ok
      {spec['from']}
      WHERE {spec['where']}{text}{since}
    ), tally AS (
      SELECT s.*,{miss} AS miss,{nodata} AS nodata,{met} AS met,{FIT_SCORE[kind]} AS fit,({ok}) AS ok
      FROM scored s WHERE s.adv_ok
    )"""

    def ok_without(ids):
        drop = [f for f in ids if f in mandatory]
        if not drop:
            return "ok"
        m = f"(miss{''.join(f'-(m_{f} IS FALSE)::int' for f in drop)})"
        n = f"(nodata{''.join(f'-(m_{f} IS NULL)::int' for f in drop)})"
        return f"({m}=0 AND {n}=0)" if filters.strict else f"({m}<=1)"

    gains = "".join(f",count(*) FILTER (WHERE {ok_without([f])}) AS gain_{f}" for f in mandatory)
    absent = "".join(f",count(*) FILTER (WHERE miss=0 AND nodata>0 AND m_{f} IS NULL) AS absent_{f}" for f in mandatory)
    ineligible = ""
    if kind == "briefs" and "eligible" in mandatory:
        cond = f"{ok_without(['eligible'])} AND f_followers IS FALSE"
        ineligible = (f",count(*) FILTER (WHERE {cond}) AS inel_n,"
                      f"mode() WITHIN GROUP (ORDER BY min_followers) FILTER (WHERE {cond}) AS inel_min,"
                      f"mode() WITHIN GROUP (ORDER BY plats[1]) FILTER (WHERE {cond}) AS inel_platform")
    totals = conn.execute(cte + f"""
        SELECT count(*) FILTER (WHERE ok) AS total,
               count(*) FILTER (WHERE miss=0 AND nodata>0) AS hidden_no_data{gains}{absent}{ineligible}
        FROM tally""", b.params).fetchone()
    total = totals["total"]
    page = conn.execute(cte + f"""
        SELECT *,{len(active)} AS applied,{count_list(mandatory, 'IS FALSE')} AS missing,
               {count_list(mandatory, 'IS NULL')} AS no_data
        FROM tally WHERE ok ORDER BY {SORTS[kind][sort]},id LIMIT %(page_limit)s OFFSET %(page_offset)s
        """, {**b.params, "page_limit": limit, "page_offset": offset}).fetchall() if limit else []
    options = {}
    if facets:
        parts = []
        for _fid, sql in facet_sql(kind):
            head, _, rest = sql.partition("{ok:")
            ids, _, tail = rest.partition("}")
            parts.append(head + ok_without(ids.split(",")) + tail)
        for row in conn.execute(cte + " " + " UNION ALL ".join(f"({p})" for p in parts), b.params).fetchall():
            options.setdefault(row["f"], []).append({"value": row["v"], "label": row["label"], "count": row["n"]})
        for values in options.values():
            values.sort(key=lambda o: (-o["count"], str(o["label"]).lower()))
        mine = {g.lower() for g in me.genres}
        if "genre" in options:  # the creator's own genres first
            options["genre"].sort(key=lambda o: (o["label"].lower() not in mine, -o["count"], o["label"].lower()))
        if "city" in options and me.city:
            options["city"].sort(key=lambda o: (o["value"].lower() != me.city.lower(), -o["count"]))
    blocker = None
    if total == 0 and mandatory:
        best = max(mandatory, key=lambda f: totals[f"gain_{f}"])
        if totals[f"gain_{best}"] > 0:
            blocker = {"id": best, "gain": totals[f"gain_{best}"]}
    out = {
        "kind": kind, "rows": page, "total": total, "sort": sort,
        "next_offset": offset + len(page) if page and offset + len(page) < total else None,
        "active": list(active), "mandatory": mandatory, "options": options, "blocker": blocker,
        "no_data": {"count": totals["hidden_no_data"] if filters.strict else 0,
                    "filters": [f for f in mandatory if filters.strict and totals[f"absent_{f}"]]},
    }
    if ineligible and totals["inel_n"]:
        out["ineligible"] = {"count": totals["inel_n"], "min_followers": totals["inel_min"],
                             "platform": totals["inel_platform"]}
    return out


def base_count(conn, me, kind):
    b = Build(conn, me)
    spec = KIND[kind]
    return conn.execute(f"WITH {BUSY} SELECT count(*) AS n {spec['from']} WHERE {spec['where']}",
                        b.params).fetchone()["n"]


def tabs_of(conn, me, kind, total):
    cid = me.creator_id
    counts = conn.execute("""
        SELECT (SELECT count(*) FROM creator_saved_briefs WHERE creator_id=%(c)s)
             + (SELECT count(*) FROM creator_saved_events WHERE creator_id=%(c)s) AS saved,
               (SELECT count(*) FROM applications WHERE creator_id=%(c)s AND status<>'withdrawn') AS applied
        """, {"c": cid}).fetchone()
    tabs = {"saved": counts["saved"], "applied": counts["applied"]}
    tabs[kind] = total
    other = "events" if kind == "briefs" else "briefs"
    if me.can.get(other if other == "events" else "briefs"):
        tabs[other] = base_count(conn, me, other)
    else:
        tabs[other] = 0
    return tabs


# ---------------------------------------------------------------- cards
def money(amount, currency):
    if amount is None:
        return None
    value = Decimal(amount).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return f"₹{value:,}" if currency == "INR" else f"{currency} {value:,}"


def short(n):
    if n is None:
        return "?"
    return f"{n / 1_000_000:.1f}M".replace(".0M", "M") if n >= 1_000_000 else f"{round(n / 1000)}k" if n >= 1000 else str(n)


PLATFORM_LABEL = {"instagram": "Instagram", "youtube": "YouTube", "tiktok": "TikTok", "x": "X", "linkedin": "LinkedIn",
                  "facebook": "Facebook", "twitch": "Twitch", "snapchat": "Snapchat", "pinterest": "Pinterest",
                  "podcast": "Podcast", "blog": "Blog", "other": "Other"}
FIX_PLATFORMS = {"label": "Update your platforms", "to": "/creator/profile"}
FIX_GENRES = {"label": "Add genres", "to": "/creator/profile"}
FIX_RATES = {"label": "Add your rates", "to": "/creator/profile"}
FIX_VERIFY = {"label": "Get verified", "to": "/creator/profile"}


def best_platform(me, plats):
    """The creator's platform judged against a follower minimum: their largest one among the item's platforms."""
    pool = {p: n for p, n in me.followers.items() if not plats or p in plats}
    known = {p: n for p, n in pool.items() if n is not None}
    if known:
        return max(known, key=known.get)
    return (plats or [None])[0]


def days_until(when):
    if when is None:
        return None
    return (when - datetime.now(timezone.utc)).total_seconds() / 86400


def fit_level(checks):
    fails = sum(1 for c in checks if c is False)
    if fails == 0 and checks[0] is True:
        return "strong"
    return "good" if fails <= 1 else "stretch"


def brief_fit(row, me):
    plat = best_platform(me, row["plats"])
    label = PLATFORM_LABEL.get(plat, "followers") if plat else "followers"
    have = me.followers.get(plat) if plat else me.max_followers
    reasons = []
    g = row["f_genre"]
    reasons.append({"key": "genre", "ok": g, "text": "Genres match" if g else "Not one of your genres" if g is False
                    else "Add genres to your profile to compare" if not me.genre_ids else "The brief gives no genre",
                    **({"fix": FIX_GENRES} if g is None and not me.genre_ids else {})})
    f = row["f_followers"]
    need = row["min_followers"]
    if need is None:
        reasons.append({"key": "followers", "ok": True, "text": "No follower minimum"})
    elif f is None:
        reasons.append({"key": "followers", "ok": None, "text": f"Needs {short(need)} {label} followers. Add your follower count",
                        "fix": FIX_PLATFORMS})
    else:
        reasons.append({"key": "followers", "ok": f, "text": f"{label} {short(have)} (needs {short(need)})",
                        **({} if f else {"fix": FIX_PLATFORMS})})
    p = row["f_platform"]
    if p is not None:
        wants = ", ".join(PLATFORM_LABEL.get(x, x) for x in row["plats"])
        reasons.append({"key": "platform", "ok": p, "text": f"Wants {wants}" + ("" if p else ", which you have not connected"),
                        **({} if p else {"fix": FIX_PLATFORMS})})
    r = row["f_rate"]
    ppc = money(row["ppc"], row["currency"])
    if r is None:
        reasons.append({"key": "rate", "ok": None, "text": "Add your rates to compare the pay" if me.rates else "Rates not shown to your role",
                        **({"fix": FIX_RATES} if me.rates else {})})
    else:
        reasons.append({"key": "rate", "ok": r, "text": f"{ppc} covers your usual rate ({money(row['ask'], row['currency'])})" if r
                        else f"{ppc} is below your usual rate ({money(row['ask'], row['currency'])})"})
    d = row["f_deadline"]
    left = days_until(row["deadline"])
    reasons.append({"key": "deadline", "ok": d, "text": "No deadline given" if d is None
                    else f"Due in {max(0, round(left))} days" if d else "Due in under 72 hours" if left and left > 0 else "Deadline passed"})
    c = row["f_clash"]
    if c is not None:
        reasons.append({"key": "clash", "ok": c, "text": "No clash with your calendar" if c else "Clashes with your calendar or a deal due date"})
    level = fit_level([g, f if need is not None else True, p if p is not None else True, r, d])
    return {"level": level, "reasons": reasons}


def brief_eligibility(row, me, card):
    reasons = []
    if not me.can.get("apply"):
        reasons.append({"code": "permission", "text": "Your role cannot apply for this creator"})
    if row["my_status"] in ("applied", "shortlisted", "accepted"):
        reasons.append({"code": "applied", "text": "You already applied"})
    elif row["my_status"] == "invited":
        reasons.append({"code": "invited", "text": "You are invited. Answer the invitation instead",
                        "fix": {"label": "Open invites", "to": "/creator/invites"}})
    elif row["my_status"] == "not_selected":
        reasons.append({"code": "not_selected", "text": "The brand did not select you for this brief"})
    if row["deadline"] is not None and days_until(row["deadline"]) <= 0:
        reasons.append({"code": "deadline", "text": "The deadline has passed"})
    if row["spots_left"] <= 0:
        reasons.append({"code": "full", "text": "All spots are filled"})
    if row["f_followers"] is False:
        plat = best_platform(me, row["plats"])
        label = PLATFORM_LABEL.get(plat, "") if plat else ""
        reasons.append({"code": "followers", "text": f"Needs {short(row['min_followers'])} {label} followers. You have "
                        f"{short(me.followers.get(plat) if plat else me.max_followers)}".replace("  ", " "),
                        "fix": {"label": f"Connect {label}" if label and me.followers.get(plat) is None else "Update your platforms",
                                "to": "/creator/profile"}})
    elif row["f_followers"] is None:
        reasons.append({"code": "followers_unknown", "soft": True, "text": "Add your follower count so the brand can check the minimum",
                        "fix": FIX_PLATFORMS})
    blocking = [r for r in reasons if not r.get("soft")]
    return {"ok": not blocking, "reasons": reasons}


def event_fit(row, me):
    reasons = []
    g = row["f_genre"]
    if g is not None:
        reasons.append({"key": "genre", "ok": g, "text": "Genres match" if g else "Not one of your genres"})
    v = row["f_verified"]
    reasons.append({"key": "verified", "ok": v, "text": "Open to you" if v else "Verified creators only",
                    **({} if v else {"fix": FIX_VERIFY})})
    f = row["f_followers"]
    if row["min_followers"] is not None:
        reasons.append({"key": "followers", "ok": f, "text": f"Needs {short(row['min_followers'])} followers"
                        + ("" if f is None else f", you have {short(me.max_followers)}"),
                        **({} if f else {"fix": FIX_PLATFORMS})})
    c = row["f_clash"]
    if c is not None:
        reasons.append({"key": "clash", "ok": c, "text": "No clash with your calendar" if c else "Clashes with your calendar"})
    city = row["f_city"]
    reasons.append({"key": "city", "ok": city, "text": "Online" if row["city"] is None else
                    f"In {row['city']}" + ("" if city is None else ", your city" if city else ", not your city")})
    level = fit_level([g if g is not None else city, v, f if row["min_followers"] is not None else True, c if c is not None else True])
    return {"level": level, "reasons": reasons}


def event_eligibility(row, me):
    reasons = []
    if not me.can.get("join"):
        reasons.append({"code": "permission", "text": "Your role cannot join events for this creator"})
    if row["my_status"] in ("joined", "pending", "waitlisted"):
        reasons.append({"code": "joined", "text": "You already registered"})
    if not row["f_verified"]:
        reasons.append({"code": "verification", "text": "Verified creators only", "fix": FIX_VERIFY})
    if row["f_followers"] is False:
        reasons.append({"code": "followers", "text": f"Needs {short(row['min_followers'])} followers", "fix": FIX_PLATFORMS})
    if row["spots_left"] <= 0:
        reasons.append({"code": "full", "text": "Full", "waitlist": True})
    return {"ok": not reasons, "reasons": reasons}


def match_of(row):
    status = "match" if not row["miss"] and not row["nodata"] else "close" if row["miss"] else "nodata"
    return {"status": status, "met": row["met"], "total": row["applied"], "missing": row["missing"], "no_data": row["no_data"]}


def deliverable_summary(conn, deliverables):
    """"2 Reels · 1 Story": by format when the brand set one, else by title."""
    plural = {r["code"]: (r["label"], r["plural"]) for r in conn.execute("SELECT code,label,plural FROM deliverable_formats")}
    counts = {}
    for d in deliverables:
        name = d.get("format")
        key = plural.get(name, (d["title"], d["title"]))
        counts[key] = counts.get(key, 0) + (d.get("quantity") or 1)
    return " · ".join(f"{n} {one if n == 1 else many}" for (one, many), n in counts.items())


def brief_cards(conn, me, rows):
    from .campaigns import BRIEF, for_creator  # campaigns imports this module lazily too
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    base = {r["id"]: r for r in conn.execute(BRIEF + " WHERE b.id=ANY(%s::uuid[])", (ids,)).fetchall()}
    extra = {r["id"]: r for r in conn.execute("""
        SELECT b.id,o.logo_file_id,o.verification_status='verified' AS brand_verified,
            (SELECT a.file_id FROM brief_attachments a JOIN files f ON f.id=a.file_id WHERE a.brief_id=b.id
             AND f.mime_type LIKE 'image/%%' AND f.scan_status='clean' ORDER BY a.created_at,f.id LIMIT 1) AS cover_file_id,
            (SELECT count(*) FROM brief_attachments a WHERE a.brief_id=b.id) AS attachment_count
        FROM briefs b JOIN organizations o ON o.id=b.org_id WHERE b.id=ANY(%s::uuid[])""", (ids,)).fetchall()}
    apps = {r["brief_id"]: r for r in conn.execute("""
        SELECT DISTINCT ON (a.brief_id) a.id,a.brief_id,a.status::text AS status,a.created_at,a.shortlisted_at,a.decided_at,
            a.withdrawn_at,a.proposed_rate,a.currency
        FROM applications a WHERE a.creator_id=%s AND a.brief_id=ANY(%s::uuid[]) ORDER BY a.brief_id,a.created_at DESC,a.id
        """, (me.creator_id, ids)).fetchall()}
    out = []
    for row in rows:
        card = base.get(row["id"])
        if card is None:
            continue
        card = for_creator(dict(card))
        x = extra[row["id"]]
        card |= {
            "type": "brief", "pay_per_creator": row["ppc"], "spots_left": max(0, row["spots_left"]),
            "my_status": row["my_status"], "saved": row["saved"], "application": apps.get(row["id"]),
            "brand": {"id": card["org_id"], "name": card["organization_name"], "verified": x["brand_verified"],
                      "logo_file_id": x["logo_file_id"], "rating": row["rating"], "reviews": row["reviews"]},
            "cover_file_id": x["cover_file_id"], "attachment_count": x["attachment_count"],
            "deliverables_summary": deliverable_summary(conn, card["deliverables"]),
            "fit": brief_fit(row, me),
        }
        card["eligibility"] = brief_eligibility(row, me, card)
        if "miss" in row:
            card["match"] = match_of(row)
        out.append(card)
    return out


def event_cards(conn, me, rows):
    from .campaigns import EVENT, for_creator
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    base = {r["id"]: r for r in conn.execute(EVENT + " WHERE e.id=ANY(%s::uuid[])", (ids,)).fetchall()}
    extra = {r["id"]: r for r in conn.execute("""
        SELECT e.id,o.logo_file_id,o.verification_status='verified' AS brand_verified
        FROM events e JOIN organizations o ON o.id=e.org_id WHERE e.id=ANY(%s::uuid[])""", (ids,)).fetchall()}
    out = []
    for row in rows:
        card = base.get(row["id"])
        if card is None:
            continue
        online = card.get("online_url")
        card = for_creator(dict(card))
        x = extra[row["id"]]
        card |= {
            "type": "event", "spots_left": max(0, row["spots_left"]), "my_status": row["my_status"], "saved": row["saved"],
            "registration_id": row["registration_id"], "is_online": online is not None or (card["venue_name"] is None and card["city"] is None),
            "brand": {"id": card["org_id"], "name": card["organization_name"], "verified": x["brand_verified"],
                      "logo_file_id": x["logo_file_id"], "rating": row["rating"], "reviews": row["reviews"]},
            "fit": event_fit(row, me), "eligibility": event_eligibility(row, me),
        }
        if row["my_status"] == "joined":
            card["online_url"] = online  # the link only after the spot is confirmed
        if "miss" in row:
            card["match"] = match_of(row)
        out.append(card)
    return out


def cards(conn, me, kind, rows):
    return brief_cards(conn, me, rows) if kind == "briefs" else event_cards(conn, me, rows)


def rows_for(conn, me, kind, ids):
    """Search columns (fit, status) for given items, without filters. Used by the saved list and detail pages."""
    if not ids:
        return []
    spec = KIND[kind]
    b = Build(conn, me)
    # Any status (a saved brief may have closed since), but an invited-only brief still needs the invitation, and an
    # event must still be a walk-in event.
    where = ("(b.audience<>'invited_only' OR fl.audience_ok OR ap.application_id IS NOT NULL)" if kind == "briefs"
             else "e.mode='walk_in' AND e.status<>'draft'")
    alias = "b" if kind == "briefs" else "e"
    found = {r["id"]: r for r in conn.execute(f"""WITH {BUSY} SELECT {spec['columns']} {spec['from']}
                            WHERE {alias}.id=ANY({b.add(list(ids))}::uuid[]) AND {where}""", b.params).fetchall()}
    return [found[i] for i in ids if i in found]


def run(conn, uid, creator_id, query):
    """GET /creators/{id}/opportunities with parameters: one page of the Find Work feed."""
    key = k.CREATOR_FINDWORK_BRIEFS_VIEW if query.kind == "briefs" else k.CREATOR_FINDWORK_EVENTS_VIEW
    require_creator(conn, uid, creator_id, key)
    sort = check_filters(conn, query, query.sort)
    me = me_of(conn, uid, creator_id)
    found = search(conn, me, query, sort=sort, limit=query.limit, offset=query.offset)
    items = cards(conn, me, query.kind, found.pop("rows"))
    found.pop("mandatory")
    return {**found, "items": items, "tabs": tabs_of(conn, me, query.kind, found["total"]),
            "viewer": {"genres": me.genres, "platforms": me.followers, "city": me.city, "verified": me.verified,
                       "can": me.can, "manager": me.manager,
                       "rate_floor": me.floor}}
