"""Connection drafts: a manager drafts a collaboration request, only the creator sends it.

Drafting needs creator.network.requests.draft. Sending needs creator.network.requests.send, which is
creator-only, and goes through the same code as a request written by the creator (network.py).
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException

from modules.notify import notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, require_creator
from .common import audit
from .creator_profile import limit
from .network import CollabRequest, send_collab_request
from .schemas import Input, Name, Note, Patch

router = APIRouter(prefix="/api/v1/creators/{creator_id}/collab-drafts", tags=["creator network"])
DRAFT = """
SELECT d.id,d.creator_id,d.to_creator_id,tc.display_name AS to_name,d.title,d.message,d.status,d.drafted_by_user_id,
    d.drafted_by_manager_id,u.full_name AS drafted_by_name,d.collab_request_id,d.created_at,d.updated_at
FROM creator_collab_drafts d JOIN creators tc ON tc.id=d.to_creator_id JOIN users u ON u.id=d.drafted_by_user_id"""


class Draft(Input):
    to_creator_id: UUID
    title: Name
    message: Note | None = None


class DraftPatch(Patch):
    title: Name = None
    message: Note | None = None


def _read(conn, draft_id):
    return conn.execute(DRAFT + " WHERE d.id=%s", (draft_id,)).fetchone()


def _own(conn, creator_id, draft_id, actor):
    """The open draft. A manager reaches only their own; the creator reaches all."""
    row = conn.execute("""
        SELECT * FROM creator_collab_drafts WHERE id=%s AND creator_id=%s AND status='draft'
          AND (%s::uuid IS NULL OR drafted_by_manager_id=%s) FOR UPDATE""",
                       (draft_id, creator_id, actor["manager_id"], actor["manager_id"])).fetchone()
    if row is None:
        raise missing()
    return row


@router.get("")
def list_drafts(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_DRAFT)
    return {"drafts": conn.execute(DRAFT + """
        WHERE d.creator_id=%s AND d.status='draft' AND (%s::uuid IS NULL OR d.drafted_by_manager_id=%s)
        ORDER BY d.created_at DESC,d.id""", (creator_id, actor["manager_id"], actor["manager_id"])).fetchall()}


@router.post("", status_code=201)
def create_draft(creator_id: UUID, data: Draft, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_DRAFT)
    if data.to_creator_id == creator_id:
        raise HTTPException(422, "Choose another creator")
    if not conn.execute("SELECT 1 FROM creators WHERE id=%s AND status='active' AND is_discoverable",
                        (data.to_creator_id,)).fetchone():
        raise missing()
    conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
    open_count = conn.execute("SELECT count(*) AS n FROM creator_collab_drafts WHERE creator_id=%s AND status='draft'",
                              (creator_id,)).fetchone()["n"]
    if open_count >= limit(conn, "max_open_connection_drafts"):
        raise conflict("Too many drafts are waiting. Send or discard some first.")
    row = conn.execute("""
        INSERT INTO creator_collab_drafts(creator_id,to_creator_id,title,message,drafted_by_user_id,drafted_by_manager_id)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
                       (creator_id, data.to_creator_id, data.title, data.message, uid, actor["manager_id"])).fetchone()
    if actor["manager_id"]:
        who = conn.execute("SELECT full_name FROM users WHERE id=%s", (uid,)).fetchone()["full_name"]
        target = conn.execute("SELECT display_name FROM creators WHERE id=%s", (data.to_creator_id,)).fetchone()
        notify(conn, [actor["owner_user_id"]], "collab_draft.created", "Connection draft to review",
               body=f"{who} drafted a request to {target['display_name']}.", creator_id=creator_id,
               entity_type="creator_collab_draft", entity_id=row["id"], deep_link="/creator/network")
    audit(conn, uid, "collab_draft.created", "creator_collab_draft", row["id"], creator_id=creator_id,
          manager_id=actor["manager_id"])
    return _read(conn, row["id"])


@router.patch("/{draft_id}")
def edit_draft(creator_id: UUID, draft_id: UUID, data: DraftPatch, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_DRAFT)
    _own(conn, creator_id, draft_id, actor)
    changes = data.changes()
    if changes.get("title", "x") is None:
        raise HTTPException(422, "A draft needs a title")
    for column, value in changes.items():
        conn.execute(f"UPDATE creator_collab_drafts SET {column}=%s WHERE id=%s", (value, draft_id))  # column: model field
    conn.execute("UPDATE creator_collab_drafts SET updated_at=now() WHERE id=%s", (draft_id,))
    audit(conn, uid, "collab_draft.edited", "creator_collab_draft", draft_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return _read(conn, draft_id)


@router.delete("/{draft_id}")
def discard_draft(creator_id: UUID, draft_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_DRAFT)
    _own(conn, creator_id, draft_id, actor)
    conn.execute("UPDATE creator_collab_drafts SET status='discarded',updated_at=now() WHERE id=%s", (draft_id,))
    audit(conn, uid, "collab_draft.discarded", "creator_collab_draft", draft_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return {"id": draft_id, "status": "discarded"}


@router.post("/{draft_id}/send", status_code=201)
def send_draft(creator_id: UUID, draft_id: UUID, ctx: Context):
    """The creator reviews a draft and sends it as their own request. A manager gets 403."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_NETWORK_REQUESTS_SEND)
    draft = _own(conn, creator_id, draft_id, actor)
    request = send_collab_request(creator_id, CollabRequest(to_creator_id=draft["to_creator_id"], title=draft["title"],
                                                            message=draft["message"]), ctx)
    conn.execute("UPDATE collab_requests SET drafted_by_manager_id=%s WHERE id=%s", (draft["drafted_by_manager_id"], request["id"]))
    conn.execute("UPDATE creator_collab_drafts SET status='sent',collab_request_id=%s,updated_at=now() WHERE id=%s",
                 (request["id"], draft_id))
    audit(conn, uid, "collab_draft.sent", "creator_collab_draft", draft_id, creator_id=creator_id)
    return request
