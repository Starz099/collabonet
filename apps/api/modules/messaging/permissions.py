"""Fail closed: active, explicitly assigned participants only, with live permission checks.

Every message type has its own key (collabonet-flow-v3 section 10.7), so a member may type text and links while
documents, media or voice notes stay locked, at the upload endpoint as well as when the message is sent.
Privileged non-participant read, and scoped override grants, require a later audited access flow, so chat counts
role grants only.
"""
import re

from fastapi import HTTPException

from modules.rbac import keys as k
from modules.rbac.engine import creator_grant, org_grant

# action: (company key, creator key)
ACTIONS = {
    "read": (k.ORG_INBOX_MESSAGES_READ, k.CREATOR_INBOX_MESSAGES_READ),
    "download": (k.ORG_INBOX_FILES_DOWNLOAD, k.CREATOR_INBOX_FILES_DOWNLOAD),
    "notes_read": (k.ORG_INBOX_NOTES_READ, k.CREATOR_INBOX_SIDE_CHANNEL_READ),
    "send_text": (k.ORG_INBOX_MESSAGES_SEND_TEXT, k.CREATOR_INBOX_MESSAGES_SEND_TEXT),
    "send_link": (k.ORG_INBOX_MESSAGES_SEND_LINK, k.CREATOR_INBOX_MESSAGES_SEND_LINK),
    "send_document": (k.ORG_INBOX_MESSAGES_SEND_DOCUMENT, k.CREATOR_INBOX_MESSAGES_SEND_DOCUMENT),
    "send_media": (k.ORG_INBOX_MESSAGES_SEND_MEDIA, k.CREATOR_INBOX_MESSAGES_SEND_MEDIA),
    "send_voice": (k.ORG_INBOX_MESSAGES_SEND_VOICE, k.CREATOR_INBOX_MESSAGES_SEND_VOICE),
    "react": (k.ORG_INBOX_MESSAGES_REACT, k.CREATOR_INBOX_MESSAGES_REACT),
    "pin": (k.ORG_INBOX_MESSAGES_PIN, k.CREATOR_INBOX_MESSAGES_PIN),
    # The creator side has no edit key: editing your own text needs the right to send text.
    "edit_own": (k.ORG_INBOX_MESSAGES_EDIT_OWN, k.CREATOR_INBOX_MESSAGES_SEND_TEXT),
    "delete_own": (k.ORG_INBOX_MESSAGES_DELETE_OWN, k.CREATOR_INBOX_MESSAGES_DELETE_OWN),
    "notes_write": (k.ORG_INBOX_NOTES_WRITE, k.CREATOR_INBOX_SIDE_CHANNEL_WRITE),
}
READS = {"read", "download", "notes_read"}
LINK = re.compile(r"(?:https?://|www\.)\S", re.IGNORECASE)


def attachment_action(mime_type):
    mime = mime_type.split(";")[0].strip().lower()
    if mime.startswith("audio/"):
        return "send_voice"
    if mime.startswith(("image/", "video/")):
        return "send_media"
    return "send_document"


def message_actions(body, mime_types):
    """The send keys a message needs: text, a link inside it, and one per attachment type."""
    actions = {attachment_action(m) for m in mime_types}
    if body.strip():
        actions.add("send_text")
    if LINK.search(body):
        actions.add("send_link")
    return actions


def allowed(conn, thread_id, user_id, action=False):
    """The participant row when the user may take `action` here, else None.

    `action` is a key of ACTIONS; True means send_text (the plain "can write") and False means read.
    """
    action = action if isinstance(action, str) else ("send_text" if action else "read")
    org_key, creator_key = ACTIONS[action]
    row = conn.execute("""
      SELECT p.*, t.org_id, t.agency_org_id, t.creator_id, t.other_creator_id, t.thread_type,
             t.archived_at, u.full_name, cm.creator_id AS managed_creator_id
      FROM chat_participants p JOIN chat_threads t ON t.id=p.thread_id
      JOIN users u ON u.id=p.user_id
      LEFT JOIN creator_managers cm ON cm.id=p.creator_manager_id
      WHERE p.thread_id=%s AND p.user_id=%s AND p.removed_at IS NULL
        AND u.status='active' AND u.deleted_at IS NULL
        AND EXISTS(SELECT 1 FROM chat_thread_origins o WHERE o.thread_id=t.id)
    """, (thread_id, user_id)).fetchone()
    if not row or (action not in READS and row["archived_at"]):
        return None
    if row["side"] in ("brand", "agency"):  # agency staff sit in brand-agency threads (agency_org_id)
        org_id = row["agency_org_id"] if row["side"] == "agency" else row["org_id"]
        grant = org_grant(conn, user_id, org_id, org_key, branch=row["branch_id"],
                          owners=(row["org_member_id"],), conditions=("own_engagements", "view_only"),
                          allow_overrides=False)
        return row if grant and grant["member_id"] == row["org_member_id"] else None
    if row["creator_manager_id"]:
        if row["managed_creator_id"] not in (row["creator_id"], row["other_creator_id"]):
            return None
        grant = creator_grant(conn, user_id, row["managed_creator_id"], creator_key, allow_overrides=False)
        return row if grant and grant["manager_id"] == row["creator_manager_id"] else None
    for creator_id in (row["creator_id"], row["other_creator_id"]):
        grant = creator_id and creator_grant(conn, user_id, creator_id, creator_key)
        if grant and grant["owner"]:
            return row
    return None


def require(conn, thread_id, user_id, action=False):
    row = allowed(conn, thread_id, user_id, action)
    if row is None:
        raise HTTPException(404, "Conversation unavailable")
    return row

