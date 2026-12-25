"""Brand team administration: member invites, role changes, offboarding, custom roles, reassignment.

Roles are custom and permission-based. The subset rule replaces the old numeric rank and branch-manager
special cases; the owner is organizations.owner_user_id, not a role.
"""
import hashlib
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from modules.messaging.repository import event
from modules.rbac import keys as k
from modules.rbac.engine import effective_permissions
from modules.rbac.roles import is_subset, role_row, validate_grants

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up, membership
from .handoffs import live_claim
from .outreach import lock_pair
from .schemas import Input, Name, Note
from .team import manage_grant, member_row, read_claim, read_custom_role, read_invite

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["team administration"])
REASSIGN = k.ORG_OUTREACH_OWNER_REASSIGN
ACTIVE_ROLE = "mr.revoked_at IS NULL AND mr.valid_from<=now() AND (mr.valid_until IS NULL OR mr.valid_until>now())"
# pydantic's EmailStr needs the email-validator package, which the API does not install.
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                         pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$")]
PermissionKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Invite(Input):
    email: Email
    role_id: UUID
    branch_id: UUID | None = None
    valid_until: AwareDatetime | None = None
    step_up_event_id: UUID | None = None


class RoleChange(Input):
    role_id: UUID | None = None
    custom_role_id: UUID | None = None  # old clients used this name for a custom role
    branch_id: UUID | None = None
    valid_until: AwareDatetime | None = None
    step_up_event_id: UUID | None = None

    @model_validator(mode="after")
    def one_role(self):
        if self.role_id is None and self.custom_role_id is None:
            raise ValueError("Give a role_id")
        return self

    @property
    def selected(self):
        return self.role_id or self.custom_role_id


class Offboarding(Input):
    step_up_event_id: UUID | None = None
    reason: Note | None = None


class CustomRole(Input):
    name: Name
    description: Note | None = None
    branch_id: UUID | None = None
    permissions: list[PermissionKey] = Field(min_length=1, max_length=400)
    step_up_event_id: UUID | None = None


class Reassignment(Input):
    to_member_id: UUID
    reason: Note | None = None
    step_up_event_id: UUID | None = None


def require_proof(data):
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")


def lock_team(conn, org_id):
    # One team change at a time, so the owner checks below are not raced.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"team:{org_id}",))


def role_assignments(conn, member_id):
    return conn.execute(f"""
        SELECT r.id, r.name, mr.branch_id, mr.valid_until FROM org_member_roles mr
        JOIN org_roles r ON r.id = mr.role_id
        WHERE mr.member_id=%s AND {ACTIVE_ROLE} ORDER BY r.name, r.id
        """, (member_id,)).fetchall()


def target_member(conn, org_id, member_id):
    member = conn.execute("""
        SELECT m.id,m.user_id,m.status::text AS status,m.home_branch_id,u.full_name AS name,
               o.owner_user_id=m.user_id AS is_owner
        FROM org_members m JOIN users u ON u.id=m.user_id JOIN organizations o ON o.id=m.org_id
        WHERE m.org_id=%s AND m.id=%s FOR UPDATE OF m
        """, (org_id, member_id)).fetchone()
    if member is None:
        raise missing()
    member["roles"] = role_assignments(conn, member_id)
    member["branch"] = next((r["branch_id"] for r in member["roles"] if r["branch_id"]), None) or member["home_branch_id"]
    return member


def check_manageable(conn, uid, org_id, target):
    """The subset rule: the caller must hold everything the target holds."""
    caller = effective_permissions(conn, uid, org_id) or {"owner": False, "permissions": []}
    theirs = effective_permissions(conn, target["user_id"], org_id) or {"owner": False, "permissions": []}
    if not is_subset(caller, theirs):
        raise conflict("You cannot change someone who holds permissions you do not hold.")


def role_for_assignment(conn, org_id, role_id, branch_id):
    role = role_row(conn, org_id, role_id)
    if role is None or role["archived_at"] is not None:
        raise missing()
    if role["branch_id"] is not None:
        if branch_id is not None and branch_id != role["branch_id"]:
            raise HTTPException(422, "This role belongs to one branch.")
        branch_id = role["branch_id"]
    if branch_id is not None and not conn.execute(
            "SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'", (branch_id, org_id)).fetchone():
        raise missing()
    role["grants"] = conn.execute("""
        SELECT p.key, p.module, rp.scope::text AS scope, rp.condition_key,
               rp.requires_flag::text AS requires_flag, rp.limit_kind::text AS limit_kind
        FROM org_role_permissions rp JOIN permissions p ON p.id=rp.permission_id WHERE rp.role_id=%s
        """, (role_id,)).fetchall()
    return role, branch_id


def check_role_grant(conn, uid, org_id, role, branch_id):
    from modules.rbac.role_router import _can_assign_role
    caller = effective_permissions(conn, uid, org_id) or {"owner": False, "permissions": []}
    if not _can_assign_role(conn, caller, role, branch_id):
        raise conflict("You can grant only permissions you hold, at the same or a narrower scope.")


@router.post("/team/invites", status_code=201)
def invite_member(org_id: UUID, data: Invite, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    grant = manage_grant(conn, uid, org_id, data.branch_id, k.ORG_TEAM_STAFF_CREATE)
    if grant is None:
        raise missing()
    require_proof(data)
    role, branch_id = role_for_assignment(conn, org_id, data.role_id, data.branch_id)
    check_role_grant(conn, uid, org_id, role, branch_id)
    if conn.execute("""
        SELECT 1 FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.status<>'removed' AND (u.email=%s::citext OR m.work_email=%s::citext)
        """, (org_id, data.email, data.email)).fetchone():
        raise conflict("This person is already a member.")
    conn.execute("""
        UPDATE org_member_invites SET status='expired' WHERE org_id=%s AND status='pending' AND expires_at<=now()
        """, (org_id,))
    if conn.execute("""
        SELECT 1 FROM org_member_invites WHERE org_id=%s AND email=%s::citext AND role_id=%s
          AND branch_id IS NOT DISTINCT FROM %s AND status='pending'
        """, (org_id, data.email, role["id"], branch_id)).fetchone():
        raise conflict("An invite is already pending for this email and role.")
    proof_row = consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    # Only the hash is stored. The token travels in the invite email, which this demo does not send.
    token = secrets.token_urlsafe(32)
    invite_id = conn.execute("""
        INSERT INTO org_member_invites(org_id,email,role_id,branch_id,invited_by_member_id,token_hash,expires_at)
        VALUES (%s,%s,%s,%s,%s,%s,now()+interval '7 days') RETURNING id
        """, (org_id, data.email, role["id"], branch_id, caller["id"],
              hashlib.sha256(token.encode()).digest())).fetchone()["id"]
    audit(conn, uid, "member.invited", "org_member_invite", invite_id, org_id=org_id,
          metadata={"role_id": str(role["id"]), "role": role["name"], "branch_id": str(branch_id) if branch_id else None})
    return read_invite(conn, invite_id)


@router.post("/team/members/{member_id}/role")
def change_role(org_id: UUID, member_id: UUID, data: RoleChange, ctx: Context):
    """Compatibility wrapper around PUT /members/{member}/roles for one role."""
    from modules.rbac.role_router import Assignment, Assignments, assign_roles
    return assign_roles(org_id, member_id, Assignments(
        roles=[Assignment(role_id=data.selected, branch_id=data.branch_id, valid_until=data.valid_until)],
        step_up_event_id=data.step_up_event_id), ctx)


@router.post("/team/members/{member_id}/offboard")
def offboard(org_id: UUID, member_id: UUID, data: Offboarding, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    lock_team(conn, org_id)
    target = target_member(conn, org_id, member_id)
    grant = manage_grant(conn, uid, org_id, target["branch"], k.ORG_TEAM_MEMBERS_OFFBOARD)
    if grant is None:
        raise missing()
    require_proof(data)
    if member_id == caller["id"]:
        raise conflict("You cannot offboard yourself.")
    if target["is_owner"]:
        raise conflict("Owners cannot be offboarded here. Transfer ownership or close the company first.")
    if target["status"] != "active":
        raise conflict("This member is already offboarded.")
    check_manageable(conn, uid, org_id, target)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    conn.execute("UPDATE org_members SET status='suspended',suspended_at=now() WHERE id=%s", (member_id,))
    # Their live relationships and open deals wait in the queue until an Owner or Brand Manager reassigns them.
    queued = conn.execute("""
        INSERT INTO reassignment_queue(org_id,branch_id,subject_type,subject_id,from_member_id,reason)
        SELECT oc.org_id,oc.branch_id,'outreach_claim',oc.id,oc.owner_member_id,'offboarding' FROM outreach_claims oc
        WHERE oc.org_id=%s AND oc.owner_member_id=%s AND oc.released_at IS NULL
          AND NOT (oc.state='claimed' AND oc.claim_expires_at<=now())
          AND NOT EXISTS (SELECT 1 FROM reassignment_queue q WHERE q.subject_type='outreach_claim'
                          AND q.subject_id=oc.id AND q.status='queued')
        """, (org_id, member_id)).rowcount
    queued += conn.execute("""
        INSERT INTO reassignment_queue(org_id,branch_id,subject_type,subject_id,from_member_id,reason)
        SELECT d.org_id,d.branch_id,'deal',d.id,d.owner_member_id,'offboarding' FROM deals d
        WHERE d.org_id=%s AND d.owner_member_id=%s AND d.status NOT IN ('completed','cancelled')
          AND NOT EXISTS (SELECT 1 FROM reassignment_queue q WHERE q.subject_type='deal'
                          AND q.subject_id=d.id AND q.status='queued')
        """, (org_id, member_id)).rowcount
    conn.execute("""
        UPDATE user_sessions SET revoked_at=now(),revoked_reason='offboarding' WHERE user_id=%s AND revoked_at IS NULL
        """, (target["user_id"],))
    audit(conn, uid, "member.suspended", "org_member", member_id, org_id=org_id,
          metadata={"queued": queued, "reason": data.reason})
    return {"member": member_row(conn, org_id, member_id), "queued": queued}


@router.post("/team/roles", status_code=201)
def create_custom_role(org_id: UUID, data: CustomRole, ctx: Context):
    """Compatibility endpoint for the old Team screen. New clients use POST /roles."""
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    if manage_grant(conn, uid, org_id, None, k.ORG_TEAM_ROLES_CREATE) is None:
        raise missing()
    require_proof(data)
    if data.branch_id is not None and not conn.execute(
            "SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'",
            (data.branch_id, org_id)).fetchone():
        raise missing()
    if conn.execute("SELECT 1 FROM org_roles WHERE org_id=%s AND lower(name)=lower(%s)",
                    (org_id, data.name)).fetchone():
        raise conflict("A role with this name already exists.")
    requested = [{"key": key, "scope": "branch" if data.branch_id else "organization", "branch_id": data.branch_id}
                 for key in dict.fromkeys(data.permissions)]
    try:
        grants, _warnings = validate_grants(conn, org_id, uid, requested)
    except PermissionError as exc:
        raise conflict(str(exc)) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    role_id = conn.execute("""
        INSERT INTO org_roles(org_id,name,description,scope_rule,branch_id,created_by_member_id)
        VALUES (%s,%s,%s,'either',%s,%s) RETURNING id
        """, (org_id, data.name, data.description, data.branch_id, caller["id"])).fetchone()["id"]
    for grant in grants:
        conn.execute("""
            INSERT INTO org_role_permissions(role_id,permission_id,scope,condition_key,requires_flag,limit_kind)
            SELECT %s,id,%s,%s,%s,%s FROM permissions WHERE key=%s
            """, (role_id, grant["scope"], grant.get("condition_key"), grant.get("requires_flag"),
                   grant.get("limit_kind"), grant["key"]))
    audit(conn, uid, "role.created", "org_role", role_id, org_id=org_id,
          metadata={"name": data.name, "permissions": [g["key"] for g in grants]})
    return read_custom_role(conn, role_id)


def make_primary_contact(conn, org_id, creator_id, target, branch, uid):
    """The new owner becomes the brand's primary contact in the pair's thread, as in an approved handoff."""
    key = ":".join(sorted((str(org_id), str(creator_id))))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))
    thread = conn.execute("""
        SELECT id FROM chat_threads WHERE org_id=%s AND creator_id=%s AND thread_type='brand_creator'
        """, (org_id, creator_id)).fetchone()
    if thread is None:
        return
    conn.execute("""
        UPDATE chat_participants SET is_primary_contact=false WHERE thread_id=%s AND side='brand'
            AND is_primary_contact AND removed_at IS NULL
        """, (thread["id"],))
    conn.execute("""
        INSERT INTO chat_participants(thread_id,user_id,side,org_member_id,label,branch_id,is_primary_contact,added_by_user_id)
        SELECT %s,u.id,'brand',%s,o.name || ', contact ' || u.full_name,%s,true,%s
        FROM users u, organizations o WHERE u.id=%s AND o.id=%s
        ON CONFLICT (thread_id,user_id) WHERE removed_at IS NULL
        DO UPDATE SET branch_id=excluded.branch_id,is_primary_contact=true WHERE chat_participants.side='brand'
        """, (thread["id"], target["id"], branch, uid, target["user_id"], org_id))
    event(conn, thread["id"], "conversation.updated")


@router.post("/outreach/{creator_id}/reassign")
def reassign(org_id: UUID, creator_id: UUID, data: Reassignment, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, REASSIGN, collection=True, step_up=True)
    lock_pair(conn, org_id, creator_id)
    claim = live_claim(conn, org_id, creator_id)
    if claim is None:
        raise missing()
    require_org(conn, uid, org_id, REASSIGN, branch=claim["branch_id"], step_up=True)
    require_proof(data)
    target = conn.execute("""
        SELECT m.id,m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (org_id, data.to_member_id)).fetchone()
    grant = target and org_grant(conn, target["user_id"], org_id, k.ORG_OUTREACH_CLAIM_TAKE, collection=True,
                                  owners=(target["id"],))
    if not grant:
        raise conflict("This person cannot own creator relationships.")
    if target["id"] == claim["owner_member_id"]:
        raise conflict("This person already owns the relationship.")
    consume_step_up(conn, uid, data.step_up_event_id, "owner_change", "creator", creator_id)
    previous, branch = claim["owner_member_id"], grant["role_branch_id"] or grant["home_branch_id"]
    conn.execute("""
        UPDATE outreach_claims SET owner_member_id=%s,branch_id=%s,last_owner_activity_at=now(),
            inactivity_warning_sent_at=NULL WHERE id=%s
        """, (target["id"], branch, claim["id"]))
    conn.execute("""
        INSERT INTO outreach_claim_transfers(org_id,claim_id,from_member_id,to_member_id,kind,decided_by_member_id,reason)
        VALUES (%s,%s,%s,%s,'forced_reassignment',%s,%s)
        """, (org_id, claim["id"], previous, target["id"], caller["id"], data.reason))
    conn.execute("""
        UPDATE brand_creator_relationships SET last_owner_member_id=%s,last_owner_branch_id=%s,updated_at=now()
        WHERE org_id=%s AND creator_id=%s
        """, (previous, claim["branch_id"], org_id, creator_id))
    make_primary_contact(conn, org_id, creator_id, target, branch, uid)
    deals = [row["id"] for row in conn.execute("""
        UPDATE deals SET owner_member_id=%s WHERE org_id=%s AND creator_id=%s AND owner_member_id=%s
          AND status NOT IN ('completed','cancelled') RETURNING id
        """, (target["id"], org_id, creator_id, previous)).fetchall()]
    for deal_id in deals:
        conn.execute("""
            UPDATE deal_participants SET removed_at=now() WHERE deal_id=%s AND party='brand'
              AND participant_role='owner' AND org_member_id=%s AND removed_at IS NULL
            """, (deal_id, previous))
        conn.execute("""
            INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id,added_by_user_id)
            VALUES (%s,%s,'brand','owner',%s,%s)
            ON CONFLICT (deal_id,user_id,participant_role) WHERE removed_at IS NULL DO NOTHING
            """, (deal_id, target["user_id"], target["id"], uid))
    conn.execute("""
        UPDATE reassignment_queue SET status='assigned',assigned_to_member_id=%s,assigned_by_member_id=%s,
            resolved_at=now()
        WHERE org_id=%s AND status='queued' AND ((subject_type='outreach_claim' AND subject_id=%s)
           OR (subject_type='deal' AND subject_id=ANY(%s::uuid[])))
        """, (target["id"], caller["id"], org_id, claim["id"], deals))
    # Brand-internal: the creator's activity never shows who owns the relationship inside the brand.
    audit(conn, uid, "outreach.reassigned", "outreach_claim", claim["id"], org_id=org_id,
          metadata={"creator_id": str(creator_id), "from_member_id": str(previous), "to_member_id": str(target["id"]),
                    "deal_ids": [str(deal_id) for deal_id in deals], "reason": data.reason})
    return read_claim(conn, claim["id"])