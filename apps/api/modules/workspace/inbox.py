"""Inbox, company side: participants, privileged opening, chat PDF, AI summary and the contract button.

Message sending and reading keep their own per-type checks in modules/messaging/permissions.py. This module
adds the company-only thread actions and a `capabilities` endpoint that tells the UI which controls to
disable, computed by the same `allowed` check the send endpoint uses.
"""
from datetime import timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import Field

from modules import ai
from modules.messaging.permissions import ACTIONS, allowed, require
from modules.messaging.repository import event
from modules.notify import notify
from modules.rbac import keys as k

from . import pdf
from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up
from .discover_lists import limits
from .schemas import Input

router = APIRouter(prefix="/api/v1", tags=["inbox"])


class AddParticipant(Input):
    member_id: UUID


class OpenIn(Input):
    reason: str = Field(max_length=500)
    step_up_event_id: UUID | None = None


class ExportIn(Input):
    step_up_event_id: UUID


def brand_side(conn, tid, uid, action="read"):
    p = require(conn, tid, uid, action)
    if p["side"] != "brand":
        raise missing()
    return p


THREAD_CONDITIONS = ("own_engagements", "view_only")
CONTRACT_CONDITIONS = ("up_to_approval_limit_else_internal_approval", "within_approval_limit")


def org_key(conn, uid, p, key, **extra):
    extra.setdefault("conditions", CONTRACT_CONDITIONS if key == k.ORG_INBOX_CONTRACT_PROPOSE else THREAD_CONDITIONS)
    if key == k.ORG_INBOX_CONTRACT_PROPOSE:
        extra.setdefault("limit", "approval")
    return org_grant(conn, uid, p["org_id"], key, branch=p["branch_id"], owners=(p["org_member_id"],), **extra)




def live_brand(conn, tid):
    return conn.execute("""
        SELECT p.id,p.user_id,p.org_member_id,p.label,p.role_label,p.branch_id,p.is_primary_contact,u.full_name
        FROM chat_participants p JOIN users u ON u.id=p.user_id
        WHERE p.thread_id=%s AND p.side='brand' AND p.removed_at IS NULL ORDER BY p.added_at,p.id
        """, (tid,)).fetchall()


def access_log(conn, tid, limit=20):
    return conn.execute("""
        SELECT a.id,a.reason,a.accessed_at,u.full_name AS member_name
        FROM thread_privileged_access a JOIN org_members m ON m.id=a.member_id JOIN users u ON u.id=m.user_id
        WHERE a.thread_id=%s ORDER BY a.accessed_at DESC,a.id LIMIT %s
        """, (tid, limit)).fetchall()


def need(conn, uid, p, key, **extra):
    if not org_key(conn, uid, p, key, **extra):
        raise missing()


# ---------------------------------------------------------------- capabilities and banner
@router.get("/conversations/{tid}/capabilities")
def capabilities(tid: UUID, ctx: Context):
    conn, uid = ctx
    p = require(conn, tid, uid)
    actions = {name: bool(allowed(conn, tid, uid, name)) for name in ACTIONS}
    out = {"side": p["side"], "actions": actions, "primary_user_id": None, "privileged_access": access_log(conn, tid),
           "can": {}, "org_id": p["org_id"], "participants": []}
    if p["side"] == "brand":
        out["participants"] = live_brand(conn, tid)
        out["primary_user_id"] = next((r["user_id"] for r in out["participants"] if r["is_primary_contact"]), None)
        out["can"] = {name: bool(org_key(conn, uid, p, key, step_up_gap=True)) for name, key in (
            ("add_participant", k.ORG_INBOX_PARTICIPANTS_ADD), ("remove_participant", k.ORG_INBOX_PARTICIPANTS_REMOVE),
            ("set_primary", k.ORG_INBOX_PARTICIPANTS_SET_PRIMARY), ("export", k.ORG_INBOX_CHAT_EXPORT),
            ("summarize", k.ORG_INBOX_AI_SUMMARIZE), ("propose_contract", k.ORG_INBOX_CONTRACT_PROPOSE),
            ("search", k.ORG_INBOX_SEARCH_USE))}
    return out


# ---------------------------------------------------------------- participants
@router.get("/conversations/{tid}/participant-candidates")
def candidates(tid: UUID, ctx: Context):
    conn, uid = ctx
    p = brand_side(conn, tid, uid)
    if not org_key(conn, uid, p, k.ORG_INBOX_PARTICIPANTS_ADD):
        raise missing()
    rows = conn.execute("""
        SELECT m.id AS member_id,m.user_id,u.full_name,m.home_branch_id AS branch_id FROM org_members m
        JOIN users u ON u.id=m.user_id AND u.status='active' AND u.deleted_at IS NULL
        WHERE m.org_id=%s AND m.status='active' AND NOT EXISTS (
            SELECT 1 FROM chat_participants x WHERE x.thread_id=%s AND x.user_id=m.user_id AND x.removed_at IS NULL)
        ORDER BY u.full_name,m.id
        """, (p["org_id"], tid)).fetchall()
    return {"candidates": [{"member_id": r["member_id"], "full_name": r["full_name"]} for r in rows
                           if org_grant(conn, r["user_id"], p["org_id"], k.ORG_INBOX_MESSAGES_READ, branch=r["branch_id"],
                                        owners=(r["member_id"],), conditions=("own_engagements", "view_only"),
                                        allow_overrides=False)]}


@router.post("/conversations/{tid}/participants", status_code=201)
def add_participant(tid: UUID, data: AddParticipant, ctx: Context):
    conn, uid = ctx
    conn.execute("SELECT id FROM chat_threads WHERE id=%s FOR UPDATE", (tid,))
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_PARTICIPANTS_ADD)
    target = conn.execute("""
        SELECT m.id,m.user_id,m.home_branch_id,u.full_name,o.name AS org_name FROM org_members m
        JOIN users u ON u.id=m.user_id AND u.status='active' AND u.deleted_at IS NULL
        JOIN organizations o ON o.id=m.org_id
        WHERE m.id=%s AND m.org_id=%s AND m.status='active'
        """, (data.member_id, p["org_id"])).fetchone()
    if target is None:
        raise missing()
    if conn.execute("SELECT 1 FROM chat_participants WHERE thread_id=%s AND user_id=%s AND removed_at IS NULL",
                    (tid, target["user_id"])).fetchone():
        raise conflict("This colleague is already in the conversation")
    conn.execute("""
        INSERT INTO chat_participants(thread_id,user_id,side,org_member_id,label,branch_id,added_by_user_id)
        VALUES (%s,%s,'brand',%s,%s,%s,%s)
        """, (tid, target["user_id"], target["id"], f"{target['org_name']}, contact {target['full_name']}",
              target["home_branch_id"], uid))
    if allowed(conn, tid, target["user_id"]) is None:
        raise HTTPException(422, "This colleague has no inbox access to this conversation")
    notify(conn, [target["user_id"]], "inbox.participant_added", "You were added to a conversation",
           org_id=p["org_id"], entity_type="thread", entity_id=tid, deep_link=f"/brand/inbox/{tid}")
    audit(conn, uid, "thread.participant_added", "thread", tid, org_id=p["org_id"], metadata={"member": str(target["id"])})
    event(conn, tid, "conversation.updated")
    return {"participants": live_brand(conn, tid)}


@router.delete("/conversations/{tid}/participants/{user_id}")
def remove_participant(tid: UUID, user_id: UUID, ctx: Context):
    conn, uid = ctx
    conn.execute("SELECT id FROM chat_threads WHERE id=%s FOR UPDATE", (tid,))
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_PARTICIPANTS_REMOVE)
    rows = live_brand(conn, tid)
    target = next((r for r in rows if r["user_id"] == user_id), None)
    if target is None:
        raise missing()
    if target["is_primary_contact"]:
        raise conflict("Name another primary contact before removing this one")
    if len(rows) <= 1:
        raise conflict("A conversation keeps at least one colleague from your company")
    conn.execute("UPDATE chat_participants SET removed_at=now() WHERE id=%s", (target["id"],))
    notify(conn, [user_id], "inbox.participant_removed", "You were removed from a conversation",
           org_id=p["org_id"], entity_type="thread", entity_id=tid)
    audit(conn, uid, "thread.participant_removed", "thread", tid, org_id=p["org_id"], metadata={"user": str(user_id)})
    event(conn, tid, "conversation.updated")
    return {"participants": live_brand(conn, tid)}


@router.post("/conversations/{tid}/participants/{user_id}/primary")
def set_primary(tid: UUID, user_id: UUID, ctx: Context):
    conn, uid = ctx
    conn.execute("SELECT id FROM chat_threads WHERE id=%s FOR UPDATE", (tid,))
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_PARTICIPANTS_SET_PRIMARY)
    if not any(r["user_id"] == user_id for r in live_brand(conn, tid)):
        raise missing()
    conn.execute("UPDATE chat_participants SET is_primary_contact=false WHERE thread_id=%s AND side='brand' "
                 "AND removed_at IS NULL AND is_primary_contact", (tid,))
    conn.execute("UPDATE chat_participants SET is_primary_contact=true WHERE thread_id=%s AND user_id=%s AND removed_at IS NULL",
                 (tid, user_id))
    audit(conn, uid, "thread.primary_changed", "thread", tid, org_id=p["org_id"], metadata={"user": str(user_id)})
    event(conn, tid, "conversation.updated")
    return {"participants": live_brand(conn, tid)}


# ---------------------------------------------------------------- opening a thread you are not in
def privileged_grant(conn, uid, org_id, tid):
    branches = {r["branch_id"] for r in live_brand(conn, tid)} or {None}
    return any(org_grant(conn, uid, org_id, k.ORG_INBOX_THREADS_OPEN_PRIVILEGED, branch=b, step_up_gap=True)
               for b in branches)


def org_thread(conn, org_id, tid):
    row = conn.execute("""
        SELECT t.id,t.creator_id,c.display_name AS creator_name FROM chat_threads t JOIN creators c ON c.id=t.creator_id
        WHERE t.id=%s AND t.org_id=%s AND t.thread_type='brand_creator'
        """, (tid, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


@router.get("/organizations/{org_id}/threads")
def org_threads(org_id: UUID, ctx: Context):
    """Company threads the caller is in, plus those they may open with a logged reason."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_INBOX_THREADS_VIEW, collection=True)
    rows = conn.execute("""
        SELECT t.id,t.creator_id,c.display_name AS creator_name,t.last_message_at,
               EXISTS (SELECT 1 FROM chat_participants p WHERE p.thread_id=t.id AND p.user_id=%s
                       AND p.removed_at IS NULL) AS is_participant,
               ARRAY(SELECT u.full_name FROM chat_participants p JOIN users u ON u.id=p.user_id
                     WHERE p.thread_id=t.id AND p.side='brand' AND p.removed_at IS NULL ORDER BY p.added_at) AS colleagues
        FROM chat_threads t JOIN creators c ON c.id=t.creator_id
        WHERE t.org_id=%s AND t.thread_type='brand_creator'
        ORDER BY t.last_message_at DESC NULLS LAST,t.id LIMIT 200
        """, (uid, org_id)).fetchall()
    out = []
    for r in rows:
        r["can_open_privileged"] = not r["is_participant"] and privileged_grant(conn, uid, org_id, r["id"])
        if r["is_participant"] or r["can_open_privileged"]:
            out.append(r)
    return {"threads": out, "window_minutes": limits(conn, "inbox")["privileged_open_minutes"],
            "reason_min_chars": limits(conn, "inbox")["privileged_reason_min_chars"]}


@router.post("/organizations/{org_id}/threads/{tid}/open-privileged", status_code=201)
def open_privileged(org_id: UUID, tid: UUID, data: OpenIn, ctx: Context):
    conn, uid = ctx
    thread = org_thread(conn, org_id, tid)
    if not privileged_grant(conn, uid, org_id, tid):
        raise missing()
    member = conn.execute("SELECT id FROM org_members WHERE org_id=%s AND user_id=%s AND status='active'",
                          (org_id, uid)).fetchone()
    if conn.execute("SELECT 1 FROM chat_participants WHERE thread_id=%s AND user_id=%s AND removed_at IS NULL",
                    (tid, uid)).fetchone():
        raise conflict("You are already in this conversation")
    cap = limits(conn, "inbox")
    reason = data.reason.strip()
    if len(reason) < cap["privileged_reason_min_chars"]:
        raise HTTPException(422, f"Give a reason of at least {cap['privileged_reason_min_chars']} characters")
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    consume_step_up(conn, uid, data.step_up_event_id, "security_change", "chat_thread", tid)
    conn.execute("INSERT INTO thread_privileged_access(thread_id,org_id,member_id,reason) VALUES (%s,%s,%s,%s)",
                 (tid, org_id, member["id"], reason))
    people = conn.execute("""
        SELECT user_id,side::text AS side FROM chat_participants WHERE thread_id=%s AND removed_at IS NULL
        """, (tid,)).fetchall()
    notify(conn, [r["user_id"] for r in people if r["side"] == "brand"], "inbox.privileged_open",
           "A colleague opened your conversation", body=reason, org_id=org_id, entity_type="thread", entity_id=tid)
    notify(conn, [r["user_id"] for r in people if r["side"] == "creator"], "inbox.privileged_open",
           "A company admin opened this conversation", body=reason, creator_id=thread["creator_id"],
           entity_type="thread", entity_id=tid)
    audit(conn, uid, "thread.opened_privileged", "thread", tid, org_id=org_id, metadata={"reason": reason})
    return privileged_view(conn, org_id, tid, member["id"])


def privileged_view(conn, org_id, tid, member_id):
    window = limits(conn, "inbox")["privileged_open_minutes"]
    grant = conn.execute("""
        SELECT accessed_at,accessed_at+make_interval(mins=>%s) AS valid_until FROM thread_privileged_access
        WHERE thread_id=%s AND member_id=%s AND accessed_at+make_interval(mins=>%s)>now()
        ORDER BY accessed_at DESC LIMIT 1
        """, (window, tid, member_id, window)).fetchone()
    if grant is None:
        raise HTTPException(403, "Open this conversation with a reason first")
    messages = conn.execute("""
        SELECT m.id,m.kind::text AS kind,CASE WHEN m.deleted_at IS NULL THEN m.body END AS body,m.created_at,
               COALESCE(p.label,'System') AS sender_label,
               COALESCE((SELECT jsonb_agg(jsonb_build_object('id',f.id,'name',f.original_name))
                         FROM chat_message_attachments a JOIN files f ON f.id=a.file_id
                         WHERE a.message_id=m.id AND m.deleted_at IS NULL),'[]') AS attachments
        FROM chat_messages m LEFT JOIN chat_participants p ON p.id=m.sender_participant_id
        WHERE m.thread_id=%s ORDER BY m.created_at DESC,m.id DESC LIMIT 200
        """, (tid,)).fetchall()
    return {"thread_id": tid, "read_only": True, "valid_until": grant["valid_until"],
            "banner": "You opened this conversation without being in it. Your name and reason are logged and shown to its participants.",
            "messages": list(reversed(messages))}


@router.get("/organizations/{org_id}/threads/{tid}/privileged")
def read_privileged(org_id: UUID, tid: UUID, ctx: Context):
    conn, uid = ctx
    org_thread(conn, org_id, tid)
    if not privileged_grant(conn, uid, org_id, tid):
        raise missing()
    member = conn.execute("SELECT id FROM org_members WHERE org_id=%s AND user_id=%s AND status='active'",
                          (org_id, uid)).fetchone()
    return privileged_view(conn, org_id, tid, member["id"])


# ---------------------------------------------------------------- chat PDF
def message_lines(conn, tid, cap):
    return conn.execute("""
        SELECT m.created_at,m.kind::text AS kind,CASE WHEN m.deleted_at IS NULL THEN m.body ELSE '[deleted]' END AS body,
               COALESCE(p.label,'System') AS sender,
               ARRAY(SELECT f.original_name FROM chat_message_attachments a JOIN files f ON f.id=a.file_id
                     WHERE a.message_id=m.id AND m.deleted_at IS NULL) AS files
        FROM chat_messages m LEFT JOIN chat_participants p ON p.id=m.sender_participant_id
        WHERE m.thread_id=%s ORDER BY m.created_at,m.id LIMIT %s
        """, (tid, cap)).fetchall()


@router.post("/conversations/{tid}/export")
def export_chat(tid: UUID, data: ExportIn, ctx: Context):
    conn, uid = ctx
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_CHAT_EXPORT,
                step_up=True)
    consume_step_up(conn, uid, data.step_up_event_id, "export_data", "chat_thread", tid)
    cap = limits(conn, "inbox")["chat_export_max_messages"]
    head = conn.execute("""
        SELECT o.name AS org_name,c.display_name AS creator_name FROM chat_threads t JOIN organizations o ON o.id=t.org_id
        JOIN creators c ON c.id=t.creator_id WHERE t.id=%s
        """, (tid,)).fetchone()
    blocks = [("h1", f"Conversation: {head['org_name']} and {head['creator_name']}"),
              ("body", f"Exported by {p['full_name']} on {conn.execute('SELECT now() AS n').fetchone()['n']:%Y-%m-%d %H:%M} UTC")]
    for m in message_lines(conn, tid, cap):
        when = m["created_at"].astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
        text = (m["body"] or "").strip()
        if m["files"]:
            text = (text + " " if text else "") + "[files: " + ", ".join(m["files"]) + "]"
        blocks.append(("body", f"{when}  {m['sender']}: {text}"))
    audit(conn, uid, "thread.exported", "thread", tid, org_id=p["org_id"], metadata={"format": "pdf"})
    return Response(pdf.build(blocks), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="conversation.pdf"'})


# ---------------------------------------------------------------- AI summary and contract button
def ai_enabled(conn, org_id):
    """The company switch (setting `ai_enabled`, default on, definitions from migration 0020/0100)."""
    return conn.execute("""
        SELECT COALESCE(v.value, d.default_value) = 'true'::jsonb AS on FROM company_setting_definitions d
        LEFT JOIN company_setting_values v ON v.org_id=%s AND v.key=d.key WHERE d.key='ai_enabled'
        """, (org_id,)).fetchone()["on"]


def summary_input(conn, tid, cfg):
    """The text the model reads: the newest messages that fit the caps, attachments reduced to file names.

    Only chat_messages are read. Brand-internal notes and the creator-manager side channel live in
    chat_internal_notes and are never queried here.
    """
    rows = conn.execute("""
        SELECT m.id,m.created_at,COALESCE(p.label,'System') AS sender,m.body,
          COALESCE((SELECT array_agg(f.original_name ORDER BY f.original_name) FROM chat_message_attachments a
                    JOIN files f ON f.id=a.file_id WHERE a.message_id=m.id AND f.scan_status='clean'),'{}') AS files
        FROM chat_messages m LEFT JOIN chat_participants p ON p.id=m.sender_participant_id
        WHERE m.thread_id=%s AND m.deleted_at IS NULL AND m.kind::text IN ('text','attachment','voice_note')
        ORDER BY m.created_at DESC,m.id DESC LIMIT %s
        """, (tid, cfg["messages"])).fetchall()
    lines, used, kept = [], 0, []
    for r in rows:  # newest first, stop when the character cap is reached
        text = (r["body"] or "")[:cfg["message_chars"]]
        if r["files"]:
            text = (text + " " if text else "") + "[files: " + ", ".join(r["files"]) + "]"
        if not text:
            continue
        line = f"{r['created_at']:%Y-%m-%d %H:%M} {r['sender']}: {text}"
        if lines and used + len(line) > cfg["chars"]:
            break
        lines.append(line[:cfg["chars"]])
        used += len(lines[-1])
        kept.append(r)
    lines.reverse()
    kept.reverse()
    return kept, "\n".join(lines)


@router.post("/conversations/{tid}/summary", status_code=201)
def summarize(tid: UUID, ctx: Context):
    """Summarize the conversation with the configured model for a brand member who may read it."""
    conn, uid = ctx
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_AI_SUMMARIZE)
    if not ai_enabled(conn, p["org_id"]):
        raise HTTPException(403, "AI summaries are turned off for your company.")
    if ai.config() is None:
        raise HTTPException(503, "AI summaries are not configured on this server.")
    s = ai.settings(conn)
    # One request per company at a time, so the daily limit cannot be passed by parallel requests.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (str(p["org_id"]),))
    used = conn.execute("""
        SELECT count(*) AS n FROM chat_ai_summaries WHERE org_id=%s AND created_at >= date_trunc('day', now())
        """, (p["org_id"],)).fetchone()["n"]
    if used >= s["summary_daily_limit"]:
        raise HTTPException(429, "Your company has used today's AI summaries. Try again tomorrow.")
    messages, text = summary_input(conn, tid, {
        "messages": limits(conn, "inbox")["summary_max_messages"], "chars": s["summary_max_input_chars"],
        "message_chars": s["summary_max_message_chars"]})
    if not messages:
        raise HTTPException(422, "No messages to summarize yet.")
    try:
        result = ai.complete(s["summary_system_prompt"], text, max_tokens=s["summary_max_output_tokens"],
                             timeout=s["summary_timeout_seconds"])
    except ai.AiError as error:
        raise HTTPException(502, str(error)) from None
    row = conn.execute("""
        INSERT INTO chat_ai_summaries(thread_id,org_id,requested_by_user_id,from_message_id,to_message_id,summary,model,
                                      message_count,prompt_tokens,completion_tokens)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id,summary,model,created_at
        """, (tid, p["org_id"], uid, messages[0]["id"], messages[-1]["id"], result["text"], result["model"],
              len(messages), result["prompt_tokens"], result["completion_tokens"])).fetchone()
    audit(conn, uid, "thread.summarized", "thread", tid, org_id=p["org_id"],
          metadata={"summary_id": str(row["id"]), "model": result["model"], "messages": len(messages),
                    "prompt_tokens": result["prompt_tokens"], "completion_tokens": result["completion_tokens"]})
    return row


@router.get("/conversations/{tid}/summary")
def latest_summary(tid: UUID, ctx: Context):
    conn, uid = ctx
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_AI_SUMMARIZE)
    return {"summary": conn.execute("""
        SELECT id,summary,model,created_at FROM chat_ai_summaries WHERE thread_id=%s ORDER BY created_at DESC LIMIT 1
        """, (tid,)).fetchone(),
        "configured": ai.config() is not None, "enabled": ai_enabled(conn, p["org_id"])}

@router.get("/conversations/{tid}/contract-target")
def contract_target(tid: UUID, ctx: Context):
    """What the 'Propose contract' button opens: the open deal in this conversation, if there is one."""
    conn, uid = ctx
    p = brand_side(conn, tid, uid)
    need(conn, uid, p, k.ORG_INBOX_CONTRACT_PROPOSE)
    deal = conn.execute("""
        SELECT id,deal_number,title,status::text AS status FROM deals WHERE thread_id=%s AND status<>'cancelled'
        ORDER BY created_at DESC LIMIT 1
        """, (tid,)).fetchone()
    origin = conn.execute("""
        SELECT CASE WHEN invitation_id IS NOT NULL THEN 'invitation_id' WHEN application_id IS NOT NULL THEN 'application_id'
                    ELSE 'registration_id' END AS field,
               COALESCE(invitation_id,application_id,registration_id) AS id
        FROM chat_thread_origins WHERE thread_id=%s AND COALESCE(invitation_id,application_id,registration_id) IS NOT NULL
        ORDER BY created_at DESC LIMIT 1
        """, (tid,)).fetchone()
    return {"deal": deal, "creator_id": p["creator_id"], "org_id": p["org_id"], "origin": origin}
