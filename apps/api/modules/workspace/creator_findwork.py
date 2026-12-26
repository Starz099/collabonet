"""Find Work, creator side: saved briefs and events, leaving an event, the event waitlist, hidden brands and
"not interested" briefs.

Saving a brief or an event, hiding a brand and dismissing a brief are notes to self (creator.findwork.briefs.save).
Leaving an event and joining a waitlist are binding (creator.findwork.events.leave / .join): a manager with Ask me
first on waits for the creator. Joining, applying and withdrawing live in campaigns.py.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter

from modules.notify import member_users, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, require_creator
from .common import audit, engage_relationship, open_brand_thread
from .creator_profile import limit

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator find work"])
SAVED = """
SELECT b.id AS brief_id,b.title,b.status::text AS status,b.deadline,b.budget_amount,b.currency,o.name AS organization_name,
    s.created_at AS saved_at
FROM creator_saved_briefs s JOIN briefs b ON b.id=s.brief_id JOIN organizations o ON o.id=b.org_id"""
SAVED_EVENTS = """
SELECT e.id AS event_id,e.title,e.status::text AS status,e.starts_at,e.city,o.name AS organization_name,s.created_at AS saved_at
FROM creator_saved_events s JOIN events e ON e.id=s.event_id JOIN organizations o ON o.id=e.org_id"""


def findwork_limit(conn, key):
    return conn.execute("SELECT int_value FROM module_limits WHERE key=%s", (key,)).fetchone()["int_value"]


@router.get("/saved-briefs")
def saved_briefs(creator_id: UUID, ctx: Context, include: Literal["cards"] | None = None):
    """Saved briefs, newest first. `include=cards` adds the Find Work cards of the briefs and of saved events."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    rows = conn.execute(SAVED + " WHERE s.creator_id=%s ORDER BY s.created_at DESC,b.id", (creator_id,)).fetchall()
    out = {"briefs": rows}
    if include == "cards":
        from . import findwork_search as fw
        me = fw.me_of(conn, uid, creator_id)
        out["items"] = fw.brief_cards(conn, me, fw.rows_for(conn, me, "briefs", [r["brief_id"] for r in rows]))
        events = conn.execute(SAVED_EVENTS + " WHERE s.creator_id=%s ORDER BY s.created_at DESC,e.id", (creator_id,)).fetchall()
        out["events"] = fw.event_cards(conn, me, fw.rows_for(conn, me, "events", [r["event_id"] for r in events])) \
            if me.can.get("events") else []
    return out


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


# ---------------------------------------------------------------- saved events
@router.get("/saved-events")
def saved_events(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_VIEW)
    return {"events": conn.execute(SAVED_EVENTS + " WHERE s.creator_id=%s ORDER BY s.created_at DESC,e.id",
                                   (creator_id,)).fetchall()}


@router.put("/saved-events/{event_id}")
def save_event(creator_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_VIEW)
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
    event = conn.execute("""
        SELECT e.status::text AS status,e.mode::text AS mode FROM events e
        JOIN organizations o ON o.id=e.org_id AND o.status='active' WHERE e.id=%s""", (event_id,)).fetchone()
    if event is None or event["mode"] != "walk_in":
        raise missing()
    if not conn.execute("SELECT 1 FROM creator_saved_events WHERE creator_id=%s AND event_id=%s", (creator_id, event_id)).fetchone():
        if event["status"] not in ("published", "full"):
            raise conflict("Only an upcoming event can be saved")
        cap = findwork_limit(conn, "findwork_saved_events")
        if conn.execute("SELECT count(*) AS n FROM creator_saved_events WHERE creator_id=%s", (creator_id,)).fetchone()["n"] >= cap:
            raise conflict(f"You can save up to {cap} events. Remove some first.")
        conn.execute("""INSERT INTO creator_saved_events(creator_id,event_id,saved_by_user_id,saved_via_manager_id)
                        VALUES (%s,%s,%s,%s)""", (creator_id, event_id, uid, actor["manager_id"]))
        audit(conn, uid, "event.saved", "event", event_id, creator_id=creator_id, manager_id=actor["manager_id"])
    return conn.execute(SAVED_EVENTS + " WHERE s.creator_id=%s AND s.event_id=%s", (creator_id, event_id)).fetchone()


@router.delete("/saved-events/{event_id}")
def unsave_event(creator_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    if conn.execute("DELETE FROM creator_saved_events WHERE creator_id=%s AND event_id=%s", (creator_id, event_id)).rowcount:
        audit(conn, uid, "event.unsaved", "event", event_id, creator_id=creator_id, manager_id=actor["manager_id"])
    return {"event_id": event_id, "saved": False}


# ---------------------------------------------------------------- hidden brands, not interested
@router.get("/findwork/hidden-brands")
def hidden_brands(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    return {"brands": conn.execute("""
        SELECT h.org_id,o.name,h.created_at FROM creator_hidden_brands h JOIN organizations o ON o.id=h.org_id
        WHERE h.creator_id=%s ORDER BY o.name""", (creator_id,)).fetchall()}


@router.put("/findwork/hidden-brands/{org_id}")
def hide_brand(creator_id: UUID, org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    if not conn.execute("SELECT 1 FROM organizations WHERE id=%s AND status='active'", (org_id,)).fetchone():
        raise missing()
    cap = findwork_limit(conn, "findwork_hidden_brands")
    if conn.execute("SELECT count(*) AS n FROM creator_hidden_brands WHERE creator_id=%s", (creator_id,)).fetchone()["n"] >= cap:
        raise conflict(f"You can hide up to {cap} brands")
    conn.execute("INSERT INTO creator_hidden_brands(creator_id,org_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (creator_id, org_id))
    return {"org_id": org_id, "hidden": True}


@router.delete("/findwork/hidden-brands/{org_id}")
def unhide_brand(creator_id: UUID, org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    conn.execute("DELETE FROM creator_hidden_brands WHERE creator_id=%s AND org_id=%s", (creator_id, org_id))
    return {"org_id": org_id, "hidden": False}


@router.put("/findwork/dismissed/{brief_id}")
def dismiss_brief(creator_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    if not conn.execute("SELECT 1 FROM briefs WHERE id=%s", (brief_id,)).fetchone():
        raise missing()
    conn.execute("INSERT INTO creator_dismissed_briefs(creator_id,brief_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                 (creator_id, brief_id))
    return {"brief_id": brief_id, "dismissed": True}


@router.delete("/findwork/dismissed/{brief_id}")
def undismiss_brief(creator_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_SAVE)
    conn.execute("DELETE FROM creator_dismissed_briefs WHERE creator_id=%s AND brief_id=%s", (creator_id, brief_id))
    return {"brief_id": brief_id, "dismissed": False}


# ---------------------------------------------------------------- waitlist, leaving
@router.post("/events/{event_id}/waitlist", status_code=201)
def join_waitlist(creator_id: UUID, event_id: UUID, ctx: Context):
    """A full walk-in event takes a waitlist. The earliest waitlisted creator moves up when a guest leaves."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_JOIN)
    event = conn.execute("""
        SELECT e.* FROM events e JOIN organizations o ON o.id=e.org_id AND o.status='active'
        WHERE e.id=%s FOR UPDATE OF e""", (event_id,)).fetchone()
    if event is None or event["mode"] != "walk_in":
        raise missing()
    if event["status"] not in ("published", "full") or event["starts_at"] <= conn.execute("SELECT now() AS t").fetchone()["t"]:
        raise conflict("This event is not taking a waitlist")
    taken = conn.execute("SELECT count(*) AS n FROM event_registrations WHERE event_id=%s AND status IN ('confirmed','attended')",
                         (event_id,)).fetchone()["n"]
    if event["status"] == "published" and taken < event["capacity"]:
        raise conflict("There are spots left. Join the event instead.")
    if conn.execute("""SELECT 1 FROM event_registrations WHERE event_id=%s AND creator_id=%s
                       AND status IN ('pending_approval','confirmed','attended','waitlisted')""", (event_id, creator_id)).fetchone():
        raise conflict("You already joined this event or its waitlist")
    verified = conn.execute("SELECT verification_status='verified' AS ok FROM creators WHERE id=%s", (creator_id,)).fetchone()["ok"]
    if event["verified_creators_only"] and not verified:
        raise conflict("This event is for verified creators. Finish verification first.")
    if event["min_followers"] is not None and conn.execute(
            "SELECT COALESCE(max(follower_count),0) AS n FROM creator_platforms WHERE creator_id=%s",
            (creator_id,)).fetchone()["n"] < event["min_followers"]:
        raise conflict(f"This event needs at least {event['min_followers']:,} followers on one platform")
    registration = conn.execute("""
        INSERT INTO event_registrations(org_id,event_id,creator_id,status,joined_by_user_id,joined_via_manager_id)
        VALUES (%s,%s,%s,'waitlisted',%s,%s) RETURNING id""",
        (event["org_id"], event_id, creator_id, uid, actor["manager_id"])).fetchone()["id"]
    position = conn.execute("SELECT count(*) AS n FROM event_registrations WHERE event_id=%s AND status='waitlisted'",
                            (event_id,)).fetchone()["n"]
    audit(conn, uid, "event.waitlisted", "event_registration", registration, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return {"id": registration, "event_id": event_id, "status": "waitlisted", "position": position}


def promote_waitlist(conn, uid, event_id):
    """Move the earliest waitlisted creator up into a free spot: confirmed, or waiting for the host when the event
    needs approval. Returns the promoted registration id, or None."""
    event = conn.execute("SELECT * FROM events WHERE id=%s FOR UPDATE", (event_id,)).fetchone()
    taken = conn.execute("SELECT count(*) AS n FROM event_registrations WHERE event_id=%s AND status IN ('confirmed','attended')",
                         (event_id,)).fetchone()["n"]
    if event["status"] != "published" or taken >= event["capacity"]:
        return None
    nxt = conn.execute("""SELECT r.id,r.creator_id,c.owner_user_id FROM event_registrations r JOIN creators c ON c.id=r.creator_id
                          WHERE r.event_id=%s AND r.status='waitlisted' ORDER BY r.requested_at,r.id LIMIT 1 FOR UPDATE OF r""",
                       (event_id,)).fetchone()
    if nxt is None:
        return None
    status = "pending_approval" if event["requires_approval"] else "confirmed"
    conn.execute("UPDATE event_registrations SET status=%s,updated_at=now() WHERE id=%s", (status, nxt["id"]))
    if status == "confirmed":
        claim = engage_relationship(conn, event["org_id"], nxt["creator_id"], event["owner_member_id"],
                                    event["branch_id"], event_id=event_id)
        if not claim or claim.get("granted"):
            open_brand_thread(conn, event["org_id"], nxt["creator_id"], "event_registration", nxt["id"],
                              event["owner_member_id"], event["branch_id"])
        else:
            status = "pending_approval"
            conn.execute("UPDATE event_registrations SET status='pending_approval',updated_at=now() WHERE id=%s",
                         (nxt["id"],))
    notify(conn, [nxt["owner_user_id"]], "registration.promoted",
           "A spot opened up" if status == "confirmed" else "You moved off the waitlist",
           body=f"{event['title']}: " + ("your spot is confirmed." if status == "confirmed" else "the host will confirm your spot."),
           creator_id=nxt["creator_id"], entity_type="event_registration", entity_id=nxt["id"],
           deep_link=f"/creator/find-work/events/{event_id}")
    audit(conn, uid, "registration.promoted", "event_registration", nxt["id"], creator_id=nxt["creator_id"])
    return nxt["id"]


@router.post("/events/{event_id}/leave")
def leave_event(creator_id: UUID, event_id: UUID, ctx: Context):
    """Cancel the creator's registration or waitlist place. A freed spot goes to the waitlist first (a trigger reopens
    a full event)."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_LEAVE)
    registration = conn.execute("""
        SELECT r.id,r.status::text AS status,e.title,e.org_id,e.owner_member_id,e.starts_at,e.status::text AS event_status
        FROM event_registrations r JOIN events e ON e.id=r.event_id
        WHERE r.event_id=%s AND r.creator_id=%s AND r.status IN ('pending_approval','confirmed','waitlisted')
        FOR UPDATE OF r""", (event_id, creator_id)).fetchone()
    if registration is None:
        raise missing()
    if registration["event_status"] not in ("published", "full") or registration["starts_at"] <= conn.execute(
            "SELECT now() AS t").fetchone()["t"]:
        raise conflict("This event has already started or closed, so the registration cannot be cancelled")
    conn.execute("UPDATE event_registrations SET status='cancelled',cancelled_at=now(),updated_at=now() WHERE id=%s",
                 (registration["id"],))
    name = conn.execute("SELECT display_name FROM creators WHERE id=%s", (creator_id,)).fetchone()["display_name"]
    if registration["status"] != "waitlisted":
        notify(conn, member_users(conn, [registration["owner_member_id"]]), "registration.cancelled", "Creator left an event",
               body=f"{name} cancelled their spot at {registration['title']}.", org_id=registration["org_id"],
               entity_type="event_registration", entity_id=registration["id"])
    audit(conn, uid, "event.left", "event_registration", registration["id"], creator_id=creator_id,
          manager_id=actor["manager_id"])
    promoted = promote_waitlist(conn, uid, event_id) if registration["status"] == "confirmed" else None
    return {"id": registration["id"], "event_id": event_id, "status": "cancelled", "promoted": promoted}
