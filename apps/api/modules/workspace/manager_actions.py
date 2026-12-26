"""The "Ask me first" queue (collabonet-flow-v3 sections 8.3 step 8 and 16).

A manager with Ask me first on who takes a binding action gets engine.AskMeFirst from require_creator.
`queue_ask_me_first` (registered as an exception handler in main.py) stores the request and answers 202.
When the creator approves, the stored request is replayed as the manager: the endpoint function of the
matching route is called directly, with engine.APPROVED_ACTION set so that one key passes once.
"""
import inspect
import json
import typing
from urllib.parse import parse_qsl
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from psycopg.types.json import Jsonb
from pydantic import BaseModel, TypeAdapter, ValidationError
from starlette.routing import Match

from modules.messaging.repository import connection
from modules.rbac import keys as k
from modules.rbac.engine import APPROVED_ACTION, AskMeFirst, creator_grant

from .access import Context, conflict, missing, require_creator
from .common import audit
from .creator_team import LIVE_MANAGER, team_actor
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/creators/{creator_id}/manager-actions", tags=["creator team"])
ACTION = """
SELECT a.id,a.creator_id,a.manager_id,u.full_name AS manager_name,p.key AS permission_key,p.description AS label,
    a.action,a.summary,a.payload,a.deal_id,d.title AS deal_title,a.status,a.requested_by_user_id,
    a.decided_by_user_id,du.full_name AS decided_by_name,a.decided_at,a.decision_note,a.result,a.expires_at,
    a.created_at
FROM creator_manager_actions a JOIN permissions p ON p.id=a.permission_id JOIN users u ON u.id=a.requested_by_user_id
LEFT JOIN users du ON du.id=a.decided_by_user_id LEFT JOIN deals d ON d.id=a.deal_id"""


class ActionNote(Input):
    note: Note | None = None


# ---------------------------------------------------------------- queueing (exception handler)
def _api_routes(routes):
    """Every APIRoute, also inside routers that FastAPI keeps nested (app.include_router without a prefix)."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from _api_routes(route.original_router.routes)


def match_route(app, method, path):
    """The API route serving `method path`, and its path parameters. (None, {}) when nothing matches."""
    scope = {"type": "http", "method": method, "path": path, "root_path": ""}
    for route in _api_routes(app.routes):
        found, child = route.matches(scope)
        if found == Match.FULL:
            return route, child["path_params"]
    return None, {}


def describe_target(conn, creator_id, params, body):
    """Plain details of what the queued request touches, so the creator does not approve blind:
    the brand and brief or event behind it, and the terms the manager typed."""
    ids = {**{k: v for k, v in (body or {}).items() if isinstance(v, str)}, **params}
    row = None
    if ids.get("invitation_id"):
        row = conn.execute("""
            SELECT o.name AS brand, COALESCE(b.title, e.title) AS item FROM invitations i
            JOIN organizations o ON o.id=i.org_id LEFT JOIN briefs b ON b.id=i.brief_id LEFT JOIN events e ON e.id=i.event_id
            WHERE i.id=%s AND i.creator_id=%s
            """, (ids["invitation_id"], creator_id)).fetchone()
    elif ids.get("brief_id"):
        row = conn.execute("""
            SELECT o.name AS brand, b.title AS item FROM briefs b JOIN organizations o ON o.id=b.org_id WHERE b.id=%s
            """, (ids["brief_id"],)).fetchone()
    elif ids.get("event_id"):
        row = conn.execute("""
            SELECT o.name AS brand, e.title AS item FROM events e JOIN organizations o ON o.id=e.org_id WHERE e.id=%s
            """, (ids["event_id"],)).fetchone()
    details = [f"{row['brand']}: {row['item']}"] if row and row["item"] else ([row["brand"]] if row else [])
    # Free-text and amount fields from the request, never ids.
    for name, value in (body or {}).items():
        if name.endswith("_id") or name == "step_up_event_id" or value in (None, "", [], {}):
            continue
        text = str(value)
        details.append(f"{name.replace('_', ' ').capitalize()}: {text[:200]}{'...' if len(text) > 200 else ''}")
    return details


def _queue(app, exc, method, path, query, body):
    grant, key = exc.grant, exc.key
    route, params = match_route(app, method, path)
    payload = {"method": method, "path": path, "query": query, "body": body}
    with connection() as conn:
        manager = conn.execute("""
            SELECT cm.id,cm.manager_user_id,u.full_name,c.display_name FROM creator_managers cm
            JOIN users u ON u.id=cm.manager_user_id JOIN creators c ON c.id=cm.creator_id WHERE cm.id=%s
            """, (grant["manager_id"],)).fetchone()
        permission = conn.execute("SELECT id,description FROM permissions WHERE key=%s", (key,)).fetchone()
        deal_id = params.get("deal_id")
        deal = conn.execute("SELECT id,title FROM deals WHERE id=%s AND creator_id=%s",
                            (deal_id, grant["id"])).fetchone() if deal_id else None
        # Sending the same request twice does not queue it twice.
        existing = conn.execute("""
            SELECT id FROM creator_manager_actions WHERE manager_id=%s AND permission_id=%s AND status='pending'
              AND expires_at>now() AND payload=%s
            """, (manager["id"], permission["id"], Jsonb(payload))).fetchone()
        if existing:
            action_id = existing["id"]
        else:
            summary = f"{manager['full_name']} wants to: {permission['description']}"
            if deal:
                summary += f" ({deal['title']})"
            details = describe_target(conn, grant["id"], params, body if isinstance(body, dict) else None)
            if details:
                summary += ". " + ". ".join(details)
            action_id = conn.execute("""
                INSERT INTO creator_manager_actions(creator_id,manager_id,permission_id,action,summary,payload,deal_id,
                    requested_by_user_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
                """, (grant["id"], manager["id"], permission["id"], route.name if route else key, summary,
                      Jsonb(payload), deal["id"] if deal else None, manager["manager_user_id"])).fetchone()["id"]
            conn.execute("""
                INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,
                    entity_id,deep_link)
                VALUES (%s,'creator',%s,'manager_action.requested','Approval needed',%s,'creator_manager_action',%s,
                    '/creator/team')
                """, (grant["owner_user_id"], grant["id"], summary, action_id))
            audit(conn, manager["manager_user_id"], "manager_action.queued", "creator_manager_action", action_id,
                  creator_id=grant["id"], manager_id=manager["id"], metadata={"key": key, "path": path})
    return {"queued": True, "action_id": str(action_id),
            "message": f"Sent to {manager['display_name']} for approval. It happens once they approve it."}


async def queue_ask_me_first(request: Request, exc: AskMeFirst):
    """Exception handler. The request's own transaction already rolled back, so this uses a new connection.
    The caller is the manager the engine resolved from the verified token (exc.grant)."""
    try:
        raw = await request.body()  # cached by FastAPI on this request object when the route read it
        body = json.loads(raw) if raw else None
    except (ValueError, RuntimeError):
        body = None
    content = await run_in_threadpool(_queue, request.app, exc, request.method, request.url.path,
                                      request.url.query, body)
    return JSONResponse(status_code=202, content=content)


# ---------------------------------------------------------------- replay
def _body_model(hint):
    if isinstance(hint, type) and issubclass(hint, BaseModel):
        return hint
    if typing.get_origin(hint) in (typing.Union, getattr(typing, "UnionType", type(int | str))):
        for arg in typing.get_args(hint):
            if isinstance(arg, type) and issubclass(arg, BaseModel):
                return arg
    return None


def replay(app, conn, payload, manager_user_id):
    """Call the endpoint of the stored request as the manager, on `conn`. Raises what the endpoint raises."""
    route, params = match_route(app, payload["method"], payload["path"])
    if route is None or inspect.iscoroutinefunction(route.endpoint):
        raise ValueError("This action can no longer be replayed")
    hints = typing.get_type_hints(route.endpoint)  # Annotated stripped: Context becomes the plain tuple
    query = dict(parse_qsl(payload.get("query") or ""))
    kwargs = {}
    for name, param in inspect.signature(route.endpoint).parameters.items():
        hint = hints.get(name)
        body_model = _body_model(hint)
        if name == "ctx":  # every workspace endpoint takes its (connection, user id) as ctx: Context
            kwargs[name] = (conn, manager_user_id)
        elif name in params:
            kwargs[name] = TypeAdapter(hint).validate_python(params[name])
        elif body_model is not None:
            kwargs[name] = body_model.model_validate(payload.get("body") or {})
        elif name in query:
            kwargs[name] = TypeAdapter(hint).validate_python(query[name])
        elif param.default is inspect.Parameter.empty:
            raise ValueError(f"This action can no longer be replayed ({name})")
    return route.endpoint(**kwargs)


def expire_stale(conn, creator_id):
    conn.execute("""
        UPDATE creator_manager_actions SET status='expired' WHERE creator_id=%s AND status='pending' AND expires_at<=now()
        """, (creator_id,))


def _pending(conn, creator_id, action_id):
    expire_stale(conn, creator_id)
    action = conn.execute("""
        SELECT a.*,p.key FROM creator_manager_actions a JOIN permissions p ON p.id=a.permission_id
        WHERE a.id=%s AND a.creator_id=%s FOR UPDATE OF a
        """, (action_id, creator_id)).fetchone()
    if action is None:
        raise missing()
    if action["status"] == "expired":
        raise conflict("This request expired.")
    if action["status"] != "pending":
        raise conflict("This request was already answered.")
    return action


def _notify(conn, action, title):
    conn.execute("""
        INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id,
            deep_link)
        VALUES (%s,'creator',%s,%s,%s,%s,'creator_manager_action',%s,'/creator/team')
        """, (action["requested_by_user_id"], action["creator_id"], "manager_action." + title.split()[-1].lower(),
              title, action["summary"], action["id"]))


# ---------------------------------------------------------------- endpoints
@router.get("")
def list_actions(creator_id: UUID, ctx: Context, status: str | None = None):
    """The creator sees every queued action; a manager sees only their own."""
    conn, uid = ctx
    actor = team_actor(conn, uid, creator_id)
    expire_stale(conn, creator_id)
    return {"actions": conn.execute(ACTION + """
        WHERE a.creator_id=%s AND (%s OR a.requested_by_user_id=%s) AND (%s::text IS NULL OR a.status=%s)
        ORDER BY a.created_at DESC,a.id DESC
        """, (creator_id, actor["owner"], uid, status, status)).fetchall()}


@router.post("/{action_id}/approve")
def approve_action(creator_id: UUID, action_id: UUID, request: Request, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    action = _pending(conn, creator_id, action_id)
    # Role changes apply immediately (section 16): the manager must still be active and still hold the key.
    manager = conn.execute(f"SELECT cm.id,cm.manager_user_id FROM creator_managers cm WHERE cm.id=%s AND {LIVE_MANAGER}",
                           (action["manager_id"],)).fetchone()
    error = None
    if manager is None:
        error = "This person is no longer your manager."
    elif not creator_grant(conn, manager["manager_user_id"], creator_id, action["key"], deal_id=action["deal_id"]):
        error = "The manager no longer has permission for this."
    result = None
    if error is None:
        token = APPROVED_ACTION.set((manager["id"], action["key"]))
        try:
            with conn.transaction():  # a savepoint: a failed replay leaves nothing behind
                result = jsonable_encoder(replay(request.app, conn, action["payload"], manager["manager_user_id"]))
        except HTTPException as exc:
            error = exc.detail if isinstance(exc.detail, str) else json.dumps(jsonable_encoder(exc.detail))
        except ValidationError:
            error = "The stored request is no longer valid"
        except ValueError as exc:
            error = str(exc)
        except psycopg.IntegrityError:
            error = "The operation conflicts with the current record or workflow state"
        finally:
            APPROVED_ACTION.reset(token)
    status = "failed" if error else "approved"
    conn.execute("""
        UPDATE creator_manager_actions SET status=%s,decided_by_user_id=%s,decided_at=now(),result=%s WHERE id=%s
        """, (status, uid, Jsonb({"detail": error} if error else result), action_id))
    audit(conn, uid, f"manager_action.{status}", "creator_manager_action", action_id, creator_id=creator_id,
          deal_id=action["deal_id"], metadata={"manager_id": str(action["manager_id"]), "key": action["key"],
                                               "error": error})
    _notify(conn, action, "Request approved" if not error else "Request failed")
    return conn.execute(ACTION + " WHERE a.id=%s", (action_id,)).fetchone()


@router.post("/{action_id}/reject")
def reject_action(creator_id: UUID, action_id: UUID, ctx: Context, data: ActionNote | None = None):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    action = _pending(conn, creator_id, action_id)
    note = data.note if data else None
    conn.execute("""
        UPDATE creator_manager_actions SET status='rejected',decided_by_user_id=%s,decided_at=now(),decision_note=%s
        WHERE id=%s
        """, (uid, note, action_id))
    audit(conn, uid, "manager_action.rejected", "creator_manager_action", action_id, creator_id=creator_id,
          deal_id=action["deal_id"], metadata={"manager_id": str(action["manager_id"]), "key": action["key"],
                                               "note": note})
    _notify(conn, action, "Request rejected")
    return conn.execute(ACTION + " WHERE a.id=%s", (action_id,)).fetchone()


@router.post("/{action_id}/cancel")
def cancel_action(creator_id: UUID, action_id: UUID, ctx: Context):
    """Only the manager who asked can withdraw a queued action."""
    conn, uid = ctx
    actor = team_actor(conn, uid, creator_id)
    action = _pending(conn, creator_id, action_id)
    if action["requested_by_user_id"] != uid:
        raise missing()
    conn.execute("UPDATE creator_manager_actions SET status='cancelled' WHERE id=%s", (action_id,))
    audit(conn, uid, "manager_action.cancelled", "creator_manager_action", action_id, creator_id=creator_id,
          manager_id=actor["manager_id"], metadata={"key": action["key"]})
    return conn.execute(ACTION + " WHERE a.id=%s", (action_id,)).fetchone()
