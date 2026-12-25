"""Brand team administration: role changes, offboarding, custom roles and reassignment.

Roles are custom and permission-based. The subset rule replaces the old numeric rank and branch-manager
special cases; the owner is organizations.owner_user_id, not a role. Email invites are gone: companies
create staff accounts instead (staff.py).
"""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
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
from .team import manage_grant, member_row, read_claim, read_custom_role

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["team administration"])
REASSIGN = k.ORG_OUTREACH_OWNER_REASSIGN
ACTIVE_ROLE = "mr.revoked_at IS NULL AND mr.valid_from<=now() AND (mr.valid_until IS NULL OR mr.valid_until>now())"
PermissionKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
LIVE_DEAL = "status NOT IN ('completed','cancelled')"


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
    backup_member_id: UUID | None = None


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
               o.owner_user_id=m.user_id AS is_owner,u.account_kind,u.managed_by_org_id,u.username,
               u.status::text AS user_status
        FROM org_members m JOIN users u ON u.id=m.user_id JOIN organizations o ON o.id=m.org_id
        WHERE m.org_id=%s AND m.id=%s FOR UPDATE OF m
        """, (org_id, member_id)).fetchone()
    if member is None:
        raise missing()
    member["roles"] = role_assignments(conn, member_id)
    member["branch"] = next((r["branch_id"] for r in member["roles"] if r["branch_id"]), None) or member["home_branch_id"]
    member["is_staff"] = member["account_kind"] == "company_staff" and member["managed_by_org_id"] == org_id
    return member


def held_grants(conn, member_id):
    """What a member holds through live roles and allow overrides, also while suspended."""
    return conn.execute(f"""
        SELECT p.key, rp.scope::text AS scope, mr.branch_id, rp.condition_key,
               rp.requires_flag::text AS requires_flag, rp.limit_kind::text AS limit_kind
        FROM org_member_roles mr JOIN org_roles r ON r.id=mr.role_id AND r.archived_at IS NULL
        JOIN org_role_permissions rp ON rp.role_id=r.id JOIN permissions p ON p.id=rp.permission_id
        WHERE mr.member_id=%s AND {ACTIVE_ROLE} AND p.module IS NOT NULL
        UNION ALL
        SELECT p.key, x.scope::text, x.branch_id, NULL, NULL, NULL
        FROM org_member_permission_overrides x JOIN permissions p ON p.id=x.permission_id
        WHERE x.member_id=%s AND x.effect='allow' AND x.revoked_at IS NULL
          AND (x.valid_until IS NULL OR x.valid_until>now()) AND p.module IS NOT NULL
        """, (member_id, member_id)).fetchall()


def check_manageable(conn, uid, org_id, target):
    """The subset rule: the caller must hold everything the target holds (or would get back on reactivation)."""
    caller = effective_permissions(conn, uid, org_id) or {"owner": False, "permissions": []}
    theirs = effective_permissions(conn, target["user_id"], org_id)
    if theirs is None:
        theirs = {"owner": bool(target.get("is_owner")), "permissions": held_grants(conn, target["id"])}
    if theirs.get("owner") and not caller.get("owner") or not is_subset(caller, theirs):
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


@router.post("/team/members/{member_id}/role")
def change_role(org_id: UUID, member_id: UUID, data: RoleChange, ctx: Context):
    """Compatibility wrapper around PUT /members/{member}/roles for one role."""
    from modules.rbac.role_router import Assignment, Assignments, assign_roles
    return assign_roles(org_id, member_id, Assignments(
        roles=[Assignment(role_id=data.selected, branch_id=data.branch_id, valid_until=data.valid_until)],
        step_up_event_id=data.step_up_event_id), ctx)


def relationship_owner(conn, org_id, member_id):
    """The member and the grant that lets them own creator relationships and deals, or (None, None)."""
    target = conn.execute("""
        SELECT m.id,m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (org_id, member_id)).fetchone()
    grant = target and org_grant(conn, target["user_id"], org_id, k.ORG_OUTREACH_CLAIM_TAKE, collection=True,
                                  owners=(target["id"],))
    return (target, grant) if grant else (None, None)


def move_deal_owner(conn, uid, deal_id, previous, target):
    """Make target the brand owner of a live deal, in the deal row and the participant list."""
    moved = conn.execute(f"UPDATE deals SET owner_member_id=%s WHERE id=%s AND {LIVE_DEAL}",
                         (target["id"], deal_id)).rowcount
    conn.execute("""
        UPDATE deal_participants SET removed_at=now() WHERE deal_id=%s AND party='brand'
          AND participant_role='owner' AND org_member_id=%s AND removed_at IS NULL
        """, (deal_id, previous))
    conn.execute("""
        INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id,added_by_user_id)
        VALUES (%s,%s,'brand','owner',%s,%s)
        ON CONFLICT (deal_id,user_id,participant_role) WHERE removed_at IS NULL DO NOTHING
        """, (deal_id, target["user_id"], target["id"], uid))
    return moved


def resolve_queue(conn, org_id, caller_member_id, target_id, subjects):
    """Mark queued items for these (subject_type, subject_id) pairs as assigned."""
    for subject_type, subject_id in subjects:
        conn.execute("""
            UPDATE reassignment_queue SET status='assigned',assigned_to_member_id=%s,assigned_by_member_id=%s,
                resolved_at=now()
            WHERE org_id=%s AND status='queued' AND subject_type=%s AND subject_id=%s
            """, (target_id, caller_member_id, org_id, subject_type, subject_id))


def move_relationship(conn, uid, caller_member_id, org_id, creator_id, claim, target, grant, reason):
    """Forced reassignment of a live claim and the previous owner's open deals with this creator."""
    previous, branch = claim["owner_member_id"], grant["role_branch_id"] or grant["home_branch_id"]
    conn.execute("""
        UPDATE outreach_claims SET owner_member_id=%s,branch_id=%s,last_owner_activity_at=now(),
            inactivity_warning_sent_at=NULL WHERE id=%s
        """, (target["id"], branch, claim["id"]))
    conn.execute("""
        INSERT INTO outreach_claim_transfers(org_id,claim_id,from_member_id,to_member_id,kind,decided_by_member_id,reason)
        VALUES (%s,%s,%s,%s,'forced_reassignment',%s,%s)
        """, (org_id, claim["id"], previous, target["id"], caller_member_id, reason))
    conn.execute("""
        UPDATE brand_creator_relationships SET last_owner_member_id=%s,last_owner_branch_id=%s,updated_at=now()
        WHERE org_id=%s AND creator_id=%s
        """, (previous, claim["branch_id"], org_id, creator_id))
    make_primary_contact(conn, org_id, creator_id, target, branch, uid)
    deals = [row["id"] for row in conn.execute(f"""
        SELECT id FROM deals WHERE org_id=%s AND creator_id=%s AND owner_member_id=%s AND {LIVE_DEAL}
        """, (org_id, creator_id, previous)).fetchall()]
    for deal_id in deals:
        move_deal_owner(conn, uid, deal_id, previous, target)
    resolve_queue(conn, org_id, caller_member_id, target["id"],
                  [("outreach_claim", claim["id"]), *(("deal", deal_id) for deal_id in deals)])
    # Brand-internal: the creator's activity never shows who owns the relationship inside the brand.
    audit(conn, uid, "outreach.reassigned", "outreach_claim", claim["id"], org_id=org_id,
          metadata={"creator_id": str(creator_id), "from_member_id": str(previous), "to_member_id": str(target["id"]),
                    "deal_ids": [str(deal_id) for deal_id in deals], "reason": reason})
    return deals


def may_reassign(conn, uid, org_id, branch_id):
    """The caller may hand this branch's relationships and deals to someone else. The offboarding step-up
    proof covers it, so the grant is checked with step_up=True."""
    return org_grant(conn, uid, org_id, REASSIGN, branch=branch_id, step_up=True) is not None


def queue(conn, org_id, branch_id, subject_type, subject_id, from_member_id, reason="offboarding"):
    return conn.execute("""
        INSERT INTO reassignment_queue(org_id,branch_id,subject_type,subject_id,from_member_id,reason)
        SELECT %s,%s,%s,%s,%s,%s WHERE NOT EXISTS (
            SELECT 1 FROM reassignment_queue q WHERE q.subject_type=%s AND q.subject_id=%s AND q.status='queued')
        """, (org_id, branch_id, subject_type, subject_id, from_member_id, reason, subject_type, subject_id)).rowcount


@router.post("/members/{member_id}/offboard")
@router.post("/team/members/{member_id}/offboard")
def offboard(org_id: UUID, member_id: UUID, data: Offboarding, ctx: Context):
    """Offboarding (flow v3, 14.5). The account is kept: audit entries and chat history point at it."""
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
    if target["status"] not in ("active", "suspended"):
        raise conflict("This member is already offboarded.")
    check_manageable(conn, uid, org_id, target)
    backup = None
    if data.backup_member_id is not None:
        if data.backup_member_id == member_id or not conn.execute(
                "SELECT 1 FROM org_members WHERE org_id=%s AND id=%s AND status='active'",
                (org_id, data.backup_member_id)).fetchone():
            raise HTTPException(422, "The backup must be another active member of this company.")
        backup, backup_grant = relationship_owner(conn, org_id, data.backup_member_id)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    steps = {}

    # 1. Sessions end and a company-managed account can no longer sign in.
    steps["sessions_revoked"] = conn.execute("""
        UPDATE user_sessions SET revoked_at=now(),revoked_reason='offboarding' WHERE user_id=%s AND revoked_at IS NULL
        """, (target["user_id"],)).rowcount
    steps["sign_in_blocked"] = bool(target["is_staff"]) and conn.execute(
        "UPDATE users SET status='deactivated' WHERE id=%s", (target["user_id"],)).rowcount > 0

    # 2. Access ends.
    steps["roles_revoked"] = conn.execute(
        "UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s AND revoked_at IS NULL", (member_id,)).rowcount
    steps["overrides_revoked"] = conn.execute("""
        UPDATE org_member_permission_overrides SET revoked_at=now() WHERE member_id=%s AND revoked_at IS NULL
        """, (member_id,)).rowcount

    # 3. Claims that are only a soft lock are released. Live relationships go to the backup, together with
    #    their deals, when the caller may reassign at that branch; otherwise they wait in the queue.
    released = queued_claims = moved_claims = 0
    for claim in conn.execute("""
            SELECT id,creator_id,owner_member_id,branch_id,state::text AS state,claim_expires_at<=now() AS lock_expired
            FROM outreach_claims WHERE org_id=%s AND owner_member_id=%s AND released_at IS NULL ORDER BY claimed_at,id
            """, (org_id, member_id)).fetchall():
        if claim["state"] == "claimed" and claim["lock_expired"]:
            continue
        if claim["state"] == "claimed" and conn.execute("SELECT fn_release_claim_if_idle(%s,'owner_removed')",
                                                        (claim["id"],)).fetchone()["fn_release_claim_if_idle"]:
            released += 1
            continue
        if backup is not None and may_reassign(conn, uid, org_id, claim["branch_id"]):
            move_relationship(conn, uid, caller["id"], org_id, claim["creator_id"], claim, backup, backup_grant,
                              data.reason)
            moved_claims += 1
            continue
        queued_claims += queue(conn, org_id, claim["branch_id"], "outreach_claim", claim["id"], member_id)
    steps["claims_released"], steps["claims_queued"] = released, queued_claims
    steps["claims_reassigned"] = moved_claims

    # 4. Remaining live deals go to the backup under the same rule, otherwise to the queue.
    moved = queued_deals = 0
    for deal in conn.execute(f"""
            SELECT id,branch_id FROM deals WHERE org_id=%s AND owner_member_id=%s AND {LIVE_DEAL} ORDER BY created_at,id
            """, (org_id, member_id)).fetchall():
        if backup is not None and may_reassign(conn, uid, org_id, deal["branch_id"]):
            moved += move_deal_owner(conn, uid, deal["id"], member_id, backup)
        else:
            queued_deals += queue(conn, org_id, deal["branch_id"], "deal", deal["id"], member_id)
    steps["deals_reassigned"], steps["deals_queued"] = moved, queued_deals

    # 5. Their pending requests and the staff invites they sent are cancelled.
    steps["approvals_cancelled"] = conn.execute("""
        UPDATE approval_requests SET status='cancelled' WHERE org_id=%s AND requested_by_member_id=%s AND status='pending'
        """, (org_id, member_id)).rowcount
    steps["invites_revoked"] = conn.execute("""
        UPDATE org_member_invites SET status='revoked' WHERE org_id=%s AND invited_by_member_id=%s AND status='pending'
        """, (org_id, member_id)).rowcount

    # 6. A company staff account loses the creator access it held for this company; each creator is told.
    steps["creator_access_revoked"] = steps["creators_notified"] = 0
    if target["is_staff"]:
        org_name = conn.execute("SELECT name FROM organizations WHERE id=%s", (org_id,)).fetchone()["name"]
        for row in conn.execute("""
                UPDATE creator_managers cm SET status='revoked',revoked_at=now(),revoked_reason=%s
                FROM creators c WHERE c.id=cm.creator_id AND cm.manager_user_id=%s AND cm.revoked_at IS NULL
                RETURNING cm.id,cm.creator_id,c.owner_user_id
                """, (f"Offboarded by {org_name}", target["user_id"])).fetchall():
            steps["creator_access_revoked"] += 1
            # Their queued Ask me first actions and access requests for this creator end with the access.
            conn.execute("""
                UPDATE creator_manager_actions SET status='cancelled' WHERE manager_id=%s AND status='pending'
                """, (row["id"],))
            conn.execute("""
                UPDATE access_requests SET status='revoked' WHERE party='creator' AND creator_id=%s
                  AND requested_by_user_id=%s AND status='pending'
                """, (row["creator_id"], target["user_id"]))
            conn.execute("""
                INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id)
                VALUES (%s,'creator',%s,'manager.revoked',%s,%s,'creator_manager',%s)
                """, (row["owner_user_id"], row["creator_id"], f"{target['name']} no longer manages your account",
                      f"{org_name} offboarded {target['name']}, so their access to your account has ended.", row["id"]))
            steps["creators_notified"] += 1

    # 7. Chat history stays: participants keep their rows and labels.
    conn.execute("""
        UPDATE org_members SET status='removed',removed_at=now(),removal_reason=%s WHERE id=%s
        """, (data.reason or "offboarded", member_id))
    queued = queued_claims + queued_deals
    audit(conn, uid, "member.offboarded", "org_member", member_id, org_id=org_id,
          metadata={"queued": queued, "reason": data.reason, "steps": steps,
                    "backup_member_id": str(backup["id"]) if backup else None})
    return {"member": member_row(conn, org_id, member_id), "queued": queued, "steps": steps,
            "backup_member_id": backup["id"] if backup else None,
            "backup_used": backup is not None and (moved + moved_claims) > 0}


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
    target, grant = relationship_owner(conn, org_id, data.to_member_id)
    if not grant:
        raise conflict("This person cannot own creator relationships.")
    if target["id"] == claim["owner_member_id"]:
        raise conflict("This person already owns the relationship.")
    consume_step_up(conn, uid, data.step_up_event_id, "owner_change", "creator", creator_id)
    move_relationship(conn, uid, caller["id"], org_id, creator_id, claim, target, grant, data.reason)
    return read_claim(conn, claim["id"])


# -------------------------------------------------------------------------------- reassignment queue
QUEUE_ITEM = """
SELECT q.id,q.subject_type,q.subject_id,q.status::text AS status,q.reason::text AS reason,q.branch_id,b.name AS branch,
    q.from_member_id,fu.full_name AS from_name,c.id AS creator_id,c.display_name AS creator_name,
    d.id AS deal_id,d.title AS deal_title,d.status::text AS deal_status,oc.state::text AS claim_state,
    q.assigned_to_member_id,au.full_name AS assigned_to_name,q.created_at,q.resolved_at
FROM reassignment_queue q JOIN org_members fm ON fm.id=q.from_member_id JOIN users fu ON fu.id=fm.user_id
LEFT JOIN outreach_claims oc ON q.subject_type='outreach_claim' AND oc.id=q.subject_id
LEFT JOIN deals d ON q.subject_type='deal' AND d.id=q.subject_id
LEFT JOIN creators c ON c.id=COALESCE(oc.creator_id,d.creator_id)
LEFT JOIN org_branches b ON b.id=q.branch_id
LEFT JOIN org_members am ON am.id=q.assigned_to_member_id LEFT JOIN users au ON au.id=am.user_id"""


class Dismissal(Input):
    reason: Note | None = None


def read_item(conn, org_id, item_id):
    row = conn.execute(QUEUE_ITEM + " WHERE q.org_id=%s AND q.id=%s", (org_id, item_id)).fetchone()
    if row is None:
        raise missing()
    return row


def decidable_item(conn, uid, org_id, item_id):
    item = conn.execute("SELECT id FROM reassignment_queue WHERE org_id=%s AND id=%s FOR UPDATE",
                        (org_id, item_id)).fetchone()
    if item is None:
        raise missing()
    item = read_item(conn, org_id, item_id)
    require_org(conn, uid, org_id, k.ORG_TEAM_REASSIGNMENT_DECIDE, branch=item["branch_id"])
    return item


@router.get("/reassignments")
def reassignments(org_id: UUID, ctx: Context, status: str = "queued"):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TEAM_REASSIGNMENT_DECIDE, collection=True)
    if status not in ("queued", "assigned", "dismissed", "all"):
        raise HTTPException(422, "Use queued, assigned, dismissed or all.")
    rows = conn.execute(QUEUE_ITEM + """
        WHERE q.org_id=%s AND (%s='all' OR q.status::text=%s) ORDER BY q.created_at,q.id
        """, (org_id, status, status)).fetchall()
    return {"reassignments": [r for r in rows if org_grant(conn, uid, org_id, k.ORG_TEAM_REASSIGNMENT_DECIDE,
                                                           branch=r["branch_id"])]}


@router.post("/reassignments/{item_id}/assign")
def assign_item(org_id: UUID, item_id: UUID, data: Reassignment, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    item = decidable_item(conn, uid, org_id, item_id)
    require_proof(data)
    if item["status"] != "queued":
        raise conflict("This item is no longer waiting for a new owner.")
    if item["subject_type"] not in ("outreach_claim", "deal"):
        raise HTTPException(422, "This item cannot be assigned here.")
    target, grant = relationship_owner(conn, org_id, data.to_member_id)
    if not grant:
        raise conflict("This person cannot own creator relationships.")
    creator_id = item["creator_id"]
    lock_pair(conn, org_id, creator_id)
    result = {}
    if item["subject_type"] == "outreach_claim":
        claim = conn.execute("""
            SELECT id,owner_member_id,branch_id FROM outreach_claims WHERE id=%s AND released_at IS NULL
            """, (item["subject_id"],)).fetchone()
        if claim is None:
            raise conflict("This relationship has ended. Dismiss the item instead.")
        if target["id"] == claim["owner_member_id"]:
            raise conflict("This person already owns the relationship.")
        consume_step_up(conn, uid, data.step_up_event_id, "owner_change", "creator", creator_id)
        move_relationship(conn, uid, caller["id"], org_id, creator_id, claim, target, grant, data.reason)
        result["claim"] = read_claim(conn, claim["id"])
    else:
        deal = conn.execute(f"SELECT id,owner_member_id FROM deals WHERE id=%s AND org_id=%s AND {LIVE_DEAL}",
                            (item["subject_id"], org_id)).fetchone()
        if deal is None:
            raise conflict("This deal is closed. Dismiss the item instead.")
        if target["id"] == deal["owner_member_id"]:
            raise conflict("This person already owns the deal.")
        consume_step_up(conn, uid, data.step_up_event_id, "owner_change", "creator", creator_id)
        move_deal_owner(conn, uid, deal["id"], deal["owner_member_id"], target)
        resolve_queue(conn, org_id, caller["id"], target["id"], [("deal", deal["id"])])
        # Brand-internal: no deal_id, so the creator's activity never shows who owns the deal inside the brand.
        audit(conn, uid, "deal.owner_reassigned", "deal", deal["id"], org_id=org_id,
              metadata={"from_member_id": str(deal["owner_member_id"]), "to_member_id": str(target["id"]),
                        "reason": data.reason, "queue_item_id": str(item_id)})
        result["deal"] = conn.execute("""
            SELECT d.id,d.title,d.status::text AS status,d.owner_member_id,u.full_name AS owner_name
            FROM deals d JOIN org_members m ON m.id=d.owner_member_id JOIN users u ON u.id=m.user_id WHERE d.id=%s
            """, (deal["id"],)).fetchone()
    return {"item": read_item(conn, org_id, item_id), **result}


@router.post("/reassignments/{item_id}/dismiss")
def dismiss_item(org_id: UUID, item_id: UUID, data: Dismissal, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    item = decidable_item(conn, uid, org_id, item_id)
    if item["status"] != "queued":
        raise conflict("This item is no longer waiting for a new owner.")
    conn.execute("""
        UPDATE reassignment_queue SET status='dismissed',assigned_by_member_id=%s,resolved_at=now() WHERE id=%s
        """, (caller["id"], item_id))
    audit(conn, uid, "reassignment.dismissed", "reassignment_queue", item_id, org_id=org_id,
          metadata={"subject_type": item["subject_type"], "subject_id": str(item["subject_id"]), "reason": data.reason})
    return read_item(conn, org_id, item_id)