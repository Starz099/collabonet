"""Brand team administration: member invites, role changes, offboarding, custom roles, forced reassignment."""
import hashlib
import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints, model_validator

from modules.messaging.repository import event
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .common import audit, consume_step_up, membership
from .handoffs import live_claim
from .outreach import lock_pair
from .schemas import Input, Name, Note
from .team import MANAGE_RULES, manage_grant, member_row, read_claim, read_custom_role, read_invite

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["team administration"])
REASSIGN = k.ORG_OUTREACH_OWNER_REASSIGN
BRANCH_MANAGER_RULE = MANAGE_RULES[1]
BRANCH_MANAGER_ROLES = {"marketing", "viewer"}
BRANCH_MANAGER_ONLY = "A Branch Manager manages only Marketing and Viewer members of their own branch."
ABOVE_OWN = "You cannot grant a role above your own."
ACTIVE_ROLE = "mr.revoked_at IS NULL AND mr.valid_from<=now() AND (mr.valid_until IS NULL OR mr.valid_until>now())"
SystemRole = Literal["owner", "brand_manager", "branch_manager", "marketing", "finance", "viewer"]
# pydantic's EmailStr needs the email-validator package, which the API does not install.
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                         pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$")]
PermissionKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
# A custom grant copies the condition, flag and limit of the Brand Manager's grant (else the Owner's, else the
# highest system role that has it), so a custom role never loosens a guarded permission.
COPY_GRANTS = """
INSERT INTO org_role_permissions(role_id,permission_id,scope,condition_key,requires_flag,limit_kind)
SELECT %s,p.id,'organization',src.condition_key,src.requires_flag,src.limit_kind FROM permissions p
LEFT JOIN LATERAL (
    SELECT rp.condition_key,rp.requires_flag,rp.limit_kind FROM org_role_permissions rp
    JOIN org_roles r ON r.id=rp.role_id AND r.is_system
    WHERE rp.permission_id=p.id
    ORDER BY (r.system_key='brand_manager') DESC,(r.system_key='owner') DESC,r.rank DESC LIMIT 1) src ON true
WHERE p.side='org' AND p.module IS NULL AND p.key=ANY(%s)"""  # old brand.x.y keys until the role builder


class Invite(Input):
    email: Email
    role_key: SystemRole
    branch_id: UUID | None = None
    step_up_event_id: UUID | None = None


class RoleChange(Input):
    role_key: SystemRole | None = None
    custom_role_id: UUID | None = None
    branch_id: UUID | None = None
    step_up_event_id: UUID | None = None

    @model_validator(mode="after")
    def one_role(self):
        if (self.role_key is None) == (self.custom_role_id is None):
            raise ValueError("Give exactly one of role_key or custom_role_id")
        return self


class Offboarding(Input):
    step_up_event_id: UUID | None = None
    reason: Note | None = None


class CustomRole(Input):
    name: Name
    description: Note | None = None
    permissions: list[PermissionKey] = Field(min_length=1, max_length=33)
    step_up_event_id: UUID | None = None


class Reassignment(Input):
    to_member_id: UUID
    reason: Note | None = None
    step_up_event_id: UUID | None = None


def require_proof(data):
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")


def lock_team(conn, org_id):
    # One team change at a time, so the Owner checks below are not raced.
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"team:{org_id}",))


def roles_of(conn, member_id):
    return conn.execute(f"""
        SELECT r.id,r.system_key,r.name,r.rank,mr.branch_id FROM org_member_roles mr JOIN org_roles r ON r.id=mr.role_id
        WHERE mr.member_id=%s AND {ACTIVE_ROLE} ORDER BY (r.system_key IS NOT NULL) DESC,r.rank DESC,r.name
        """, (member_id,)).fetchall()


def system_rank(roles):
    return max((r["rank"] for r in roles if r["system_key"]), default=0)


def active_branch(conn, org_id, branch_id):
    return branch_id is not None and conn.execute(
        "SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'", (branch_id, org_id)).fetchone() is not None


def system_role(conn, key):
    return conn.execute("""
        SELECT id,system_key,name,rank,scope_rule::text AS scope_rule FROM org_roles WHERE system_key=%s
        """, (key,)).fetchone()


def target_member(conn, org_id, member_id):
    member = conn.execute("""
        SELECT m.id,m.user_id,m.status::text AS status,m.home_branch_id,u.full_name AS name
        FROM org_members m JOIN users u ON u.id=m.user_id WHERE m.org_id=%s AND m.id=%s FOR UPDATE OF m
        """, (org_id, member_id)).fetchone()
    if member is None:
        raise missing()
    member["roles"] = roles_of(conn, member_id)
    member["keys"] = {r["system_key"] for r in member["roles"] if r["system_key"]}
    member["rank"] = max((r["rank"] for r in member["roles"]), default=0)
    member["branch"] = next((r["branch_id"] for r in member["roles"] if r["branch_id"]), None) or member["home_branch_id"]
    return member


def check_rank(caller_rank, target):
    if target["rank"] > caller_rank:
        raise conflict("You cannot change someone above your own role.")


def active_owners(conn, org_id, *, excluding=None):
    return conn.execute(f"""
        SELECT DISTINCT m.id,m.user_id FROM org_member_roles mr
        JOIN org_roles r ON r.id=mr.role_id AND r.system_key='owner'
        JOIN org_members m ON m.id=mr.member_id AND m.status='active'
        WHERE mr.org_id=%s AND m.id IS DISTINCT FROM %s AND {ACTIVE_ROLE}
        """, (org_id, excluding)).fetchall()


def new_roles(conn, org_id, target, data):
    """The role rows a change grants, with the branch each role's scope rule allows."""
    if data.branch_id is not None and not active_branch(conn, org_id, data.branch_id):
        raise missing()
    current = target["branch"] if active_branch(conn, org_id, target["branch"]) else None
    if data.custom_role_id:
        custom = conn.execute("""
            SELECT id,name,rank FROM org_roles WHERE id=%s AND org_id=%s AND system_key IS NULL AND archived_at IS NULL
            """, (data.custom_role_id, org_id)).fetchone()
        if custom is None:
            raise missing()
        # Custom grants add on top of read-only access, on the member's branch when they have one.
        viewer, branch = system_role(conn, "viewer"), data.branch_id or current
        return {"key": None, "rank": max(viewer["rank"], custom["rank"]), "branch": branch,
                "rows": [(viewer["id"], branch), (custom["id"], branch)], "names": [viewer["name"], custom["name"]]}
    role = system_role(conn, data.role_key)
    if role["scope_rule"] == "organization_only":
        if data.branch_id is not None:
            raise HTTPException(422, "This role is organization-wide.")
        branch = None
    else:
        branch = data.branch_id or current
        if branch is None and role["scope_rule"] == "branch_only":
            raise HTTPException(422, "Pick a branch for this role.")
    return {"key": role["system_key"], "rank": role["rank"], "branch": branch, "rows": [(role["id"], branch)],
            "names": [role["name"]]}


@router.post("/team/invites", status_code=201)
def invite_member(org_id: UUID, data: Invite, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    grant = manage_grant(conn, uid, org_id, data.branch_id, k.ORG_TEAM_STAFF_CREATE)
    if grant is None:
        raise missing()
    require_proof(data)
    role = system_role(conn, data.role_key)
    if role["rank"] > system_rank(roles_of(conn, caller["id"])):
        raise conflict(ABOVE_OWN)
    if grant["condition_key"] == BRANCH_MANAGER_RULE and data.role_key not in BRANCH_MANAGER_ROLES:
        raise conflict(BRANCH_MANAGER_ONLY)
    if role["scope_rule"] == "organization_only" and data.branch_id is not None:
        raise HTTPException(422, "This role is organization-wide.")
    if role["scope_rule"] == "branch_only" and data.branch_id is None:
        raise HTTPException(422, "Pick a branch for this role.")
    if data.branch_id is not None and not active_branch(conn, org_id, data.branch_id):
        raise missing()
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
        """, (org_id, data.email, role["id"], data.branch_id)).fetchone():
        raise conflict("An invite is already pending for this email and role.")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    # Only the hash is stored. The token travels in the invite email, which this demo does not send.
    token = secrets.token_urlsafe(32)
    invite_id = conn.execute("""
        INSERT INTO org_member_invites(org_id,email,role_id,branch_id,invited_by_member_id,token_hash,expires_at)
        VALUES (%s,%s,%s,%s,%s,%s,now()+interval '7 days') RETURNING id
        """, (org_id, data.email, role["id"], data.branch_id, caller["id"],
              hashlib.sha256(token.encode()).digest())).fetchone()["id"]
    audit(conn, uid, "member.invited", "org_member_invite", invite_id, org_id=org_id,
          metadata={"role_key": data.role_key, "branch_id": str(data.branch_id) if data.branch_id else None})
    return read_invite(conn, invite_id)


@router.post("/team/members/{member_id}/role")
def change_role(org_id: UUID, member_id: UUID, data: RoleChange, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    lock_team(conn, org_id)
    target = target_member(conn, org_id, member_id)
    if target["status"] != "active":
        raise missing()
    grant = manage_grant(conn, uid, org_id, target["branch"])
    if grant is None:
        raise missing()
    require_proof(data)
    new = new_roles(conn, org_id, target, data)
    caller_roles = roles_of(conn, caller["id"])
    caller_rank = system_rank(caller_roles)
    if "owner" in target["keys"]:
        if not any(r["system_key"] == "owner" for r in caller_roles):
            raise conflict("Only an Owner changes an Owner.")
        # The commit-time trigger also keeps one Owner; checking here gives the sentence instead.
        if new["key"] != "owner" and not active_owners(conn, org_id, excluding=member_id):
            raise conflict("Keep at least one other active Owner. Add a second Owner first.")
    if member_id == caller["id"]:
        raise conflict("Ask another administrator to change your own role.")
    check_rank(caller_rank, target)
    if new["rank"] > caller_rank:
        raise conflict(ABOVE_OWN)
    if grant["condition_key"] == BRANCH_MANAGER_RULE and not (
            target["keys"] <= BRANCH_MANAGER_ROLES and new["key"] in BRANCH_MANAGER_ROLES
            and new["branch"] == grant["role_branch_id"]):
        raise conflict(BRANCH_MANAGER_ONLY)
    if new["branch"] != target["branch"] and manage_grant(conn, uid, org_id, new["branch"]) is None:
        raise missing()
    proof = consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    before = [r["name"] for r in target["roles"]]
    conn.execute("UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s AND revoked_at IS NULL", (member_id,))
    for role_id, branch in new["rows"]:
        conn.execute("""
            INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id,granted_by_member_id,step_up_event_id)
            VALUES (%s,%s,%s,%s,%s,%s)
            """, (org_id, member_id, role_id, branch, caller["id"], proof["id"]))
    change = {"from": before, "to": new["names"], "branch_id": str(new["branch"]) if new["branch"] else None,
              "changed_by_member_id": str(caller["id"])}
    conn.execute("INSERT INTO risk_alerts(org_id,alert_type,member_id,details) VALUES (%s,'role_change',%s,%s)",
                 (org_id, member_id, Jsonb(change)))
    actor = conn.execute("SELECT full_name FROM users WHERE id=%s", (uid,)).fetchone()["full_name"]
    label = " + ".join(new["names"])
    for owner in active_owners(conn, org_id):
        conn.execute("""
            INSERT INTO notifications(recipient_user_id,context_party,org_id,type,title,body,entity_type,entity_id,
                deep_link,routed_reason)
            VALUES (%s,'brand',%s,'member.role_changed','Role changed',%s,'org_member',%s,'/brand/team','owner_alert')
            """, (owner["user_id"], org_id, f"{actor} changed {target['name']}'s role to {label}.", member_id))
    audit(conn, uid, "member.role_changed", "org_member", member_id, org_id=org_id, metadata=change)
    return member_row(conn, org_id, member_id)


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
    if "owner" in target["keys"]:
        raise conflict("Owners cannot be offboarded here. Change their role first.")
    if target["status"] != "active":
        raise conflict("This member is already offboarded.")
    check_rank(system_rank(roles_of(conn, caller["id"])), target)
    if grant["condition_key"] == BRANCH_MANAGER_RULE and not target["keys"] <= BRANCH_MANAGER_ROLES:
        raise conflict(BRANCH_MANAGER_ONLY)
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
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    # Organization-wide managers only: a Branch Manager's grant is tied to their branch.
    if manage_grant(conn, uid, org_id, None, k.ORG_TEAM_ROLES_CREATE) is None:
        raise missing()
    require_proof(data)
    keys = list(dict.fromkeys(data.permissions))
    known = {row["key"] for row in conn.execute(
        "SELECT key FROM permissions WHERE side='org' AND module IS NULL AND key=ANY(%s)", (keys,))}
    unknown = [key for key in keys if key not in known]
    if unknown:
        raise HTTPException(422, "Unknown brand permission: " + ", ".join(unknown))
    if conn.execute("SELECT 1 FROM org_roles WHERE (org_id=%s OR org_id IS NULL) AND lower(name)=lower(%s)",
                    (org_id, data.name)).fetchone():
        raise conflict("A role with this name already exists.")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    role_id = conn.execute("""
        INSERT INTO org_roles(org_id,name,description,scope_rule,rank,is_system,created_by_member_id)
        VALUES (%s,%s,%s,'either',30,false,%s) RETURNING id
        """, (org_id, data.name, data.description, caller["id"])).fetchone()["id"]
    conn.execute(COPY_GRANTS, (role_id, keys))
    audit(conn, uid, "role.created", "org_role", role_id, org_id=org_id,
          metadata={"name": data.name, "permissions": keys})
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
