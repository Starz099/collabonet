"""POST .../interpret: one route per search that accepts AI interpretation.

Each route is gated exactly like the search it belongs to, loads that search's own option lists, and hands the typed
text to interpreter.interpret. The answer is {intent, q, filters, preferred, unmatched}: the page writes `q` and the
filters into its normal filter state and runs its normal search.
"""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import StringConstraints

from modules.rbac import keys as k
from modules.workspace import directory_search, discover_search, findwork_routes
from modules.workspace.access import Context, require_creator, require_org
from modules.workspace.agency import verified_agency
from modules.workspace.agency_talent import TALENT_SCOPE
from modules.workspace.schemas import Input

from . import interpreter, surfaces

router = APIRouter(prefix="/api/v1", tags=["ai search"])

# The real limit is the ai_settings row search_max_prompt_chars; this only bounds what is read from the request.
Text = Annotated[str, StringConstraints(max_length=2000)]


class InterpretIn(Input):
    prompt: Text


class FindWorkIn(InterpretIn):
    kind: Literal["briefs", "events"]


@router.post("/organizations/{org_id}/discover/interpret")
def discover(org_id: UUID, data: InterpretIn, ctx: Context):
    """Brand Discover. `filter_options` checks the same search permission as the search and reports the tiers held."""
    conn, uid = ctx
    page = discover_search.filter_options(org_id, ctx)
    surface = surfaces.creator_surface("discover", page["options"], page["can"])
    return interpreter.interpret(conn, surface, data.prompt, uid)


@router.post("/organizations/{org_id}/talent/creators/interpret")
def talent(org_id: UUID, data: InterpretIn, ctx: Context):
    """Agency Find Creators."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TALENT_CREATORS_SEARCH, collection=True)
    verified_agency(conn, org_id)
    page = directory_search.options(conn, scope=TALENT_SCOPE, scope_params={})
    surface = surfaces.creator_surface("talent", page["options"], page["can"], directory=True, scope=TALENT_SCOPE)
    return interpreter.interpret(conn, surface, data.prompt, uid)


@router.post("/creators/{creator_id}/network/directory/interpret")
def network(creator_id: UUID, data: InterpretIn, ctx: Context):
    """Creator Network, Discover tab."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_DIRECTORY_VIEW)
    scope = " AND c.id<>%(directory_creator)s"
    params = {"directory_creator": creator_id}
    page = directory_search.options(conn, scope=scope, scope_params=params)
    surface = surfaces.creator_surface("network", page["options"], page["can"], directory=True, scope=scope,
                                       scope_params=params)
    return interpreter.interpret(conn, surface, data.prompt, uid)


@router.post("/creators/{creator_id}/opportunities/interpret")
def findwork(creator_id: UUID, data: FindWorkIn, ctx: Context):
    """Creator Find Work, briefs or events as the page's tab says."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id,
                    k.CREATOR_FINDWORK_BRIEFS_VIEW if data.kind == "briefs" else k.CREATOR_FINDWORK_EVENTS_VIEW)
    options = findwork_routes.option_lists(conn)[data.kind]
    return interpreter.interpret(conn, surfaces.findwork_surface(data.kind, options), data.prompt, uid)
