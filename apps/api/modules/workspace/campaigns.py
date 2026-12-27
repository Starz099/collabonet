"""Briefs, events, applications and walk-in registrations (design doc sections 10 and 11)."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import AwareDatetime, Field, model_validator

from modules.rbac import keys as k

from .approval_policy import waived
from .access import Context, conflict, missing, org_grant, require_creator, require_org
from .common import audit, engage_relationship, membership, open_brand_thread
from .dates import changed_not_past, not_past
from .schemas import Input, Name, Note, Platform, ShortText

router = APIRouter(prefix="/api/v1", tags=["briefs and events"])
Money = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
VIEW = {"briefs": k.ORG_BRIEFS_LIST_VIEW, "events": k.ORG_EVENTS_LIST_VIEW, "applications": k.ORG_BRIEFS_APPLICANTS_VIEW}
BUDGET_CAP = ("within_brief_budget_cap", "within_budget_cap")

BRIEF = """
SELECT b.id,b.org_id,o.name AS organization_name,b.branch_id,br.name AS branch,b.owner_member_id,
    u.full_name AS owner_name,b.title,b.description,b.budget_amount,b.budget_cap,b.currency,b.deadline,
    b.min_followers,b.required_creator_count,b.compensation,b.location_mode,b.location_city,b.language,
    CASE WHEN b.status='draft' AND ar.status='pending' THEN 'pending_approval' ELSE b.status::text END AS status,
    b.published_at,b.closed_at,b.created_at,b.approval_request_id,b.audience,
    ARRAY(SELECT p.platform::text FROM brief_platforms p WHERE p.brief_id=b.id ORDER BY 1) AS platforms,
    ARRAY(SELECT g.name FROM brief_genres bg JOIN genres g ON g.id=bg.genre_id WHERE bg.brief_id=b.id ORDER BY g.name) AS genres,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('position',d.position,'title',d.title,'platform',d.platform,
        'quantity',d.quantity,'due_at',d.due_at,'acceptance_criteria',d.acceptance_criteria,'format',d.format) ORDER BY d.position)
        FROM brief_deliverables d WHERE d.brief_id=b.id),'[]') AS deliverables
FROM briefs b JOIN organizations o ON o.id=b.org_id AND o.status='active'
JOIN org_members m ON m.id=b.owner_member_id JOIN users u ON u.id=m.user_id
LEFT JOIN org_branches br ON br.id=b.branch_id
LEFT JOIN approval_requests ar ON ar.id=b.approval_request_id"""

EVENT = """
SELECT e.id,e.org_id,o.name AS organization_name,e.branch_id,br.name AS branch,e.owner_member_id,
    u.full_name AS owner_name,e.mode::text AS mode,e.title,e.description,e.venue_name,e.venue_address,e.city,e.country,
    e.online_url,e.starts_at,e.ends_at,
    e.capacity,e.requires_approval,e.verified_creators_only,e.min_followers,e.is_paid,
    CASE WHEN e.status='draft' AND ar.status='pending' THEN 'pending_approval' ELSE e.status::text END AS status,
    e.published_at,e.cancelled_at,e.approval_request_id,
    ARRAY(SELECT p.platform::text FROM event_platforms p WHERE p.event_id=e.id ORDER BY 1) AS platforms,
    ARRAY(SELECT g.name FROM event_genres eg JOIN genres g ON g.id=eg.genre_id WHERE eg.event_id=e.id ORDER BY g.name) AS genres,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('position',d.position,'title',d.title,'platform',d.platform,'due_at',d.due_at,
        'format',d.format) ORDER BY d.position) FROM event_deliverables d WHERE d.event_id=e.id),'[]') AS deliverables,
    (SELECT count(*) FROM event_registrations r WHERE r.event_id=e.id AND r.status IN ('confirmed','attended')) AS confirmed_count
FROM events e JOIN organizations o ON o.id=e.org_id AND o.status='active'
JOIN org_members m ON m.id=e.owner_member_id JOIN users u ON u.id=m.user_id
LEFT JOIN org_branches br ON br.id=e.branch_id
LEFT JOIN approval_requests ar ON ar.id=e.approval_request_id"""

REGISTRATIONS = """
SELECT r.id,r.event_id,r.creator_id,c.display_name AS creator_name,c.handle,r.status::text AS status,
    CASE WHEN r.invitation_id IS NULL THEN 'walk_in' ELSE 'invite' END AS via,r.requested_at,r.confirmed_at,
    o.thread_id
FROM event_registrations r JOIN creators c ON c.id=r.creator_id
LEFT JOIN chat_thread_origins o ON o.registration_id=r.id"""

APPLICATION = """
SELECT a.id,a.org_id,o.name AS organization_name,a.brief_id,b.title AS brief_title,b.branch_id,
    b.owner_member_id,a.creator_id,c.display_name AS creator_name,c.handle,a.pitch,a.proposed_rate,a.currency,
    a.status::text AS status,a.submitted_via_manager_id,a.created_at,a.decided_at,a.withdrawn_at,a.shortlisted_at,t.thread_id,
    COALESCE((SELECT jsonb_agg(jsonb_build_object('id',pi.id,'title',pi.title,'platform',pi.platform,'url',pi.external_url)
        ORDER BY w.position) FROM application_work w JOIN creator_portfolio_items pi ON pi.id=w.portfolio_item_id
        WHERE w.application_id=a.id),'[]') AS work
FROM applications a JOIN briefs b ON b.id=a.brief_id JOIN organizations o ON o.id=a.org_id AND o.status='active'
JOIN creators c ON c.id=a.creator_id
LEFT JOIN chat_thread_origins t ON t.application_id=a.id"""


MAX_EVENT_LENGTH = timedelta(days=14)
FormatCode = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$", max_length=40)]
LanguageCode = Annotated[str, Field(pattern=r"^[a-z]{2,3}$")]


class Deliverable(Input):
    title: Name
    platform: Platform | None = None
    format: FormatCode | None = None        # a deliverable_formats code (the creator rate card vocabulary)
    quantity: int = Field(1, ge=1, le=1000)
    due_at: AwareDatetime | None = None
    acceptance_criteria: Note | None = None


class BriefInput(Input):
    title: Name
    description: Note
    budget_amount: Money
    deadline: AwareDatetime | None = None
    branch_id: UUID | None = None
    platforms: list[Platform] = Field(default_factory=list, max_length=12)
    genres: list[Name] = Field(default_factory=list, max_length=20)
    deliverables: list[Deliverable] = Field(default_factory=list, max_length=50)
    required_creator_count: int = Field(1, ge=1, le=100)
    min_followers: int | None = Field(None, ge=0)
    compensation: Literal["paid", "barter", "paid_and_barter"] = "paid"
    location_mode: Literal["remote", "onsite", "hybrid"] | None = None
    location_city: Name | None = None
    language: LanguageCode | None = None

    @model_validator(mode="after")
    def place(self):
        if self.location_city and self.location_mode not in ("onsite", "hybrid"):
            raise ValueError("A city applies to on-site or hybrid briefs only")
        if self.deadline and any(d.due_at and d.due_at > self.deadline for d in self.deliverables):
            raise ValueError("A deliverable cannot be due after the brief deadline")
        return self


class EventDeliverable(Input):
    title: Name
    platform: Platform | None = None
    format: FormatCode | None = None
    due_at: AwareDatetime | None = None


class EventInput(Input):
    title: Name
    description: Note | None = None
    mode: Literal["walk_in", "invite_only"]
    venue_name: ShortText | None = None
    city: Name | None = None
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    capacity: int = Field(ge=1, le=100000)
    requires_approval: bool = False
    is_paid: bool = False
    branch_id: UUID | None = None
    platforms: list[Platform] = Field(default_factory=list, max_length=12)
    venue_address: ShortText | None = None
    online_url: Annotated[str, Field(pattern=r"^https://[^\s\x00]+$", max_length=500)] | None = None
    verified_creators_only: bool = True
    min_followers: int | None = Field(None, ge=0)
    genres: list[Name] = Field(default_factory=list, max_length=20)
    deliverables: list[EventDeliverable] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def valid_event(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("The event must end after it starts")
        if self.ends_at - self.starts_at > MAX_EVENT_LENGTH:
            raise ValueError(f"An event can last at most {MAX_EVENT_LENGTH.days} days")
        if any(d.due_at and d.due_at < self.starts_at for d in self.deliverables):
            raise ValueError("A deliverable cannot be due before the event starts")
        if self.mode == "invite_only" and self.requires_approval:
            raise ValueError("Host approval applies to walk-in events only")
        return self


class Decision(Input):
    decision: Literal["accepted", "rejected"]
    note: Note | None = None


class RegistrationDecision(Input):
    decision: Literal["confirmed", "rejected"]


class ApplicationInput(Input):
    brief_id: UUID
    pitch: Note
    proposed_rate: Money | None = None
    portfolio_item_ids: list[UUID] = Field(default_factory=list, max_length=6)   # work from the creator's profile


# ---------------------------------------------------------------- visibility
def for_creator(row):
    """Who at the brand owns a brief or event, and its internal approval, are not part of what a creator is shown.
    Creators deal with the brand, not the staffer, so the owner's name goes too. An event's online link is shown only
    to confirmed guests (findwork_search adds it back for them)."""
    for key in ("owner_member_id", "owner_name", "approval_request_id", "budget_cap", "audience", "online_url"):
        row.pop(key, None)
    return row


def campaign_grant(conn, uid, org_id, kind, branch_id, owner_member_id):
    return org_grant(conn, uid, org_id, VIEW[kind], branch=branch_id, owners=(owner_member_id,),
                     conditions=("view_only",))


def require_campaign_collection(conn, uid, org_id, kind):
    if not org_grant(conn, uid, org_id, VIEW[kind], collection=True, conditions=("view_only",)):
        raise missing()


def branch_for(conn, uid, org_id, grant_key, requested):
    member = membership(conn, uid, org_id)
    collection = org_grant(conn, uid, org_id, grant_key, collection=True)
    if collection is None:
        raise missing()
    branch = requested or collection["role_branch_id"] or member["home_branch_id"]
    if branch and not conn.execute("SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'",
                                   (branch, org_id)).fetchone():
        raise missing()
    require_org(conn, uid, org_id, grant_key, branch=branch, owners=(member["id"],))
    return member, branch


def genre_ids(conn, names):
    ids = []
    for name in dict.fromkeys(names):
        row = conn.execute("SELECT id FROM genres WHERE slug=lower(%s) OR lower(name)=lower(%s)", (name, name)).fetchone()
        if row is None:
            raise HTTPException(422, f"Unknown genre: {name}")
        ids.append(row["id"])
    return ids


def load_brief(conn, org_id, brief_id, *, lock=False):
    row = conn.execute("SELECT * FROM briefs WHERE id=%s AND org_id=%s" + (" FOR UPDATE" if lock else ""),
                       (brief_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


def read_brief(conn, brief_id):
    return conn.execute(BRIEF + " WHERE b.id=%s", (brief_id,)).fetchone()


def load_event(conn, org_id, event_id, *, lock=False):
    row = conn.execute("SELECT * FROM events WHERE id=%s AND org_id=%s" + (" FOR UPDATE" if lock else ""),
                       (event_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


def read_event(conn, event_id, *, registrations=True):
    row = conn.execute(EVENT + " WHERE e.id=%s", (event_id,)).fetchone()
    if row and registrations:
        row["registrations"] = conn.execute(REGISTRATIONS + " WHERE r.event_id=%s ORDER BY r.requested_at,r.id",
                                            (event_id,)).fetchall()
    return row


def approval_request(conn, org_id, branch_id, kind, subject_type, subject_id, member_id, amount, currency, reason):
    existing = conn.execute("""
        SELECT id FROM approval_requests WHERE subject_type=%s AND subject_id=%s AND status='pending'
        """, (subject_type, subject_id)).fetchone()
    if existing:
        raise conflict("This request is already waiting for approval")
    required = {"brief_publish": k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE,
                "event_publish": k.ORG_APPROVALS_EVENT_PUBLISH_DECIDE}.get(kind, k.ORG_APPROVALS_QUEUE_VIEW)
    return conn.execute("""
        INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,requested_by_member_id,
            amount,currency,reason,required_permission)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, branch_id, kind, subject_type, subject_id, member_id, amount, currency, reason,
               required)).fetchone()["id"]


# ---------------------------------------------------------------- briefs (brand)
@router.get("/organizations/{org_id}/briefs")
def briefs(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_campaign_collection(conn, uid, org_id, "briefs")
    rows = conn.execute(BRIEF + " WHERE b.org_id=%s ORDER BY b.created_at DESC,b.id", (org_id,)).fetchall()
    visible = [r for r in rows if campaign_grant(conn, uid, org_id, "briefs", r["branch_id"], r["owner_member_id"])]
    for row in visible:  # amounts need org.briefs.budget.view
        if not org_grant(conn, uid, org_id, k.ORG_BRIEFS_BUDGET_VIEW, branch=row["branch_id"],
                         owners=(row["owner_member_id"],)):
            row["budget_amount"] = row["budget_cap"] = None
    return {"briefs": visible}


@router.post("/organizations/{org_id}/briefs", status_code=201)
def create_brief(org_id: UUID, data: BriefInput, ctx: Context):
    conn, uid = ctx
    check_brief_dates(data)
    member, branch = branch_for(conn, uid, org_id, k.ORG_BRIEFS_DRAFT_CREATE, data.branch_id)
    currency = conn.execute("SELECT base_currency FROM organizations WHERE id=%s", (org_id,)).fetchone()["base_currency"]
    # The drafter's approval limit is the brief's cap. Above it, publishing needs a manager's approval.
    # The owner has no limits (and nobody above them to approve), so their budget is the cap.
    owner = org_grant(conn, uid, org_id, k.ORG_BRIEFS_DRAFT_CREATE, collection=True)["owner"]
    cap = data.budget_amount if owner or member["approval_limit"] is None else member["approval_limit"]
    brief_id = conn.execute("""
        INSERT INTO briefs(org_id,branch_id,owner_member_id,title,description,budget_amount,budget_cap,currency,
            deadline,min_followers,required_creator_count,compensation,location_mode,location_city,language)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, branch, member["id"], data.title, data.description, data.budget_amount, cap, currency,
              data.deadline, data.min_followers, data.required_creator_count, data.compensation, data.location_mode,
              data.location_city, data.language)).fetchone()["id"]
    write_brief_children(conn, brief_id, data)
    audit(conn, uid, "brief.drafted", "brief", brief_id, org_id=org_id)
    return read_brief(conn, brief_id)


def check_brief_dates(data, stored_deadline=None, stored_due=()):
    changed_not_past(data.deadline, stored_deadline, "The deadline cannot be in the past.")
    for item in data.deliverables:
        if item.due_at not in stored_due:
            not_past(item.due_at, "A deliverable due date cannot be in the past.")


def check_codes(conn, formats=(), language=None):
    """Deliverable formats and the language come from their option tables."""
    known = {r["code"] for r in conn.execute("SELECT code FROM deliverable_formats")}
    bad = [f for f in formats if f and f not in known]
    if bad:
        raise HTTPException(422, f"Unknown deliverable format: {bad[0]}")
    if language and not conn.execute("SELECT 1 FROM creator_language_options WHERE code=%s AND is_active",
                                     (language,)).fetchone():
        raise HTTPException(422, f"Unknown language: {language}")


def write_brief_children(conn, brief_id, data):
    check_codes(conn, [d.format for d in data.deliverables], data.language)
    conn.execute("DELETE FROM brief_platforms WHERE brief_id=%s", (brief_id,))
    conn.execute("DELETE FROM brief_genres WHERE brief_id=%s", (brief_id,))
    conn.execute("DELETE FROM brief_deliverables WHERE brief_id=%s", (brief_id,))
    for platform in dict.fromkeys(data.platforms):
        conn.execute("INSERT INTO brief_platforms(brief_id,platform) VALUES (%s,%s)", (brief_id, platform))
    for genre in genre_ids(conn, data.genres):
        conn.execute("INSERT INTO brief_genres(brief_id,genre_id) VALUES (%s,%s)", (brief_id, genre))
    for position, item in enumerate(data.deliverables, 1):
        conn.execute("""
            INSERT INTO brief_deliverables(brief_id,position,title,platform,format,quantity,due_at,acceptance_criteria)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            """, (brief_id, position, item.title, item.platform, item.format, item.quantity, item.due_at,
                  item.acceptance_criteria))


def editable_brief(conn, uid, org_id, brief_id):
    brief = load_brief(conn, org_id, brief_id, lock=True)
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_BRIEFS_DRAFT_EDIT, branch=brief["branch_id"], owners=(brief["owner_member_id"],))
    return brief, member


@router.put("/organizations/{org_id}/briefs/{brief_id}")
def update_brief(org_id: UUID, brief_id: UUID, data: BriefInput, ctx: Context):
    conn, uid = ctx
    brief, _member = editable_brief(conn, uid, org_id, brief_id)
    if brief["status"] != "draft" or brief["approval_request_id"] and conn.execute(
            "SELECT 1 FROM approval_requests WHERE id=%s AND status='pending'", (brief["approval_request_id"],)).fetchone():
        raise conflict("Only a draft that is not waiting for approval can be edited")
    if data.branch_id and data.branch_id != brief["branch_id"]:
        raise conflict("Create a new brief to move it to another branch")
    stored_due = {r["due_at"] for r in conn.execute("SELECT due_at FROM brief_deliverables WHERE brief_id=%s", (brief_id,)).fetchall()}
    check_brief_dates(data, brief["deadline"], stored_due)
    if data.budget_amount != brief["budget_amount"]:
        require_org(conn, uid, org_id, k.ORG_BRIEFS_DRAFT_EDIT_BUDGET, branch=brief["branch_id"],
                    owners=(brief["owner_member_id"],))
    conn.execute("""
        UPDATE briefs SET title=%s,description=%s,budget_amount=%s,deadline=%s,min_followers=%s,
            required_creator_count=%s,compensation=%s,location_mode=%s,location_city=%s,language=%s,
            approval_request_id=NULL WHERE id=%s
        """, (data.title, data.description, data.budget_amount, data.deadline, data.min_followers,
              data.required_creator_count, data.compensation, data.location_mode, data.location_city, data.language,
              brief_id))
    write_brief_children(conn, brief_id, data)
    return read_brief(conn, brief_id)


@router.post("/organizations/{org_id}/briefs/{brief_id}/publish")
def publish_brief(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    brief = load_brief(conn, org_id, brief_id, lock=True)
    member = membership(conn, uid, org_id)
    grant = require_org(conn, uid, org_id, k.ORG_BRIEFS_BRIEF_PUBLISH, branch=brief["branch_id"],
                        owners=(brief["owner_member_id"],), conditions=BUDGET_CAP)
    if brief["status"] != "draft":
        raise conflict("Only a draft brief can be published")
    if brief["deadline"] is not None and brief["deadline"] < datetime.now(UTC):
        raise conflict("The deadline has passed. Set a new deadline before publishing.")
    if brief["budget_amount"] > brief["budget_cap"] and grant["owner"]:
        # The owner has no limits: their own approval is the publish (a request to themselves could never be decided).
        conn.execute("UPDATE briefs SET budget_cap=budget_amount WHERE id=%s", (brief_id,))
        # A request the owner sent before this fix can never be decided (nobody approves their own request).
        conn.execute("""UPDATE approval_requests SET status='cancelled' WHERE subject_type='brief' AND subject_id=%s
                        AND status='pending' AND requested_by_member_id=%s""", (brief_id, member["id"]))
        audit(conn, uid, "brief.cap_raised_by_owner", "brief", brief_id, org_id=org_id)
    elif brief["budget_amount"] > brief["budget_cap"] and waived(conn, org_id, "brief_publish", brief["budget_amount"]):
        # The company policy asks nobody at this amount, so it becomes the brief's cap (the database requires
        # an approval record for anything above the cap).
        conn.execute("UPDATE briefs SET budget_cap=budget_amount WHERE id=%s", (brief_id,))
        audit(conn, uid, "brief.cap_raised_by_policy", "brief", brief_id, org_id=org_id)
    elif brief["budget_amount"] > brief["budget_cap"]:
        decider = org_grant(conn, uid, org_id, k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE, branch=brief["branch_id"])
        if decider is None or brief["owner_member_id"] == member["id"]:
            request = approval_request(conn, org_id, brief["branch_id"], "brief_publish", "brief", brief_id,
                                       member["id"], brief["budget_amount"], brief["currency"],
                                       "Budget is above the drafter's cap")
            conn.execute("UPDATE briefs SET approval_request_id=%s WHERE id=%s", (request, brief_id))
            audit(conn, uid, "brief.publish_requested", "brief", brief_id, org_id=org_id)
            return read_brief(conn, brief_id)
        # A manager publishing someone else's brief above the cap is the approval, recorded as such.
        request = conn.execute("""
            INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,requested_by_member_id,
                amount,currency,reason,required_permission,status,decided_by_member_id,decided_at)
            VALUES (%s,%s,'brief_publish','brief',%s,%s,%s,%s,'Published by a manager above the drafter cap',
                    %s,'approved',%s,now()) RETURNING id
            """, (org_id, brief["branch_id"], brief_id, brief["owner_member_id"], brief["budget_amount"],
                  brief["currency"], k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE, member["id"])).fetchone()["id"]
        conn.execute("UPDATE briefs SET approval_request_id=%s WHERE id=%s", (request, brief_id))
    elif grant["condition_key"] in BUDGET_CAP and brief["owner_member_id"] != member["id"]:
        raise missing()
    conn.execute("UPDATE briefs SET status='open',published_at=now() WHERE id=%s", (brief_id,))
    audit(conn, uid, "brief.published", "brief", brief_id, org_id=org_id)
    return read_brief(conn, brief_id)


@router.post("/organizations/{org_id}/briefs/{brief_id}/close")
def close_brief(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    brief = load_brief(conn, org_id, brief_id, lock=True)
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_BRIEFS_BRIEF_CLOSE, branch=brief["branch_id"])
    if brief["status"] not in ("open", "filled"):
        raise conflict("Only an open or filled brief can be closed")
    conn.execute("UPDATE briefs SET status='closed',closed_at=now(),closed_by_member_id=%s WHERE id=%s",
                 (member["id"], brief_id))
    audit(conn, uid, "brief.closed", "brief", brief_id, org_id=org_id)
    return read_brief(conn, brief_id)


# ---------------------------------------------------------------- applications (brand)
@router.get("/organizations/{org_id}/applications")
def organization_applications(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_campaign_collection(conn, uid, org_id, "applications")
    rows = conn.execute(APPLICATION + " WHERE a.org_id=%s ORDER BY a.created_at DESC,a.id", (org_id,)).fetchall()
    visible = [r for r in rows if campaign_grant(conn, uid, org_id, "applications", r["branch_id"], r["owner_member_id"])]
    for row in visible:  # quotes need their own permission (org.briefs.applicants.view_quotes)
        if not org_grant(conn, uid, org_id, k.ORG_BRIEFS_APPLICANTS_VIEW_QUOTES, branch=row["branch_id"],
                         owners=(row["owner_member_id"],)):
            row["proposed_rate"] = row["currency"] = None
    return {"applications": visible}


@router.post("/organizations/{org_id}/applications/{application_id}/decision")
def decide_application(org_id: UUID, application_id: UUID, data: Decision, ctx: Context):
    conn, uid = ctx
    application = conn.execute("""
        SELECT a.*,b.branch_id,b.owner_member_id,b.status AS brief_status,b.required_creator_count
        FROM applications a JOIN briefs b ON b.id=a.brief_id WHERE a.id=%s AND a.org_id=%s FOR UPDATE OF a
        """, (application_id, org_id)).fetchone()
    if application is None:
        raise missing()
    member = membership(conn, uid, org_id)
    key = k.ORG_BRIEFS_APPLICANTS_ACCEPT if data.decision == "accepted" else k.ORG_BRIEFS_APPLICANTS_REJECT
    require_org(conn, uid, org_id, key, branch=application["branch_id"],
                owners=(application["owner_member_id"],), conditions=("own_briefs",))
    if application["status"] != "applied":
        raise conflict("This application was already decided or withdrawn")
    if data.decision == "accepted" and application["brief_status"] != "open":
        raise conflict("This brief is no longer open, so no more creators can be accepted")
    conn.execute("""
        UPDATE applications SET status=%s,decided_by_member_id=%s,decision_note=%s WHERE id=%s
        """, (data.decision, member["id"], data.note, application_id))
    if data.decision == "accepted":
        engage_relationship(conn, org_id, application["creator_id"], application["owner_member_id"],
                            application["branch_id"], brief_id=application["brief_id"])
        open_brand_thread(conn, org_id, application["creator_id"], "application", application_id,
                          application["owner_member_id"], application["branch_id"])
        accepted = conn.execute("""
            SELECT (SELECT count(*) FROM applications WHERE brief_id=%s AND status='accepted')
                 + (SELECT count(*) FROM invitations WHERE brief_id=%s AND status='accepted') AS n
            """, (application["brief_id"], application["brief_id"])).fetchone()["n"]
        if application["brief_status"] == "open" and accepted >= application["required_creator_count"]:
            conn.execute("UPDATE briefs SET status='filled',filled_at=now() WHERE id=%s", (application["brief_id"],))
    audit(conn, uid, f"application.{data.decision}", "application", application_id, org_id=org_id)
    return conn.execute(APPLICATION + " WHERE a.id=%s", (application_id,)).fetchone()


# ---------------------------------------------------------------- events (brand)
@router.get("/organizations/{org_id}/events")
def events(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_campaign_collection(conn, uid, org_id, "events")
    rows = conn.execute(EVENT + " WHERE e.org_id=%s ORDER BY e.starts_at,e.id", (org_id,)).fetchall()
    visible = [r for r in rows if campaign_grant(conn, uid, org_id, "events", r["branch_id"], r["owner_member_id"])]
    for row in visible:
        row["can_decide_walkins"] = org_grant(conn, uid, org_id, k.ORG_EVENTS_WALKINS_DECIDE, branch=row["branch_id"],
                                              owners=(row["owner_member_id"],), conditions=("own_briefs",)) is not None
    for row in visible:
        row["registrations"] = conn.execute(REGISTRATIONS + " WHERE r.event_id=%s ORDER BY r.requested_at,r.id",
                                            (row["id"],)).fetchall()
    return {"events": visible}


@router.post("/organizations/{org_id}/events", status_code=201)
def create_event(org_id: UUID, data: EventInput, ctx: Context):
    conn, uid = ctx
    check_event_dates(data)
    member, branch = branch_for(conn, uid, org_id, k.ORG_EVENTS_DRAFT_CREATE, data.branch_id)
    event_id = conn.execute("""
        INSERT INTO events(org_id,branch_id,owner_member_id,mode,title,description,venue_name,venue_address,city,
            online_url,starts_at,ends_at,capacity,requires_approval,is_paid,verified_creators_only,min_followers)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (org_id, branch, member["id"], data.mode, data.title, data.description, data.venue_name, data.venue_address,
              data.city, data.online_url, data.starts_at, data.ends_at, data.capacity, data.requires_approval,
              data.is_paid, data.verified_creators_only, data.min_followers)).fetchone()["id"]
    write_event_children(conn, event_id, data.platforms, data.genres, data.deliverables)
    audit(conn, uid, "event.drafted", "event", event_id, org_id=org_id)
    return read_event(conn, event_id)


def check_event_dates(data):
    not_past(data.starts_at, "The event cannot start in the past.")
    for item in data.deliverables or ():
        not_past(item.due_at, "A deliverable due date cannot be in the past.")


def write_event_children(conn, event_id, platforms=None, genres=None, deliverables=None):
    """Replace the lists that were sent (None leaves a list as it is)."""
    if platforms is not None:
        conn.execute("DELETE FROM event_platforms WHERE event_id=%s", (event_id,))
        for platform in dict.fromkeys(platforms):
            conn.execute("INSERT INTO event_platforms(event_id,platform) VALUES (%s,%s)", (event_id, platform))
    if genres is not None:
        conn.execute("DELETE FROM event_genres WHERE event_id=%s", (event_id,))
        for genre in genre_ids(conn, genres):
            conn.execute("INSERT INTO event_genres(event_id,genre_id) VALUES (%s,%s)", (event_id, genre))
    if deliverables is not None:
        check_codes(conn, [d.format for d in deliverables])
        conn.execute("DELETE FROM event_deliverables WHERE event_id=%s", (event_id,))
        for position, item in enumerate(deliverables, 1):
            conn.execute("""INSERT INTO event_deliverables(event_id,position,title,platform,format,due_at)
                            VALUES (%s,%s,%s,%s,%s,%s)""",
                         (event_id, position, item.title, item.platform, item.format, item.due_at))


@router.post("/organizations/{org_id}/events/{event_id}/publish")
def publish_event(org_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    member = membership(conn, uid, org_id)
    if event["status"] != "draft":
        raise conflict("Only a draft event can be published")
    if event["starts_at"] < datetime.now(UTC):
        raise conflict("The event start has passed. Set a new start time before publishing.")
    host = org_grant(conn, uid, org_id, k.ORG_EVENTS_EVENT_PUBLISH, branch=event["branch_id"])
    if host is None:
        # Marketing drafts events. A Branch Manager or above publishes them.
        require_org(conn, uid, org_id, k.ORG_EVENTS_DRAFT_EDIT, branch=event["branch_id"],
                    owners=(event["owner_member_id"],))
        if event["owner_member_id"] != member["id"]:
            raise missing()
        request = approval_request(conn, org_id, event["branch_id"], "event_publish", "event", event_id, member["id"],
                                   None, None, "Marketing drafts events; a Branch Manager or above publishes")
        conn.execute("UPDATE events SET approval_request_id=%s WHERE id=%s", (request, event_id))
        audit(conn, uid, "event.publish_requested", "event", event_id, org_id=org_id)
        return read_event(conn, event_id)
    conn.execute("""UPDATE approval_requests SET status='cancelled' WHERE subject_type='event' AND subject_id=%s
                    AND status='pending'""", (event_id,))
    conn.execute("UPDATE events SET status='published',published_at=now() WHERE id=%s", (event_id,))
    audit(conn, uid, "event.published", "event", event_id, org_id=org_id)
    return read_event(conn, event_id)


@router.post("/organizations/{org_id}/events/{event_id}/cancel")
def cancel_event(org_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    require_org(conn, uid, org_id, k.ORG_EVENTS_EVENT_CANCEL, branch=event["branch_id"])
    if event["status"] not in ("published", "full"):
        raise conflict("Only a published event can be cancelled")
    conn.execute("UPDATE events SET status='cancelled',cancelled_at=now() WHERE id=%s", (event_id,))
    audit(conn, uid, "event.cancelled", "event", event_id, org_id=org_id)
    return read_event(conn, event_id)


@router.post("/organizations/{org_id}/events/{event_id}/registrations/{registration_id}/decision")
def decide_registration(org_id: UUID, event_id: UUID, registration_id: UUID, data: RegistrationDecision, ctx: Context):
    conn, uid = ctx
    event = load_event(conn, org_id, event_id, lock=True)
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_EVENTS_WALKINS_DECIDE, branch=event["branch_id"],
                owners=(event["owner_member_id"],), conditions=("own_briefs",))
    registration = conn.execute("""
        SELECT * FROM event_registrations WHERE id=%s AND event_id=%s FOR UPDATE
        """, (registration_id, event_id)).fetchone()
    if registration is None:
        raise missing()
    if registration["status"] != "pending_approval":
        raise conflict("This request was already decided")
    conn.execute("""
        UPDATE event_registrations SET status=%s,decided_by_member_id=%s,decided_at=now() WHERE id=%s
        """, (data.decision, member["id"], registration_id))
    if data.decision == "confirmed":
        engage_relationship(conn, org_id, registration["creator_id"], event["owner_member_id"], event["branch_id"],
                            event_id=event_id)
        open_brand_thread(conn, org_id, registration["creator_id"], "event_registration", registration_id,
                          event["owner_member_id"], event["branch_id"])
    audit(conn, uid, f"registration.{data.decision}", "event_registration", registration_id, org_id=org_id)
    return read_event(conn, event_id)


# ---------------------------------------------------------------- reference lists for the brief and event forms
@router.get("/brief-options")
def brief_options(ctx: Context):
    """Platforms, deliverable formats, languages, paid or barter and location choices for the brand's brief and event forms."""
    conn, _ = ctx
    choices = {}
    for row in conn.execute("""SELECT filter_id,value,label FROM findwork_filter_options
                               WHERE kind='briefs' AND filter_id IN ('compensation','location') ORDER BY filter_id,position"""):
        choices.setdefault(row["filter_id"], []).append({"value": row["value"], "label": row["label"]})
    return {
        "platforms": conn.execute("SELECT code AS value,label FROM creator_platform_options WHERE is_active ORDER BY sort_order,label").fetchall(),
        "formats": conn.execute("SELECT code AS value,label FROM deliverable_formats ORDER BY sort_order").fetchall(),
        "languages": conn.execute("SELECT code AS value,label FROM creator_language_options WHERE is_active ORDER BY sort_order,label").fetchall(),
        "compensation": choices.get("compensation", []), "location": choices.get("location", []),
    }


# ---------------------------------------------------------------- creator side
def creator_actor(conn, uid, creator_id, key):
    """Binding keys refuse a manager with Ask me first on (the engine checks keys.BINDING)."""
    return require_creator(conn, uid, creator_id, key)


@router.get("/creators/{creator_id}/opportunities")
def opportunities(creator_id: UUID, request: Request, ctx: Context):
    conn, uid = ctx
    if request.query_params:
        # Find Work search: filters, sort and one page (findwork_search.py). Without parameters the old shape stays.
        from . import findwork_search
        return findwork_search.run(conn, uid, creator_id, findwork_search.parse_query(request))
    creator_actor(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_VIEW)
    # A brief the brand made "invited only" (briefs.audience) shows only to creators it invited.
    open_briefs = conn.execute(BRIEF + """
        WHERE b.status='open' AND (b.audience<>'invited_only' OR EXISTS (SELECT 1 FROM invitations i
            WHERE i.brief_id=b.id AND i.creator_id=%s AND i.status IN ('invited','accepted')))
        ORDER BY b.published_at DESC,b.id
        """, (creator_id,)).fetchall()
    walk_ins = conn.execute(EVENT + """
        WHERE e.mode='walk_in' AND e.status IN ('published','full') AND e.starts_at>now()
        ORDER BY e.starts_at,e.id
        """).fetchall()
    for row in walk_ins:
        row["my_registration"] = conn.execute("""
            SELECT id,status::text AS status FROM event_registrations
            WHERE event_id=%s AND creator_id=%s ORDER BY requested_at DESC LIMIT 1
            """, (row["id"], creator_id)).fetchone()
    # The drafter's budget cap and the approval request are the brand's internal controls, not part of an offer to creators.
    for row in open_briefs:
        for_creator(row)
    for row in walk_ins:
        for_creator(row)
    return {"briefs": open_briefs, "events": walk_ins}


@router.get("/creators/{creator_id}/applications")
def creator_applications(creator_id: UUID, ctx: Context, include: Literal["brief"] | None = None):
    """The creator's applications. `include=brief` adds the Find Work card of each brief (pay, fit, deliverables)."""
    conn, uid = ctx
    creator_actor(conn, uid, creator_id, k.CREATOR_INVITES_APPLICATIONS_VIEW)
    rows = conn.execute(APPLICATION + " WHERE a.creator_id=%s ORDER BY a.created_at DESC,a.id", (creator_id,)).fetchall()
    rows = [for_creator(row) for row in rows]
    if include == "brief" and rows:
        from . import findwork_search as fw
        me = fw.me_of(conn, uid, creator_id)
        ids = list(dict.fromkeys(r["brief_id"] for r in rows))
        found = {c["id"]: c for c in fw.brief_cards(conn, me, fw.rows_for(conn, me, "briefs", ids))}
        for row in rows:
            row["brief"] = found.get(row["brief_id"])
    return {"applications": rows}


@router.post("/creators/{creator_id}/applications", status_code=201)
def apply(creator_id: UUID, data: ApplicationInput, ctx: Context):
    conn, uid = ctx
    actor = creator_actor(conn, uid, creator_id, k.CREATOR_FINDWORK_BRIEFS_APPLY)
    brief = conn.execute("""
        SELECT b.id,b.org_id,b.status,b.currency,b.audience,b.deadline FROM briefs b JOIN organizations o ON o.id=b.org_id AND o.status='active'
        WHERE b.id=%s FOR SHARE OF b
        """, (data.brief_id,)).fetchone()
    if brief is None:
        raise missing()
    if brief["status"] != "open":
        raise conflict("This brief is not open for applications")
    if brief["deadline"] is not None and brief["deadline"] < datetime.now(UTC):
        raise conflict("The deadline for this brief has passed")
    if brief["audience"] == "invited_only" and not conn.execute("""SELECT 1 FROM invitations WHERE brief_id=%s AND creator_id=%s
                                                                AND status IN ('invited','accepted')""", (data.brief_id, creator_id)).fetchone():
        raise missing()
    if conn.execute("SELECT 1 FROM applications WHERE brief_id=%s AND creator_id=%s AND status IN ('applied','accepted')",
                    (data.brief_id, creator_id)).fetchone():
        raise conflict("You already applied to this brief")
    if conn.execute("""SELECT 1 FROM invitations WHERE brief_id=%s AND creator_id=%s
                       AND (status IN ('accepted','held') OR status='invited' AND expires_at>now())""",
                    (data.brief_id, creator_id)).fetchone():
        raise conflict("You already have an invitation for this brief. Reply to it instead.")
    application_id = conn.execute("""
        INSERT INTO applications(org_id,brief_id,creator_id,submitted_by_user_id,submitted_via_manager_id,pitch,
            proposed_rate,currency)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id
        """, (brief["org_id"], data.brief_id, creator_id, uid, actor["manager_id"], data.pitch, data.proposed_rate,
              brief["currency"] if data.proposed_rate is not None else None)).fetchone()["id"]
    work = list(dict.fromkeys(data.portfolio_item_ids))
    if work:
        owned = {r["id"] for r in conn.execute("SELECT id FROM creator_portfolio_items WHERE creator_id=%s AND id=ANY(%s)",
                                               (creator_id, work)).fetchall()}
        if len(owned) != len(work):
            raise missing()
        for position, item in enumerate(work):
            conn.execute("INSERT INTO application_work(application_id,portfolio_item_id,position) VALUES (%s,%s,%s)",
                         (application_id, item, position))
    audit(conn, uid, "application.submitted", "application", application_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return for_creator(conn.execute(APPLICATION + " WHERE a.id=%s", (application_id,)).fetchone())


@router.post("/creators/{creator_id}/applications/{application_id}/withdraw")
def withdraw_application(creator_id: UUID, application_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = creator_actor(conn, uid, creator_id, k.CREATOR_FINDWORK_APPLICATIONS_WITHDRAW)
    row = conn.execute("SELECT status FROM applications WHERE id=%s AND creator_id=%s FOR UPDATE",
                       (application_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    if row["status"] != "applied":
        raise conflict("Only an open application can be withdrawn")
    conn.execute("UPDATE applications SET status='withdrawn',withdrawn_at=now() WHERE id=%s", (application_id,))
    audit(conn, uid, "application.withdrawn", "application", application_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return for_creator(conn.execute(APPLICATION + " WHERE a.id=%s", (application_id,)).fetchone())


@router.get("/creators/{creator_id}/registrations")
def creator_registrations(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    creator_actor(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_VIEW)
    return {"registrations": conn.execute("""
        SELECT r.id,r.event_id,e.title AS event_title,e.org_id,o.name AS organization_name,e.starts_at,
            r.status::text AS status,CASE WHEN r.invitation_id IS NULL THEN 'walk_in' ELSE 'invite' END AS via
        FROM event_registrations r JOIN events e ON e.id=r.event_id JOIN organizations o ON o.id=e.org_id
        WHERE r.creator_id=%s ORDER BY e.starts_at,r.id
        """, (creator_id,)).fetchall()}


@router.post("/creators/{creator_id}/events/{event_id}/join", status_code=201)
def join_event(creator_id: UUID, event_id: UUID, ctx: Context):
    conn, uid = ctx
    actor = creator_actor(conn, uid, creator_id, k.CREATOR_FINDWORK_EVENTS_JOIN)
    event = conn.execute("""
        SELECT e.* FROM events e JOIN organizations o ON o.id=e.org_id AND o.status='active'
        WHERE e.id=%s FOR UPDATE OF e
        """, (event_id,)).fetchone()
    if event is None or event["mode"] != "walk_in":
        raise missing()
    if event["status"] == "full":
        raise conflict("This event is full. Join the waitlist instead.")
    if event["status"] != "published":
        raise conflict("This event is not open to join")
    if event["starts_at"] <= datetime.now(UTC):
        raise conflict("This event has already started")
    if conn.execute("""SELECT 1 FROM event_registrations WHERE event_id=%s AND creator_id=%s
                       AND status IN ('pending_approval','confirmed','attended','waitlisted')""", (event_id, creator_id)).fetchone():
        raise conflict("You already joined this event")
    verified = conn.execute("SELECT verification_status='verified' AS ok FROM creators WHERE id=%s",
                            (creator_id,)).fetchone()["ok"]
    if event["verified_creators_only"] and not verified:
        raise conflict("Walk-in events are for verified creators. Finish verification first.")
    if event["min_followers"] is not None and conn.execute(
            "SELECT COALESCE(max(follower_count),0) AS n FROM creator_platforms WHERE creator_id=%s",
            (creator_id,)).fetchone()["n"] < event["min_followers"]:
        raise conflict(f"This event needs at least {event['min_followers']:,} followers on one platform")
    status = "pending_approval" if event["requires_approval"] else "confirmed"
    registration = conn.execute("""
        INSERT INTO event_registrations(org_id,event_id,creator_id,status,joined_by_user_id,joined_via_manager_id)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
        """, (event["org_id"], event_id, creator_id, status, uid, actor["manager_id"])).fetchone()["id"]
    if status == "confirmed":
        engage_relationship(conn, event["org_id"], creator_id, event["owner_member_id"], event["branch_id"],
                            event_id=event_id)
        open_brand_thread(conn, event["org_id"], creator_id, "event_registration", registration,
                          event["owner_member_id"], event["branch_id"])
    audit(conn, uid, "event.joined", "event_registration", registration, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return {"id": registration, "status": status, "event": for_creator(read_event(conn, event_id, registrations=False))}


