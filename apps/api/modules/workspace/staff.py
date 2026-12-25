"""Company staff accounts and member administration (flow v3, sections 5, 6.3, 14 and 21.2).

A company creates its employees' accounts directly: no email invites. The account signs in by username;
password sign-in is a later step, so in demo mode the account gets a demo subject and shows up in the
persona picker. Every action here follows the subset rule: nobody manages someone who holds more than
they do, and nobody grants what they do not hold.
"""
import re
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BeforeValidator, Field, StringConstraints

from core.security import DEMO_PREFIX, demo_enabled
from modules.rbac import keys as k
from modules.rbac.engine import effective_permissions, org_member, permission
from modules.rbac.roles import _scope_at, catalog, clamp_scope, grant_for

from .access import Context, conflict, missing, org_grant
from .common import audit, consume_step_up, membership
from .schemas import Email, Input, Name, Note
from .team import MANAGE_RULES, manage_grant, member_row
from .team_admin import (
    ACTIVE_ROLE,
    PermissionKey,
    check_manageable,
    check_role_grant,
    lock_team,
    require_proof,
    role_for_assignment,
    target_member,
)

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["staff and members"])
Username = Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v),
                     StringConstraints(pattern=r"^[a-z0-9._-]{3,40}$")]
Limit = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
FLAGS = ("is_authorized_signatory", "is_funder")
LIMITS = ("approval_limit", "signing_limit", "release_limit", "spend_limit")
OVERRIDE = """
SELECT x.id,p.key,p.description,x.effect::text AS effect,x.branch_id,b.name AS branch,x.scope::text AS scope,
    x.valid_until,x.reason,x.granted_by_member_id,gu.full_name AS granted_by_name,x.created_at,x.revoked_at,
    (x.revoked_at IS NULL AND (x.valid_until IS NULL OR x.valid_until>now())) AS active
FROM org_member_permission_overrides x JOIN permissions p ON p.id=x.permission_id
LEFT JOIN org_branches b ON b.id=x.branch_id
LEFT JOIN org_members gm ON gm.id=x.granted_by_member_id LEFT JOIN users gu ON gu.id=gm.user_id"""


class StaffRole(Input):
    role_id: UUID
    branch_id: UUID | None = None
    valid_until: AwareDatetime | None = None


class StaffInput(Input):
    full_name: Name
    username: Username
    contact_email: Email
    job_title: Name | None = None
    branch_id: UUID
    roles: list[StaffRole] = Field(default_factory=list, max_length=20)
    step_up_event_id: UUID | None = None


class StaffPatch(Input):
    full_name: Name | None = None
    job_title: Name | None = None
    contact_email: Email | None = None
    home_branch_id: UUID | None = None


class MemberAction(Input):
    step_up_event_id: UUID | None = None
    reason: Note | None = None


class Authority(Input):
    is_authorized_signatory: bool | None = None
    is_funder: bool | None = None
    approval_limit: Limit | None = None
    signing_limit: Limit | None = None
    release_limit: Limit | None = None
    spend_limit: Limit | None = None
    step_up_event_id: UUID | None = None


class OverrideInput(Input):
    key: PermissionKey
    effect: Literal["allow", "deny"]
    branch_id: UUID | None = None
    scope: Literal["own", "branch", "organization"] = "organization"
    valid_until: AwareDatetime | None = None
    reason: Note | None = None
    step_up_event_id: UUID | None = None


# ------------------------------------------------------------------------------------------- helpers
def active_branch(conn, org_id, branch_id):
    row = conn.execute("SELECT id,name,timezone FROM org_branches WHERE id=%s AND org_id=%s AND status='active'",
                       (branch_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row


def username_taken(conn, username):
    return conn.execute("SELECT 1 FROM users WHERE username=%s::citext OR neon_auth_subject=%s",
                        (username, DEMO_PREFIX + username)).fetchone() is not None


def staff_payload(conn, uid, org_id, member_id):
    """The Team row plus the account fields of the staff screen. Contact email needs view_contact."""
    row = member_row(conn, org_id, member_id)
    account = conn.execute("""
        SELECT u.username::text AS username,u.account_kind,u.contact_email::text AS contact_email,
               u.status::text AS account_status,u.managed_by_org_id,m.joined_at,m.suspended_at,m.removed_at,
               m.invited_by_member_id
        FROM org_members m JOIN users u ON u.id=m.user_id WHERE m.id=%s
        """, (member_id,)).fetchone()
    row.update(account)
    me = membership(conn, uid, org_id)
    if me["id"] != member_id and not org_grant(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW_CONTACT,
                                               branch=row["home_branch_id"]):
        row["contact_email"] = None
    row["roles"] = conn.execute(f"""
        SELECT r.id AS role_id,r.name AS role,mr.branch_id,b.name AS branch,mr.valid_from,mr.valid_until
        FROM org_member_roles mr JOIN org_roles r ON r.id=mr.role_id LEFT JOIN org_branches b ON b.id=mr.branch_id
        WHERE mr.member_id=%s AND {ACTIVE_ROLE} ORDER BY r.name,r.id
        """, (member_id,)).fetchall()
    return row


def guarded_target(conn, uid, org_id, member_id, key, *, self_message, owner_message, branch=None):
    """Lock the team, load the target and apply the guard, self, owner and subset checks."""
    caller = membership(conn, uid, org_id)
    lock_team(conn, org_id)
    target = target_member(conn, org_id, member_id)
    if manage_grant(conn, uid, org_id, branch or target["branch"], key) is None:
        raise missing()
    if member_id == caller["id"]:
        raise conflict(self_message)
    if target["is_owner"]:
        raise conflict(owner_message)
    return caller, target


# ------------------------------------------------------------------------------------------- staff
@router.get("/staff/username-suggestion")
def username_suggestion(org_id: UUID, ctx: Context, full_name: str = Query(min_length=1, max_length=120)):
    """A free username in the 'firstname.company' form, built from the person's name and the company slug."""
    conn, uid = ctx
    if org_grant(conn, uid, org_id, k.ORG_TEAM_STAFF_CREATE, collection=True, step_up=True,
                 conditions=MANAGE_RULES) is None:
        raise missing()
    words = unicodedata.normalize("NFKD", full_name).encode("ascii", "ignore").decode().lower().split()
    first = re.sub(r"[^a-z0-9]", "", words[0]) if words else ""
    if not first:
        raise HTTPException(422, "Enter a name with letters or digits.")
    slug = conn.execute("SELECT slug::text AS slug FROM organizations WHERE id=%s", (org_id,)).fetchone()["slug"]
    company = re.sub(r"[^a-z0-9]", "", slug.split("-")[0]) or re.sub(r"[^a-z0-9]", "", slug)
    base = f"{first[:30]}.{company}"[:40]
    candidate, n = base, 1
    while username_taken(conn, candidate):
        n += 1
        candidate = f"{base[:40 - len(str(n))]}{n}"
    return {"username": candidate, "available": True}


@router.post("/staff", status_code=201)
def create_staff(org_id: UUID, data: StaffInput, ctx: Context):
    conn, uid = ctx
    caller = membership(conn, uid, org_id)
    if manage_grant(conn, uid, org_id, data.branch_id, k.ORG_TEAM_STAFF_CREATE) is None:
        raise missing()
    require_proof(data)
    lock_team(conn, org_id)
    home = active_branch(conn, org_id, data.branch_id)
    roles, seen = [], set()
    for item in data.roles:
        role, branch_id = role_for_assignment(conn, org_id, item.role_id, item.branch_id)
        if item.valid_until is not None and item.valid_until <= datetime.now(UTC):
            raise HTTPException(422, "The end date must be in the future.")
        if (role["id"], branch_id) in seen:
            raise HTTPException(422, "The same role and branch appears twice.")
        seen.add((role["id"], branch_id))
        check_role_grant(conn, uid, org_id, role, branch_id)
        roles.append((role, branch_id, item.valid_until))
    if username_taken(conn, data.username):
        raise conflict("This username is taken. Try another one.")
    proof = consume_step_up(conn, uid, data.step_up_event_id, "role_change", "organization", org_id)
    subject = DEMO_PREFIX + data.username if demo_enabled() else None
    user_id = conn.execute("""
        INSERT INTO users(account_kind,username,contact_email,email,full_name,status,managed_by_org_id,
                          onboarding_completed_at,timezone,neon_auth_subject)
        VALUES ('company_staff',%s,%s,NULL,%s,'active',%s,now(),%s,%s) RETURNING id
        """, (data.username, data.contact_email, data.full_name, org_id, home["timezone"], subject)).fetchone()["id"]
    member_id = conn.execute("""
        INSERT INTO org_members(org_id,user_id,status,job_title,home_branch_id,invited_by_member_id,joined_at)
        VALUES (%s,%s,'active',%s,%s,%s,now()) RETURNING id
        """, (org_id, user_id, data.job_title, home["id"], caller["id"])).fetchone()["id"]
    conn.execute("INSERT INTO org_member_authority(member_id,org_id,updated_by_member_id) VALUES (%s,%s,%s)",
                 (member_id, org_id, caller["id"]))
    for role, branch_id, valid_until in roles:
        conn.execute("""
            INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id,granted_by_member_id,step_up_event_id,
                                         valid_until)
            VALUES (%s,%s,%s,%s,%s,%s,%s)
            """, (org_id, member_id, role["id"], branch_id, caller["id"], proof["id"], valid_until))
    audit(conn, uid, "member.staff_created", "org_member", member_id, org_id=org_id,
          metadata={"username": data.username, "home_branch_id": str(home["id"]),
                    "roles": [{"role_id": str(r["id"]), "role": r["name"], "branch_id": str(b) if b else None,
                               "valid_until": u.isoformat() if u else None} for r, b, u in roles]})
    return staff_payload(conn, uid, org_id, member_id)


@router.get("/staff/{member_id}")
def read_staff(org_id: UUID, member_id: UUID, ctx: Context):
    conn, uid = ctx
    me = membership(conn, uid, org_id)
    if me["id"] != member_id:
        row = conn.execute("SELECT home_branch_id FROM org_members WHERE org_id=%s AND id=%s",
                           (org_id, member_id)).fetchone()
        if row is None or not org_grant(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW, branch=row["home_branch_id"]):
            raise missing()
    return staff_payload(conn, uid, org_id, member_id)


@router.patch("/staff/{member_id}")
def edit_staff(org_id: UUID, member_id: UUID, data: StaffPatch, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    lock_team(conn, org_id)
    target = target_member(conn, org_id, member_id)
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Nothing to change.")
    if any(changes.get(key, "") is None for key in ("full_name", "contact_email", "home_branch_id")):
        raise HTTPException(422, "Name, contact email and home branch cannot be cleared.")
    profile = {key: changes[key] for key in ("full_name", "job_title", "contact_email") if key in changes}
    if profile and manage_grant(conn, uid, org_id, target["branch"], k.ORG_TEAM_STAFF_EDIT) is None:
        raise missing()
    if "home_branch_id" in changes:
        for branch in (target["home_branch_id"], changes["home_branch_id"]):
            if manage_grant(conn, uid, org_id, branch, k.ORG_TEAM_MEMBERS_CHANGE_BRANCH) is None:
                raise missing()
        active_branch(conn, org_id, changes["home_branch_id"])
    if target["status"] == "removed":
        raise conflict("This member is offboarded.")
    if ("full_name" in profile or "contact_email" in profile) and not target["is_staff"]:
        raise conflict("Only company staff accounts can have their name or contact email changed here.")
    check_manageable(conn, uid, org_id, target)
    user_changes = {key: profile[key] for key in ("full_name", "contact_email") if key in profile}
    if user_changes:
        conn.execute("UPDATE users SET full_name=COALESCE(%s,full_name),contact_email=COALESCE(%s,contact_email) "
                     "WHERE id=%s", (user_changes.get("full_name"), user_changes.get("contact_email"), target["user_id"]))
    if "job_title" in profile:
        conn.execute("UPDATE org_members SET job_title=%s WHERE id=%s", (profile["job_title"], member_id))
    if "home_branch_id" in changes:
        conn.execute("UPDATE org_members SET home_branch_id=%s WHERE id=%s", (changes["home_branch_id"], member_id))
    audit(conn, uid, "member.updated", "org_member", member_id, org_id=org_id,
          metadata={key: str(value) if value is not None else None for key, value in changes.items()})
    return staff_payload(conn, uid, org_id, member_id)


# ------------------------------------------------------------------------------------------- suspend
@router.post("/members/{member_id}/suspend")
def suspend(org_id: UUID, member_id: UUID, data: MemberAction, ctx: Context):
    conn, uid = ctx
    _caller, target = guarded_target(conn, uid, org_id, member_id, k.ORG_TEAM_MEMBERS_SUSPEND,
                                     self_message="You cannot suspend yourself.",
                                     owner_message="The owner cannot be suspended.")
    require_proof(data)
    if target["status"] != "active":
        raise conflict("Only an active member can be suspended.")
    check_manageable(conn, uid, org_id, target)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    conn.execute("UPDATE org_members SET status='suspended',suspended_at=now() WHERE id=%s", (member_id,))
    sessions = conn.execute("""
        UPDATE user_sessions SET revoked_at=now(),revoked_reason='suspended' WHERE user_id=%s AND revoked_at IS NULL
        """, (target["user_id"],)).rowcount
    if target["is_staff"]:
        conn.execute("UPDATE users SET status='suspended' WHERE id=%s AND status='active'", (target["user_id"],))
    audit(conn, uid, "member.suspended", "org_member", member_id, org_id=org_id,
          metadata={"reason": data.reason, "sessions_revoked": sessions})
    return {**staff_payload(conn, uid, org_id, member_id), "sessions_revoked": sessions}


@router.post("/members/{member_id}/reactivate")
def reactivate(org_id: UUID, member_id: UUID, data: MemberAction, ctx: Context):
    conn, uid = ctx
    _caller, target = guarded_target(conn, uid, org_id, member_id, k.ORG_TEAM_MEMBERS_REACTIVATE,
                                     self_message="You cannot reactivate yourself.",
                                     owner_message="The owner is always active.")
    require_proof(data)
    if target["status"] != "suspended":
        raise conflict("Only a suspended member can be reactivated.")
    check_manageable(conn, uid, org_id, target)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    conn.execute("UPDATE org_members SET status='active',suspended_at=NULL WHERE id=%s", (member_id,))
    if target["is_staff"]:
        conn.execute("UPDATE users SET status='active' WHERE id=%s AND status='suspended'", (target["user_id"],))
    audit(conn, uid, "member.reactivated", "org_member", member_id, org_id=org_id, metadata={"reason": data.reason})
    return staff_payload(conn, uid, org_id, member_id)


# ------------------------------------------------------------------------------------------- authority
@router.put("/members/{member_id}/authority")
def set_authority(org_id: UUID, member_id: UUID, data: Authority, ctx: Context):
    conn, uid = ctx
    fields = data.model_fields_set - {"step_up_event_id"}
    if not fields:
        raise HTTPException(422, "Nothing to change.")
    if any(getattr(data, flag) is None for flag in fields & set(FLAGS)):
        raise HTTPException(422, "A flag is true or false.")
    caller, target = None, None
    for key, group in ((k.ORG_TEAM_AUTHORITY_SET_FLAGS, FLAGS), (k.ORG_TEAM_AUTHORITY_SET_LIMITS, LIMITS)):
        if fields & set(group):
            caller, target = guarded_target(conn, uid, org_id, member_id, key,
                                            self_message="You cannot change your own authority.",
                                            owner_message="The owner's authority cannot be changed.")
    require_proof(data)
    if target["status"] == "removed":
        raise conflict("This member is offboarded.")
    check_manageable(conn, uid, org_id, target)
    me = org_member(conn, uid, org_id)
    for flag in fields & set(FLAGS):
        # Like the subset rule: only the owner or someone who holds the flag can give it to others.
        if getattr(data, flag) and not me["is_owner"] and not me[flag]:
            raise conflict("You can turn on only flags you hold yourself.")
    for limit in fields & set(LIMITS):
        mine, wanted = (None if me["is_owner"] else me[limit]), getattr(data, limit)
        if mine is not None and (wanted is None or wanted > mine):
            raise conflict("You cannot set a limit above your own.")
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    before = conn.execute("""
        SELECT is_authorized_signatory,is_funder,approval_limit,signing_limit,release_limit,spend_limit
        FROM org_member_authority WHERE member_id=%s
        """, (member_id,)).fetchone()
    if before is None:
        conn.execute("INSERT INTO org_member_authority(member_id,org_id) VALUES (%s,%s)", (member_id, org_id))
    from psycopg import sql
    ordered = [f for f in (*FLAGS, *LIMITS) if f in fields]
    after = conn.execute(sql.SQL("""
        UPDATE org_member_authority SET {}, updated_by_member_id=%s, updated_at=now() WHERE member_id=%s
        RETURNING is_authorized_signatory,is_funder,approval_limit,signing_limit,release_limit,spend_limit
        """).format(sql.SQL(", ").join(sql.SQL("{}=%s").format(sql.Identifier(f)) for f in ordered)),
        (*(getattr(data, f) for f in ordered), caller["id"], member_id)).fetchone()
    audit(conn, uid, "member.authority_changed", "org_member", member_id, org_id=org_id,
          metadata={f: [str(before[f]) if before and before[f] is not None else None,
                        str(after[f]) if after[f] is not None else None] for f in ordered})
    return {"member_id": member_id, "authority": after}


# ------------------------------------------------------------------------------------------- overrides
def override_target(conn, uid, org_id, member_id):
    target = conn.execute("""
        SELECT m.id,m.home_branch_id FROM org_members m WHERE m.org_id=%s AND m.id=%s
        """, (org_id, member_id)).fetchone()
    if target is None:
        raise missing()
    return target


@router.get("/members/{member_id}/overrides")
def list_overrides(org_id: UUID, member_id: UUID, ctx: Context, include_revoked: bool = False):
    conn, uid = ctx
    me = membership(conn, uid, org_id)
    target = override_target(conn, uid, org_id, member_id)
    if me["id"] != member_id and not (
            manage_grant(conn, uid, org_id, target["home_branch_id"], k.ORG_TEAM_OVERRIDES_MANAGE)
            or org_grant(conn, uid, org_id, k.ORG_TEAM_EFFECTIVE_VIEW, branch=target["home_branch_id"],
                         conditions=MANAGE_RULES)):
        raise missing()
    return {"overrides": conn.execute(OVERRIDE + """
        WHERE x.org_id=%s AND x.member_id=%s AND (%s OR x.revoked_at IS NULL)
        ORDER BY x.revoked_at NULLS FIRST, x.created_at DESC, x.id
        """, (org_id, member_id, include_revoked)).fetchall()}


def held_by_caller(conn, uid, org_id, key, scope, branch_id):
    """Subset rule for one grant: the caller must hold the key at this scope or wider. Returns the scope."""
    entry = catalog(conn, [key]).get(key)
    kind = conn.execute("SELECT kind::text AS kind FROM organizations WHERE id=%s", (org_id,)).fetchone()["kind"]
    if entry is None or entry["owner_only"] or kind not in entry["org_kinds"]:
        raise HTTPException(422, "This permission cannot be overridden.")
    fitted = clamp_scope(scope, tuple(entry["scopes"]))
    if fitted is None or fitted == "branch" and branch_id is None:
        raise HTTPException(422, f"{key} does not allow scope {scope} here.")
    effective = effective_permissions(conn, uid, org_id) or {"owner": False, "permissions": []}
    if not effective["owner"] and grant_for(effective, key, _scope_at(fitted, branch_id), branch_id) is None:
        raise conflict(f"You do not hold {key} at that scope")
    return fitted

@router.post("/members/{member_id}/overrides", status_code=201)
def add_override(org_id: UUID, member_id: UUID, data: OverrideInput, ctx: Context):
    conn, uid = ctx
    caller, target = guarded_target(conn, uid, org_id, member_id, k.ORG_TEAM_OVERRIDES_MANAGE,
                                    self_message="You cannot change your own access.",
                                    owner_message="The owner already holds every permission.")
    require_proof(data)
    if target["status"] == "removed":
        raise conflict("This member is offboarded.")
    scope = "branch" if data.branch_id is not None and data.scope == "organization" else data.scope
    if scope == "branch" and data.branch_id is None:
        raise HTTPException(422, "Pick a branch for a branch-wide override.")
    if data.branch_id is not None:
        active_branch(conn, org_id, data.branch_id)
    if data.valid_until is not None and data.valid_until <= datetime.now(UTC):
        raise HTTPException(422, "The end date must be in the future.")
    try:
        perm = permission(conn, data.key)
    except ValueError:
        raise HTTPException(422, "Unknown permission: " + data.key) from None
    if perm.side != "org" or perm.owner_only:
        raise HTTPException(422, "This permission cannot be overridden.")
    check_manageable(conn, uid, org_id, target)
    if data.effect == "allow":
        scope = held_by_caller(conn, uid, org_id, data.key, scope, data.branch_id)
    consume_step_up(conn, uid, data.step_up_event_id, "role_change", "org_member", member_id)
    override_id = conn.execute("""
        INSERT INTO org_member_permission_overrides(org_id,member_id,permission_id,effect,branch_id,scope,
                                                    granted_by_member_id,valid_until,reason)
        SELECT %s,%s,id,%s,%s,%s,%s,%s,%s FROM permissions WHERE key=%s AND module IS NOT NULL RETURNING id
        """, (org_id, member_id, data.effect, data.branch_id, scope, caller["id"], data.valid_until, data.reason,
              data.key)).fetchone()["id"]
    audit(conn, uid, "member.override_added", "org_member", member_id, org_id=org_id,
          metadata={"override_id": str(override_id), "key": data.key, "effect": data.effect, "scope": scope,
                    "branch_id": str(data.branch_id) if data.branch_id else None,
                    "valid_until": data.valid_until.isoformat() if data.valid_until else None, "reason": data.reason})
    row = conn.execute(OVERRIDE + " WHERE x.id=%s", (override_id,)).fetchone()
    return row


@router.delete("/members/{member_id}/overrides/{override_id}")
def revoke_override(org_id: UUID, member_id: UUID, override_id: UUID, ctx: Context,
                    step_up_event_id: UUID | None = None):
    conn, uid = ctx
    _caller, target = guarded_target(conn, uid, org_id, member_id, k.ORG_TEAM_OVERRIDES_MANAGE,
                                     self_message="You cannot change your own access.",
                                     owner_message="The owner already holds every permission.")
    if step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    row = conn.execute(OVERRIDE + " WHERE x.org_id=%s AND x.member_id=%s AND x.id=%s AND x.revoked_at IS NULL",
                       (org_id, member_id, override_id)).fetchone()
    if row is None:
        raise missing()
    check_manageable(conn, uid, org_id, target)
    if row["effect"] == "deny":
        # Lifting a deny gives access back, so the caller must hold it themselves.
        held_by_caller(conn, uid, org_id, row["key"], row["scope"], row["branch_id"])
    consume_step_up(conn, uid, step_up_event_id, "role_change", "org_member", member_id)
    conn.execute("UPDATE org_member_permission_overrides SET revoked_at=now() WHERE id=%s", (override_id,))
    audit(conn, uid, "member.override_revoked", "org_member", member_id, org_id=org_id,
          metadata={"override_id": str(override_id), "key": row["key"], "effect": row["effect"]})
    return conn.execute(OVERRIDE + " WHERE x.id=%s", (override_id,)).fetchone()
