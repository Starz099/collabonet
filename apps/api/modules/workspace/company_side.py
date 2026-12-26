"""Routers for the company-side Discover, briefs, events, roster and inbox additions (main.py includes `routers`)."""
from . import brief_extras, discover_lists, discover_search, event_extras, inbox, roster

routers = (discover_search.router, discover_lists.router, brief_extras.router, event_extras.router, roster.router,
           inbox.router)
