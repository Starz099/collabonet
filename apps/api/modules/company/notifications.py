"""Company notifications: turn outbox events into routed notifications, list them, mark them read.

Routing comes from the notification_types table (migration 0021): named owners first, then the people who hold
the type's permission ("always", or only when no owner can be told: "fallback"). A company can switch a type off
in Settings unless the type is security-critical.
"""
import logging
import re
from uuid import UUID

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, ConfigDict

from modules.notify import member_users, notify
from modules.rbac.engine import creator_grant, is_creator_manager, org_grant
from modules.workspace.access import Context, missing
from modules.workspace.common import membership

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["company notifications"])
FIELDS = "id,type,title,body,deep_link,routed_reason,entity_type,entity_id,deal_id,created_at,read_at"


def render(template, values):
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1)) or ""), template or "")


def permission_holders(conn, org_id, key, *, branch, owners, flag, limit):
    """Users who hold `key` here. Conditioned, flagged and limited grants count: they are the people who act."""
    conditions = tuple(r["key"] for r in conn.execute("SELECT key FROM permission_conditions").fetchall())
    members = conn.execute("""
        SELECT m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (org_id,)).fetchall()
    return [m["user_id"] for m in members
            if org_grant(conn, m["user_id"], org_id, key, branch=branch, owners=owners, conditions=conditions,
                         flag=flag, limit=limit, step_up_gap=True)]


def creator_people(conn, event, key):
    """The creator's owner and the managers whose creator role (or a live override) grants `key` for this deal."""
    candidates = [r["user_id"] for r in conn.execute("""
        SELECT c.owner_user_id AS user_id FROM creators c WHERE c.id=%s
        UNION SELECT cm.manager_user_id FROM creator_managers cm
        WHERE cm.creator_id=%s AND cm.manager_user_id IS NOT NULL AND cm.status='active' AND cm.revoked_at IS NULL
        """, (event["creator_id"], event["creator_id"])).fetchall()]
    return [u for u in candidates if creator_grant(conn, u, event["creator_id"], key, deal_id=event["deal_id"])]


def deliver(conn, event):
    """Write the notifications for one outbox row. Returns how many people were told."""
    key = event["permission_key"] or event["type_permission"]
    if event["side"] == "creator":
        people = creator_people(conn, event, key) if key else []
        org_id, creator_id = None, event["creator_id"]
    else:
        if event["rule_enabled"] is False and event["can_disable"]:
            return 0
        if event["rule_enabled"] is None and not event["default_enabled"] and event["can_disable"]:
            return 0
        owners = [m for m in event["owner_member_ids"] if m not in event["exclude_member_ids"]]
        skip_users = set(member_users(conn, event["exclude_member_ids"])) if event["exclude_member_ids"] else set()
        people = [u for u in member_users(conn, owners) if u not in skip_users] if owners else []
        mode = event["holders_mode"]
        if key and (mode == "always" or (mode == "fallback" and not people)):
            people += [u for u in permission_holders(
                conn, event["org_id"], key, branch=event["branch_id"], owners=tuple(event["owner_member_ids"]),
                flag=event["grant_flag"], limit=event["grant_limit"]) if u not in skip_users]
        org_id, creator_id = event["org_id"], None
    values = {**event["payload"], "deal_id": event["deal_id"] or "", "entity_id": event["entity_id"] or ""}
    # One key per event: the same event can never reach one person twice, even when a retry repeats the delivery.
    notify(conn, people, event["type"], render(event["title"], values), body=render(event["body"], values) or None,
           org_id=org_id, creator_id=creator_id, entity_type=event["entity_type"], entity_id=event["entity_id"],
           deal_id=event["deal_id"], deep_link=render(event["link_template"], values) or None,
           reason=event["routed_reason"], dedupe_key=f"outbox:{event['id']}")
    return len(set(people))


def job_setting(conn, key):
    return conn.execute("SELECT value FROM job_settings WHERE key=%s", (key,)).fetchone()["value"]


def dispatch(conn, org_id=None, limit=None):
    """Deliver the outbox rows that are due (one company, or all when org_id is None). Safe to run concurrently.

    A row that fails stays in the queue: attempts and the error class are recorded and the next attempt waits
    with exponential backoff. After the maximum number of attempts the row is marked dead for a person to look at.
    Limits come from job_settings."""
    limit = limit or job_setting(conn, "notification_batch_size")
    max_attempts = job_setting(conn, "notification_max_attempts")
    backoff = job_setting(conn, "notification_backoff_seconds")
    backoff_max = job_setting(conn, "notification_backoff_max_seconds")
    events = conn.execute("""
        SELECT o.*, t.title, t.body, t.link_template, t.routed_reason, t.permission_key AS type_permission,
               t.holders_mode, t.grant_flag, t.grant_limit, t.can_disable, t.default_enabled, t.side,
               r.enabled AS rule_enabled
        FROM notification_outbox o JOIN notification_types t ON t.type=o.type
        LEFT JOIN org_notification_rules r ON r.org_id=o.org_id AND r.type=o.type
        WHERE o.processed_at IS NULL AND o.dead_at IS NULL AND o.next_attempt_at<=now()
          AND (%s::uuid IS NULL OR o.org_id=%s)
        ORDER BY o.next_attempt_at, o.id LIMIT %s
        FOR UPDATE OF o SKIP LOCKED
        """, (org_id, org_id, limit)).fetchall()
    told = failed = dead = 0
    for event in events:
        try:
            with conn.transaction():
                told += deliver(conn, event)
        except Exception as exc:  # one bad row must not block the rest of the queue
            log.exception("notification outbox row %s failed", event["id"])
            attempts = event["attempts"] + 1
            gives_up = attempts >= max_attempts
            conn.execute("""
                UPDATE notification_outbox SET attempts=%s, last_error=%s,
                    dead_at=CASE WHEN %s THEN now() END,
                    next_attempt_at=now() + make_interval(secs => LEAST(%s::float8 * power(2::float8, %s::float8), %s::float8))
                WHERE id=%s
                """, (attempts, type(exc).__name__, gives_up, backoff, attempts - 1, backoff_max, event["id"]))
            failed += 1
            dead += gives_up
            continue
        conn.execute("UPDATE notification_outbox SET processed_at=now() WHERE id=%s", (event["id"],))
    return {"processed": len(events) - failed, "notified": told, "failed": failed, "dead": dead}

def unread_count(conn, uid, org_id):
    return conn.execute("""
        SELECT count(*) AS n FROM notifications WHERE recipient_user_id=%s AND org_id=%s AND read_at IS NULL
        """, (uid, org_id)).fetchone()["n"]


@router.get("/notifications")
def list_notifications(org_id: UUID, ctx: Context, unread: bool = False, limit: int = Query(30, ge=1, le=100),
                       offset: int = Query(0, ge=0)):
    conn, uid = ctx
    membership(conn, uid, org_id)
    rows = conn.execute(f"""
        SELECT {FIELDS} FROM notifications WHERE recipient_user_id=%s AND org_id=%s AND (NOT %s OR read_at IS NULL)
        ORDER BY created_at DESC, id LIMIT %s OFFSET %s
        """, (uid, org_id, unread, limit + 1, offset)).fetchall()
    return {"notifications": rows[:limit], "unread_count": unread_count(conn, uid, org_id),
            "next_offset": offset + limit if len(rows) > limit else None}


@router.get("/notifications/unread-count")
def notification_count(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    return {"unread_count": unread_count(conn, uid, org_id)}


@router.post("/notifications/read-all")
def read_all(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    changed = conn.execute("""
        UPDATE notifications SET read_at=now() WHERE recipient_user_id=%s AND org_id=%s AND read_at IS NULL
        """, (uid, org_id)).rowcount
    return {"marked": changed, "unread_count": 0}


class ReadState(BaseModel):
    model_config = ConfigDict(extra="forbid")
    read: bool = True


@router.post("/notifications/{notification_id}/read")
def mark_read(org_id: UUID, notification_id: UUID, ctx: Context, data: ReadState | None = None):
    conn, uid = ctx
    membership(conn, uid, org_id)
    state = data.read if data else True
    row = conn.execute(f"""
        UPDATE notifications SET read_at=CASE WHEN %s THEN COALESCE(read_at,now()) ELSE NULL END
        WHERE id=%s AND recipient_user_id=%s AND org_id=%s RETURNING {FIELDS}
        """, (state, notification_id, uid, org_id)).fetchone()
    if row is None:
        raise missing()
    return {"notification": row, "unread_count": unread_count(conn, uid, org_id)}


# ------------------------------------------------------------------------------- creator-side bell
creator_router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator notifications"])
# A person's own rows only. Message notifications carry no creator, so only the creator themselves sees those here.
MINE = """recipient_user_id=%s AND org_id IS NULL
          AND (creator_id=%s OR (creator_id IS NULL AND EXISTS
               (SELECT 1 FROM creators c WHERE c.id=%s AND c.owner_user_id=%s)))"""


def creator_scope(conn, uid, creator_id):
    """The creator or one of their active managers; anyone else learns nothing. Returns the MINE parameters."""
    owner = conn.execute("SELECT 1 FROM creators WHERE id=%s AND owner_user_id=%s", (creator_id, uid)).fetchone()
    if not owner and not is_creator_manager(conn, uid, creator_id):
        raise missing()
    return (uid, creator_id, creator_id, uid)


def creator_unread(conn, mine):
    return conn.execute(f"SELECT count(*) AS n FROM notifications WHERE {MINE} AND read_at IS NULL",
                        mine).fetchone()["n"]


@creator_router.get("/notifications")
def list_creator_notifications(creator_id: UUID, ctx: Context, unread: bool = False,
                               limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    mine = creator_scope(conn, uid, creator_id)
    rows = conn.execute(f"""
        SELECT {FIELDS} FROM notifications WHERE {MINE} AND (NOT %s OR read_at IS NULL)
        ORDER BY created_at DESC, id LIMIT %s OFFSET %s
        """, (*mine, unread, limit + 1, offset)).fetchall()
    return {"notifications": rows[:limit], "unread_count": creator_unread(conn, mine),
            "next_offset": offset + limit if len(rows) > limit else None}


@creator_router.get("/notifications/unread-count")
def creator_notification_count(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    return {"unread_count": creator_unread(conn, creator_scope(conn, uid, creator_id))}


@creator_router.post("/notifications/read-all")
def creator_read_all(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    mine = creator_scope(conn, uid, creator_id)
    changed = conn.execute(f"UPDATE notifications SET read_at=now() WHERE {MINE} AND read_at IS NULL", mine).rowcount
    return {"marked": changed, "unread_count": 0}


@creator_router.post("/notifications/{notification_id}/read")
def creator_mark_read(creator_id: UUID, notification_id: UUID, ctx: Context, data: ReadState | None = None):
    conn, uid = ctx
    mine = creator_scope(conn, uid, creator_id)
    state = data.read if data else True
    row = conn.execute(f"""
        UPDATE notifications SET read_at=CASE WHEN %s THEN COALESCE(read_at,now()) ELSE NULL END
        WHERE id=%s AND {MINE} RETURNING {FIELDS}
        """, (state, notification_id, *mine)).fetchone()
    if row is None:
        raise missing()
    return {"notification": row, "unread_count": creator_unread(conn, mine)}


# Target for the Cloudflare cron Worker: delivers events nobody has opened the app for.
cron_router = APIRouter(tags=["jobs"])


@cron_router.post("/internal/jobs/dispatch-notifications")
def cron_dispatch(x_cron_secret: str = Header(default="")):
    from main import check_cron_secret
    from modules.messaging.repository import connection
    check_cron_secret(x_cron_secret)
    with connection() as conn:
        return {"status": "ok", **dispatch(conn)}
