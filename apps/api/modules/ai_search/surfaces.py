"""The searches that accept AI interpretation: which filters the model may set, where their allowed values come from,
and how a typed name is recognised.

A surface lists only filters the search page already has. It reuses the page's own option lists, permission tiers and
validation model, so what the model returns can never ask the search for more than the user could ask by hand.
Filters that depend on the company's private records (relationship, ownership, lists, deals, hand-offs) are not offered.
"""
from dataclasses import dataclass

from modules.workspace import directory_search, discover_search, findwork_search

from .sanitize import Field, with_options


@dataclass(frozen=True)
class Surface:
    id: str
    noun: str                 # what is searched, in words the model understands
    fields: tuple             # usable Field objects, options filled
    can: dict                 # permission tiers the viewer holds: {"advanced": bool, "rates": bool}
    pairs: tuple              # (low, high) parameter names
    model: type               # pydantic class the search validates with
    base: dict                # values the page fixes
    token_key: str            # module_limits key: most words in the search text
    name_sql: str             # SELECT ... %(t)s ... : is the lowercase text the exact name of something the viewer can find
    name_params: dict


def _pairs(rows):
    """Option rows to (value, label) pairs."""
    return tuple((r["value"], r["label"]) for r in rows or ())


def _lists(options):
    return {key: _pairs(rows) for key, rows in options.items()}


def _f(name, kind, help, group, **more):
    return Field(name, kind, help, group, **more)


# ---------------------------------------------------------------- creators (Discover, Network, Find Creators)
CREATOR_FIELDS = (
    _f("genre", "list", "the creator's content genres", "genre", source="genre"),
    _f("platform", "list", "social platforms the creator is on", "platform", source="platform"),
    _f("city", "list", "the creator's home city", "city", source="city"),
    _f("min_followers", "int", "at least this many followers on one platform", "followers", low=0),
    _f("max_followers", "int", "at most this many followers on one platform", "followers", needs="advanced", low=0),
    _f("segment", "list", "audience size tier, such as nano or micro", "segment", source="segment", needs="advanced"),
    _f("min_er", "number", "engagement rate of at least this percent", "er", needs="advanced", low=0, high=100),
    _f("max_er", "number", "engagement rate of at most this percent", "er", needs="advanced", low=0, high=100),
    _f("min_views", "int", "average views per post of at least this", "views", needs="advanced", low=0),
    _f("max_views", "int", "average views per post of at most this", "views", needs="advanced", low=0),
    _f("language", "list", "language the creator makes content in", "language", source="language", needs="advanced"),
    _f("verification", "list", "verification status of the creator", "verification", source="verification", needs="advanced"),
    _f("representation", "list", "whether a manager represents the creator", "representation", source="representation", needs="advanced"),
    _f("joined_within_days", "int", "joined the platform in the last N days", "joined", needs="advanced", low=1, high=3650),
    _f("account", "list", "how the creator's accounts are verified or connected", "account", source="account", needs="advanced"),
    _f("audience_geo", "list", "where the creator's audience lives", "audience_geo", source="audience_geo", needs="advanced"),
    _f("audience_age", "list", "age bracket of the creator's audience", "audience_age", source="audience_age", needs="advanced"),
    _f("rate_max", "number", "starting price of at most this amount in the company's currency", "rate", needs="rates", low=0),
    _f("format", "list", "a deliverable type the creator sells, such as reel", "format", source="format", needs="rates"),
    _f("min_completed", "int", "at least this many reviewed collaborations", "completed", needs="advanced", low=0),
    _f("max_completed", "int", "at most this many reviewed collaborations", "completed", needs="advanced", low=0),
)
CREATOR_PAIRS = (("min_followers", "max_followers"), ("min_er", "max_er"), ("min_views", "max_views"),
                 ("min_completed", "max_completed"))
CREATOR_NAME = ("SELECT 1 FROM creators c WHERE c.status='active' AND c.is_discoverable{scope} "
                "AND (lower(c.display_name)=%(t)s OR ltrim(lower(c.handle),'@')=ltrim(%(t)s,'@')) LIMIT 1")


def creator_surface(surface_id, options, can, *, directory=False, scope="", scope_params=None):
    """Discover (directory=False) or a creator directory. `options` and `can` are what the page's own option endpoint
    returns, `scope` the fixed SQL condition of the directory (never user text)."""
    fields = CREATOR_FIELDS
    if directory:
        fields = tuple(f for f in fields if f.group in directory_search.ALLOWED)
    return Surface(surface_id, "creators (people who make content for brands)", with_options(fields, _lists(options)),
                   {"advanced": bool(can.get("advanced")), "rates": bool(can.get("rates"))},
                   CREATOR_PAIRS, discover_search.SearchFilters, {}, "search_max_tokens",
                   CREATOR_NAME.format(scope=scope), scope_params or {})


# ---------------------------------------------------------------- Find Work (briefs and events)
_BOTH = (
    _f("genre", "list", "genre of the work", "genre", source="genre"),
    _f("platform", "list", "social platform the work is for", "platform", source="platform"),
    _f("has_spots", "bool", "only items that still have free spots", "has_spots"),
)
BRIEF_FIELDS = _BOTH + (
    _f("compensation", "list", "how the creator is paid", "compensation", source="compensation"),
    _f("workload", "list", "how many pieces of content the brief asks for", "workload", source="workload"),
    _f("format", "list", "a deliverable type, such as reel", "format", source="format"),
    _f("language", "list", "language of the brief", "language", source="language"),
    _f("pay_min", "number", "pay per creator of at least this amount", "pay", low=0),
    _f("pay_max", "number", "pay per creator of at most this amount", "pay", low=0),
    _f("budget_min", "number", "total budget of at least this amount", "budget", low=0),
    _f("budget_max", "number", "total budget of at most this amount", "budget", low=0),
    _f("deadline_days", "int", "application deadline within the next N days", "deadline", low=0, high=3650),
    _f("posted_days", "int", "posted in the last N days", "posted", low=0, high=3650),
    _f("max_required_followers", "int", "asks for at most this many followers", "followers", low=0),
    _f("location", "list", "where the work happens: remote, on site or hybrid", "location", source="location"),
)
EVENT_FIELDS = _BOTH + (
    _f("city", "list", "city where the event takes place", "city", source="city"),
    _f("online", "bool", "only online events", "online"),
    _f("paid", "choice", "whether the event pays the creator", "paid", options=(("paid", "paid"), ("unpaid", "unpaid"))),
    _f("approval", "choice", "whether the host approves guests (host) or spots are instant", "approval",
       options=(("instant", "instant"), ("host", "host"))),
    _f("date_days", "int", "starts within the next N days", "date", low=0, high=3650),
    _f("date_from", "date", "starts on or after this date, YYYY-MM-DD", "date"),
    _f("date_to", "date", "starts on or before this date, YYYY-MM-DD", "date"),
    _f("time_of_day", "list", "time of day the event starts", "time_of_day", source="time_of_day"),
    _f("duration", "list", "how long the event lasts", "duration", source="duration"),
)
FINDWORK = {
    "briefs": ("paid collaboration briefs that brands post for creators", BRIEF_FIELDS,
               (("pay_min", "pay_max"), ("budget_min", "budget_max")),
               "SELECT 1 FROM briefs b JOIN organizations o ON o.id=b.org_id AND o.status='active' "
               "WHERE b.status='open' AND b.audience<>'invited_only' AND (lower(b.title)=%(t)s OR lower(o.name)=%(t)s) LIMIT 1"),
    "events": ("brand events that creators can join", EVENT_FIELDS, (("date_from", "date_to"),),
               "SELECT 1 FROM events e JOIN organizations o ON o.id=e.org_id AND o.status='active' "
               "WHERE e.mode='walk_in' AND e.status IN ('published','full') AND e.starts_at>now() "
               "AND (lower(e.title)=%(t)s OR lower(o.name)=%(t)s) LIMIT 1"),
}


def findwork_surface(kind, options):
    """`options` is the Find Work option lists of this kind (findwork_routes.option_lists(conn)[kind])."""
    noun, fields, pairs, name_sql = FINDWORK[kind]
    return Surface(f"findwork_{kind}", noun, with_options(fields, _lists(options)), {}, pairs, findwork_search.Filters,
                   {"kind": kind}, "findwork_max_tokens", name_sql, {})
