"""Events, company side: edit, capacity, invite list, attendance and attaching a paid deal.

Sub-permissions: org.events.draft.edit, org.events.invitees.edit, org.events.attendance.mark and
org.events.deal.attach (modules/rbac/keys.py). Invitations reuse the outreach flow, so claims and the
manager contact lock keep working.
"""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, Field, model_validator

from modules.rbac import keys as k

from . import outreach
from .access import Context, conflict, missing, org_grant, require_org
from .campaigns import MAX_EVENT_LENGTH, REGISTRATIONS, EventDeliverable, campaign_grant, load_event, read_event, write_event_children
from .common import audit, membership
from .dates import changed_not_past, not_past
from .contract_access import can_view_confidential_contract
from .schemas import Input, Name, Note, Platform, ShortText

router = APIRouter(prefix="/api/v1", tags=["event extras"])
LIVE = ("published", "full", "live", "ended")


class EventPatch(Input):
    title: Name | None = None
    description: Note | None = None
    venue_name: ShortText | None = None
    city: Name | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    capacity: int | None = Field(None, ge=1, le=100000)
    requires_approval: bool | None = None
    is_paid: bool | None = None
    platforms: list[Platform] | None = Field(None, max_length=12)
    venue_address: ShortText | None = None
    online_url: Annotated[str, Field(pattern=r"^https://[^\s\x00]+$", max_length=500)] | None = None
    verified_creators_only: bool | None = None
    min_followers: int | None = Field(None, ge=0)
    genres: list[Name] | None = Field(None, max_length=20)
    deliverables: list[EventDeliverable] | None = Field(None, max_length=20)

    @model_validator(mode="after")
    def not_empty(self):
        if not self.model_fields_set:
            raise ValueError("Nothing to change")
        return self


class InviteeIn(Input):
    creator_id: UUID
    message: Note | None = None


class AttendanceIn(Input):
    status: Literal["attended", "no_show"]


class DealIn(Input):
    deal_id: UUID


def visible_event(conn, uid, org_id, event_id, *, lock=False):
    event = load_event(conn, org_id, event_id, lock=lock)
    if not campaign_grant(conn, uid, org_id, "events", event["branch_id"], event["owner_member_id"]):
        raise missing()
    return event


def confirmed(conn, event_id):
    return conn.execute("""
        SELECT count(*) AS n FROM event_registrations WHERE event_id=%s AND status IN ('confirmed','attended')
        """, (event_id,)).fetchone()["n"]


@router.get("/organizations/{org_id}/events/{event_id}")
def event_detail(org_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    event = visible_event(conn, uid, org_id, event_id)
    row = read_event(conn, event_id)
    row["invitees"] = invitees_of(conn, event_id)
    row["deals"] = deals_of(conn, uid, event_id)
    row["can"] = {name: bool(org_grant(conn, uid, org_id, key, branch=event["branch_id"],
                                       owners=(event["owner_member_id"],)))
                  for name, key in (("edit", k.ORG_EVENTS_DRAFT_EDIT), ("invite", k.ORG_EVENTS_INVITEES_EDIT),
                                    ("attendance", k.ORG_EVENTS_ATTENDANCE_MARK), ("attach_deal", k.ORG_EVENTS_DEAL_ATTACH),
                                    ("cancel", k.ORG_EVENTS_EVENT_CANCEL), ("decide", k.ORG_EVENTS_WALKINS_DECIDE))}
    return row


@router.patch("/organizations/{org_id}/events/{event_id}")
def edit_event(org_id: UUID, event_id: UUID, data: EventPatch, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    require_org(conn, uid, org_id, k.ORG_EVENTS_DRAFT_EDIT, branch=event["branch_id"], owners=(event["owner_member_id"],))
    if event["status"] in ("cancelled", "ended", "reviewed", "live"):
        raise conflict("This event can no longer be edited")
    changes = data.model_dump(exclude_unset=True)
    platforms = changes.pop("platforms", None)
    genres = changes.pop("genres", None)
    changes.pop("deliverables", None)
    pending = event["approval_request_id"] and conn.execute(
        "SELECT 1 FROM approval_requests WHERE id=%s AND status='pending'", (event["approval_request_id"],)).fetchone()
    if event["status"] == "draft" and pending:
        raise conflict("This draft is waiting for approval")
    if event["status"] != "draft":
        # Once guests can see it, the time, the mode and the paid flag are fixed. Capacity and details can change.
        locked = {"starts_at", "ends_at", "is_paid", "requires_approval", "verified_creators_only", "min_followers"} & changes.keys()
        if locked:
            raise conflict("A published event keeps its time, approval rule, paid flag and who may join")
    changed_not_past(changes.get("starts_at"), event["starts_at"], "The event cannot start in the past.") if "starts_at" in changes else None
    changed_not_past(changes.get("ends_at"), event["ends_at"], "The event cannot end in the past.") if "ends_at" in changes else None
    if data.deliverables is not None:
        stored = {r["due_at"] for r in conn.execute("SELECT due_at FROM event_deliverables WHERE event_id=%s", (event_id,)).fetchall()}
        for item in data.deliverables:
            if item.due_at not in stored:
                not_past(item.due_at, "A deliverable due date cannot be in the past.")
    starts = changes.get("starts_at", event["starts_at"])
    ends = changes.get("ends_at", event["ends_at"])
    if ends <= starts:
        raise conflict("The event must end after it starts")
    if ends - starts > MAX_EVENT_LENGTH:
        raise conflict(f"An event can last at most {MAX_EVENT_LENGTH.days} days")
    if data.deliverables is not None and any(d.due_at and d.due_at < starts for d in data.deliverables):
        raise conflict("A deliverable cannot be due before the event starts")
    if event["mode"] == "invite_only" and changes.get("requires_approval"):
        raise conflict("Host approval applies to walk-in events only")
    capacity = changes.get("capacity", event["capacity"])
    if capacity < confirmed(conn, event_id):
        raise conflict("Capacity cannot be lower than the guests already confirmed")
    if changes:
        assignments = ",".join(f"{column}=%s" for column in changes)
        conn.execute(f"UPDATE events SET {assignments} WHERE id=%s", (*changes.values(), event_id))  # noqa: S608 - keys come from the model
    write_event_children(conn, event_id, platforms, genres, data.deliverables)
    if event["status"] in ("published", "full"):
        full = confirmed(conn, event_id) >= capacity
        conn.execute("UPDATE events SET status=%s WHERE id=%s", ("full" if full else "published", event_id))
    audit(conn, uid, "event.edited", "event", event_id, org_id=org_id, metadata={"fields": sorted(changes)})
    return read_event(conn, event_id)


# ---------------------------------------------------------------- invite list
def invitees_of(conn, event_id):
    return conn.execute("""
        SELECT i.id,i.creator_id,c.display_name AS creator_name,c.handle,i.status::text AS status,i.sent_at,
               i.expires_at,i.responded_at
        FROM invitations i JOIN creators c ON c.id=i.creator_id WHERE i.event_id=%s ORDER BY i.created_at,i.id
        """, (event_id,)).fetchall()


@router.get("/organizations/{org_id}/events/{event_id}/invitees")
def list_invitees(org_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    event = visible_event(conn, uid, org_id, event_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_INVITEES_EDIT, branch=event["branch_id"],
                owners=(event["owner_member_id"],))
    return {"invitees": invitees_of(conn, event_id)}


@router.post("/organizations/{org_id}/events/{event_id}/invitees", status_code=201)
def add_invitee(org_id: UUID, event_id: UUID, data: InviteeIn, ctx: Context):
    conn, uid = ctx
    event = visible_event(conn, uid, org_id, event_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_INVITEES_EDIT, branch=event["branch_id"],
                owners=(event["owner_member_id"],))
    if event["status"] not in ("published", "full"):
        raise conflict("Publish the event before inviting creators")
    # The outreach flow claims the creator, checks the manager contact lock and writes the invitation.
    return outreach.invite(org_id, outreach.Invitation(creator_id=data.creator_id, target="event",
                                                       campaign_id=event_id, message=data.message), ctx)


@router.delete("/organizations/{org_id}/events/{event_id}/invitees/{invitation_id}")
def remove_invitee(org_id: UUID, event_id: UUID, invitation_id: UUID, ctx: Context):
    conn, uid = ctx
    event = visible_event(conn, uid, org_id, event_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_INVITEES_EDIT, branch=event["branch_id"],
                owners=(event["owner_member_id"],))
    if not conn.execute("SELECT 1 FROM invitations WHERE id=%s AND event_id=%s AND org_id=%s",
                        (invitation_id, event_id, org_id)).fetchone():
        raise missing()
    return outreach.withdraw(org_id, invitation_id, ctx)


# ---------------------------------------------------------------- attendance
@router.get("/organizations/{org_id}/events/{event_id}/attendance")
def attendance(org_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    event = visible_event(conn, uid, org_id, event_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_ATTENDANCE_MARK, branch=event["branch_id"],
                owners=(event["owner_member_id"],))
    rows = conn.execute(REGISTRATIONS + """
        WHERE r.event_id=%s AND r.status IN ('confirmed','attended','no_show') ORDER BY c.display_name,r.id
        """, (event_id,)).fetchall()
    return {"capacity": event["capacity"], "registrations": rows}


@router.post("/organizations/{org_id}/events/{event_id}/registrations/{registration_id}/attendance")
def mark_attendance(org_id: UUID, event_id: UUID, registration_id: UUID, data: AttendanceIn, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    require_org(conn, uid, org_id, k.ORG_EVENTS_ATTENDANCE_MARK, branch=event["branch_id"],
                owners=(event["owner_member_id"],))
    registration = conn.execute("SELECT * FROM event_registrations WHERE id=%s AND event_id=%s FOR UPDATE",
                                (registration_id, event_id)).fetchone()
    if registration is None:
        raise missing()
    if event["status"] not in LIVE or conn.execute("SELECT %s>now() AS early", (event["starts_at"],)).fetchone()["early"]:
        raise conflict("Attendance can be marked once the event has started")
    if registration["status"] not in ("confirmed", "attended", "no_show"):
        raise conflict("Only confirmed guests can be marked")
    conn.execute("""
        UPDATE event_registrations SET status=%s,checked_in_at=CASE WHEN %s='attended' THEN COALESCE(checked_in_at,now()) END
        WHERE id=%s
        """, (data.status, data.status, registration_id))
    audit(conn, uid, f"registration.{data.status}", "event_registration", registration_id, org_id=org_id)
    return conn.execute(REGISTRATIONS + " WHERE r.id=%s", (registration_id,)).fetchone()


# ---------------------------------------------------------------- paid deals
def deals_of(conn, uid, event_id):
    rows = conn.execute("""
        SELECT d.id,d.deal_number,d.title,d.status::text AS status,d.total_amount,d.currency,d.creator_id,
               c.display_name AS creator_name,ed.attached_at
        FROM event_deals ed JOIN deals d ON d.id=ed.deal_id JOIN creators c ON c.id=d.creator_id
        WHERE ed.event_id=%s ORDER BY ed.attached_at,d.id
        """, (event_id,)).fetchall()
    for row in rows:  # a confidential contract's amount is not shown to people without access
        if not can_view_confidential_contract(conn, uid, row):
            row.pop("total_amount")
            row["contract_restricted"] = True
    return rows


@router.get("/organizations/{org_id}/events/{event_id}/deal-candidates")
def deal_candidates(org_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    event = visible_event(conn, uid, org_id, event_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_DEAL_ATTACH, branch=event["branch_id"], owners=(event["owner_member_id"],))
    rows = conn.execute("""
        SELECT d.id,d.deal_number,d.title,d.status::text AS status,d.currency,d.branch_id,d.owner_member_id,
               d.creator_id,c.display_name AS creator_name
        FROM deals d JOIN creators c ON c.id=d.creator_id
        WHERE d.org_id=%s AND d.status<>'cancelled' AND NOT EXISTS (SELECT 1 FROM event_deals x WHERE x.deal_id=d.id)
          AND EXISTS (SELECT 1 FROM event_registrations r WHERE r.event_id=%s AND r.creator_id=d.creator_id
                      AND r.status IN ('confirmed','attended'))
        ORDER BY d.created_at DESC,d.id
        """, (org_id, event_id)).fetchall()
    return {"deals": [{key: value for key, value in r.items() if key not in ("branch_id", "owner_member_id")}
                      for r in rows if org_grant(conn, uid, org_id, k.ORG_EVENTS_DEAL_ATTACH, branch=r["branch_id"],
                                                 owners=(r["owner_member_id"],))]}


@router.post("/organizations/{org_id}/events/{event_id}/deals", status_code=201)
def attach_deal(org_id: UUID, event_id: UUID, data: DealIn, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_DEAL_ATTACH, branch=event["branch_id"], owners=(event["owner_member_id"],))
    if not event["is_paid"]:
        raise conflict("Only a paid event can have deals attached")
    deal = conn.execute("SELECT id,creator_id,branch_id,owner_member_id,status::text AS status FROM deals "
                        "WHERE id=%s AND org_id=%s FOR UPDATE", (data.deal_id, org_id)).fetchone()
    if deal is None or not org_grant(conn, uid, org_id, k.ORG_EVENTS_DEAL_ATTACH, branch=deal["branch_id"],
                                     owners=(deal["owner_member_id"],)):
        raise missing()
    if deal["status"] == "cancelled":
        raise conflict("A cancelled deal cannot be attached")
    if not conn.execute("""
            SELECT 1 FROM event_registrations WHERE event_id=%s AND creator_id=%s AND status IN ('confirmed','attended')
            """, (event_id, deal["creator_id"])).fetchone():
        raise conflict("The creator is not a confirmed guest of this event")
    if conn.execute("SELECT 1 FROM event_deals WHERE deal_id=%s", (data.deal_id,)).fetchone():
        raise conflict("This deal is already attached to an event")
    conn.execute("INSERT INTO event_deals(deal_id,event_id,attached_by_member_id) VALUES (%s,%s,%s)",
                 (data.deal_id, event_id, member["id"]))
    audit(conn, uid, "event.deal_attached", "event", event_id, org_id=org_id, deal_id=data.deal_id)
    return {"deals": deals_of(conn, uid, event_id)}


@router.delete("/organizations/{org_id}/events/{event_id}/deals/{deal_id}")
def detach_deal(org_id: UUID, event_id: UUID, deal_id: UUID, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    require_org(conn, uid, org_id, k.ORG_EVENTS_DEAL_ATTACH, branch=event["branch_id"], owners=(event["owner_member_id"],))
    if not conn.execute("DELETE FROM event_deals WHERE deal_id=%s AND event_id=%s RETURNING 1", (deal_id, event_id)).fetchone():
        raise missing()
    audit(conn, uid, "event.deal_detached", "event", event_id, org_id=org_id, deal_id=deal_id)
    return {"deals": deals_of(conn, uid, event_id)}

