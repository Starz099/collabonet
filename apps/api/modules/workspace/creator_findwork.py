"""Find Work, creator side: saved briefs and leaving an event.

Saving a brief is a note to self (creator.findwork.briefs.save). Leaving an event is binding
(creator.findwork.events.leave): a manager with Ask me first on waits for the creator.
Joining, applying and withdrawing live in campaigns.py.
"""
from uuid import UUID

from fastapi import APIRouter

from modules.notify import member_users, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, require_creator
from .common import audit
from .creator_profile import limit

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator find work"])
SAVED = """
SELECT b.id AS brief_id,b.title,b.status::text AS status,b.deadline,b.budget_amount,b.currency,o.name AS organization_name,
    s.created_at AS saved_at
FROM creator_saved_briefs s JOIN briefs b ON b.id=s.brief_id JOIN organizations o ON o.id=b.org_id"""


@router.get("/saved-briefs")
def saved_briefs(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    return {"briefs": conn.execute(SAVED + " WHERE s.creator_id=%s ORDER BY s.created_at DESC,b.id", (creator_id,)).fetchall()}


@router.put("/saved-briefs/{brief_id}")
def save_brief(creator_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
    brief = conn.execute("""
        SELECT b.status::text AS status FROM briefs b JOIN organizations o ON o.id=b.org_id AND o.status='active'
        WHERE b.id=%s""", (brief_id,)).fetchone()
    if brief is None:
        raise missing()
    if conn.execute("SELECT 1 FROM creator_saved_briefs WHERE creator_id=%s AND brief_id=%s", (creator_id, brief_id)).fetchone() is None:
        if brief["status"] != "open":
            raise conflict("Only an open brief can be saved")
        count = conn.execute("SELECT count(*) AS n FROM creator_saved_briefs WHERE creator_id=%s", (creator_id,)).fetchone()["n"]
        if count >= limit(conn, "max_saved_briefs"):
            raise conflict(f"You can save up to {limit(conn, 'max_saved_briefs')} briefs. Remove some first.")
        conn.execute("""
            INSERT INTO creator_saved_briefs(creator_id,brief_id,saved_by_user_id,saved_via_manager_id)
            VALUES (%s,%s,%s,%s)""", (creator_id, brief_id, uid, actor["manager_id"]))
        audit(conn, uid, "brief.saved", "brief", brief_id, creator_id=creator_id, manager_id=actor["manager_id"])
    return conn.execute(SAVED + " WHERE s.creator_id=%s AND s.brief_id=%s", (creator_id, brief_id)).fetchone()


@router.delete("/saved-briefs/{brief_id}")
def unsave_brief(creator_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    removed = conn.execute("DELETE FROM creator_saved_briefs WHERE creator_id=%s AND brief_id=%s",
                           (creator_id, brief_id)).rowcount
    if removed:
        audit(conn, uid, "brief.unsaved", "brief", brief_id, creator_id=creator_id, manager_id=actor["manager_id"])
    return {"brief_id": brief_id, "saved": False}


@router.post("/events/{event_id}/leave")
def leave_event(creator_id: UUID, event_id: UUID, ctx: Context):
    """Cancel the creator's registration. The spot goes back to the event (a trigger reopens a full event)."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_LEAVE)
    registration = conn.execute("""
        SELECT r.id,r.status::text AS status,e.title,e.org_id,e.owner_member_id,e.starts_at,e.status::text AS event_status
        FROM event_registrations r JOIN events e ON e.id=r.event_id
        WHERE r.event_id=%s AND r.creator_id=%s AND r.status IN ('pending_approval','confirmed')
        FOR UPDATE OF r""", (event_id, creator_id)).fetchone()
    if registration is None:
        raise missing()
    if registration["event_status"] not in ("published", "full") or registration["starts_at"] <= conn.execute(
            "SELECT now() AS t").fetchone()["t"]:
        raise conflict("This event has already started or closed, so the registration cannot be cancelled")
    conn.execute("UPDATE event_registrations SET status='cancelled',cancelled_at=now(),updated_at=now() WHERE id=%s",
                 (registration["id"],))
    name = conn.execute("SELECT display_name FROM creators WHERE id=%s", (creator_id,)).fetchone()["display_name"]
    notify(conn, member_users(conn, [registration["owner_member_id"]]), "registration.cancelled", "Creator left an event",
           body=f"{name} cancelled their spot at {registration['title']}.", org_id=registration["org_id"],
           entity_type="event_registration", entity_id=registration["id"])
    audit(conn, uid, "event.left", "event_registration", registration["id"], creator_id=creator_id,
          manager_id=actor["manager_id"])
    return {"id": registration["id"], "event_id": event_id, "status": "cancelled"}
