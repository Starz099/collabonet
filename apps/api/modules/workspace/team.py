"""Brand workspace context: membership and authority, team, roster relationships, audit and calendar."""
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime

from modules.rbac import keys as k

from .access import Context, missing, org_grant, require_org
from .common import membership
from .schemas import Input, Name, Note

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["brand workspace"])
# Old Brand Manager and Branch Manager grants carry these conditions; team_admin enforces them.
MANAGE_RULES = ("cannot_touch_owners_or_grant_above_own_role", "marketing_and_viewer_members_of_own_branch_only")
ROLE = """
SELECT m.id AS member_id,u.full_name AS name,u.email,m.job_title,m.status::text AS status,
    NULL::text AS role_key,r.name AS role,mr.branch_id,b.name AS branch,m.home_branch_id,hb.name AS home_branch,
    o.owner_user_id=m.user_id AS is_owner
FROM org_members m JOIN users u ON u.id=m.user_id JOIN organizations o ON o.id=m.org_id
LEFT JOIN LATERAL (
    SELECT mr.role_id,mr.branch_id FROM org_member_roles mr JOIN org_roles rr ON rr.id=mr.role_id
    WHERE mr.member_id=m.id AND mr.revoked_at IS NULL AND mr.valid_from<=now()
      AND (mr.valid_until IS NULL OR mr.valid_until>now()) AND rr.archived_at IS NULL
    ORDER BY rr.name,mr.branch_id NULLS FIRST LIMIT 1
) mr ON true
LEFT JOIN org_roles r ON r.id=mr.role_id
LEFT JOIN org_branches b ON b.id=mr.branch_id
LEFT JOIN org_branches hb ON hb.id=m.home_branch_id"""
# A member's role_key is gone: roles are custom. The first role is the display role; all of them are
# returned by member_details and the role builder APIs.
ROLE_ORDER = " ORDER BY m.id,r.name NULLS LAST"
INVITE = """
SELECT i.id,i.email::text AS email,NULL::text AS role_key,r.name AS role,i.branch_id,b.name AS branch,
    i.status::text AS status,u.full_name AS invited_by_name,i.created_at,i.expires_at
FROM org_member_invites i JOIN org_roles r ON r.id=i.role_id
JOIN org_members im ON im.id=i.invited_by_member_id JOIN users u ON u.id=im.user_id
LEFT JOIN org_branches b ON b.id=i.branch_id"""
CUSTOM_ROLE = """
SELECT r.id,r.name,r.description,
    ARRAY(SELECT p.key FROM org_role_permissions rp JOIN permissions p ON p.id=rp.permission_id
          WHERE rp.role_id=r.id ORDER BY p.key) AS permissions,r.created_at
FROM org_roles r WHERE r.org_id IS NOT NULL AND r.archived_at IS NULL"""
QUEUE = """
SELECT q.id,q.subject_type,q.subject_id,c.id AS creator_id,c.display_name AS creator_name,q.from_member_id,
    fu.full_name AS from_name,q.branch_id,b.name AS branch,q.reason::text AS reason,q.created_at
FROM reassignment_queue q JOIN org_members fm ON fm.id=q.from_member_id JOIN users fu ON fu.id=fm.user_id
LEFT JOIN outreach_claims oc ON q.subject_type='outreach_claim' AND oc.id=q.subject_id
LEFT JOIN deals d ON q.subject_type='deal' AND d.id=q.subject_id
LEFT JOIN creators c ON c.id=COALESCE(oc.creator_id,d.creator_id)
LEFT JOIN org_branches b ON b.id=q.branch_id
WHERE q.org_id=%s AND q.status='queued' ORDER BY q.created_at,q.id"""
CLAIM = """
SELECT oc.id AS claim_id,oc.creator_id,oc.state::text AS state,oc.owner_member_id,u.full_name AS owner_name,
    oc.branch_id,b.name AS branch,oc.claim_expires_at,oc.source_brief_id,oc.source_event_id,oc.engaged_at,
    m.status::text AS owner_status,
    (m.status<>'active' OR u.status<>'active' OR u.deleted_at IS NOT NULL OR EXISTS (
        SELECT 1 FROM reassignment_queue q WHERE q.org_id=oc.org_id AND q.subject_type='outreach_claim'
          AND q.subject_id=oc.id AND q.status='queued')) AS needs_reassignment
FROM outreach_claims oc JOIN org_members m ON m.id=oc.owner_member_id JOIN users u ON u.id=m.user_id
LEFT JOIN org_branches b ON b.id=oc.branch_id"""


class Task(Input):
    title: Name
    starts_at: AwareDatetime
    description: Note | None = None
    all_day: bool = True


def manage_grant(conn, uid, org_id, branch, key=k.ORG_TEAM_MEMBERS_ASSIGN_ROLE, conditions=MANAGE_RULES):
    """A team-management key (R3) for a branch. Callers consume the step-up proof themselves."""
    return org_grant(conn, uid, org_id, key, branch=branch, step_up=True, conditions=conditions)


def member_details(conn, org_id, row):
    row["authority"] = conn.execute("""
        SELECT is_authorized_signatory,is_funder,approval_limit,signing_limit,release_limit
        FROM org_member_authority WHERE member_id=%s
        """, (row["member_id"],)).fetchone()
    row["custom_roles"] = conn.execute("""
        SELECT r.id,r.name FROM org_member_roles mr
        JOIN org_roles r ON r.id=mr.role_id AND r.org_id=%s AND r.archived_at IS NULL
        WHERE mr.member_id=%s AND mr.revoked_at IS NULL AND mr.valid_from<=now()
          AND (mr.valid_until IS NULL OR mr.valid_until>now())
        ORDER BY r.name,r.id
        """, (org_id, row["member_id"])).fetchall()
    return row


def member_row(conn, org_id, member_id):
    row = conn.execute(ROLE + " WHERE m.org_id=%s AND m.id=%s" + ROLE_ORDER, (org_id, member_id)).fetchone()
    if row is None:
        raise missing()
    return member_details(conn, org_id, row)


def read_invite(conn, invite_id):
    return conn.execute(INVITE + " WHERE i.id=%s", (invite_id,)).fetchone()


def read_custom_role(conn, role_id):
    return conn.execute(CUSTOM_ROLE + " AND r.id=%s", (role_id,)).fetchone()


def claim_details(conn, claim):
    claim["delegations"] = conn.execute("""
        SELECT d.delegate_member_id,u.full_name AS name,d.brief_id,d.event_id FROM outreach_delegations d
        JOIN org_members m ON m.id=d.delegate_member_id JOIN users u ON u.id=m.user_id
        WHERE d.claim_id=%s AND d.status='active'
        """, (claim["claim_id"],)).fetchall()
    claim["watchers"] = [r["name"] for r in conn.execute("""
        SELECT u.full_name AS name FROM outreach_watchers w JOIN org_members m ON m.id=w.member_id
        JOIN users u ON u.id=m.user_id WHERE w.claim_id=%s
        """, (claim["claim_id"],))]
    return claim


def read_claim(conn, claim_id):
    return claim_details(conn, conn.execute(CLAIM + " WHERE oc.id=%s", (claim_id,)).fetchone())


@router.get("/membership")
def my_membership(org_id: UUID, ctx: Context):
    """The caller's own role, branch, flags and limits, plus the names of colleagues."""
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    me = conn.execute(ROLE + " WHERE m.id=%s" + ROLE_ORDER, (member["id"],)).fetchone()
    if me is None:
        raise missing()
    org = conn.execute("""
        SELECT o.id,o.name,o.base_currency,o.verification_status::text AS verification_status,
            s.claim_lock_minutes,s.decline_cooldown_days
        FROM organizations o LEFT JOIN org_settings s ON s.org_id=o.id WHERE o.id=%s
        """, (org_id,)).fetchone()
    org["branches"] = conn.execute("""
        SELECT id,name,city FROM org_branches WHERE org_id=%s AND status='active' ORDER BY name
        """, (org_id,)).fetchall()
    directory = conn.execute(ROLE + " WHERE m.org_id=%s AND m.status='active'" + ROLE_ORDER, (org_id,)).fetchall()
    return {**me, "role": "Owner" if me["is_owner"] else me["role"],
            "flags": {"signatory": member["is_authorized_signatory"], "funder": member["is_funder"]},
            "limits": {"approval": member["approval_limit"], "signing": member["signing_limit"],
                       "release": member["release_limit"]},
            "organization": org,
            "directory": [{k: row[k] for k in ("member_id", "name", "role", "role_key", "branch", "home_branch", "is_owner")}
                          for row in directory]}


@router.get("/team")
def team(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW, collection=True)
    rows = conn.execute(ROLE + " WHERE m.org_id=%s" + ROLE_ORDER, (org_id,)).fetchall()
    visible = [r for r in rows if org_grant(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW, branch=r["branch_id"] or r["home_branch_id"])
               or org_grant(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW, branch=None)]
    for row in visible:
        member_details(conn, org_id, row)
    # Pending invites are for people who can manage members, and Branch Managers see their branch only.
    invites = [row for row in conn.execute(INVITE + """
        WHERE i.org_id=%s AND i.status='pending' AND i.expires_at>now() ORDER BY i.created_at DESC,i.id
        """, (org_id,)).fetchall() if manage_grant(conn, uid, org_id, row["branch_id"], k.ORG_TEAM_STAFF_CREATE)]
    roles = conn.execute(CUSTOM_ROLE + " AND r.org_id=%s ORDER BY r.name,r.id", (org_id,)).fetchall()
    queue = [row for row in conn.execute(QUEUE, (org_id,)).fetchall()
             if org_grant(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW, branch=row["branch_id"])]
    return {"members": sorted(visible, key=lambda r: r["name"]), "invites": invites, "custom_roles": roles,
            "reassignments": queue}


@router.get("/relationships")
def relationships(org_id: UUID, ctx: Context):
    """Who owns each creator relationship right now: the data behind outreach chips and the roster."""
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OUTREACH_STATUS_VIEW, collection=True, conditions=("view_only",))
    claims = [claim_details(conn, claim) for claim in conn.execute(CLAIM + """
        WHERE oc.org_id=%s AND oc.released_at IS NULL AND NOT (oc.state='claimed' AND oc.claim_expires_at<=now())
        """, (org_id,)).fetchall()]
    cooldowns = conn.execute("""
        SELECT creator_id,brief_id,event_id,until FROM outreach_cooldowns WHERE org_id=%s AND until>now()
        ORDER BY until DESC
        """, (org_id,)).fetchall()
    past = conn.execute("""
        SELECT r.creator_id,r.last_engaged_at,
            COALESCE(lu.full_name,(SELECT u.full_name FROM outreach_claims oc JOIN org_members m ON m.id=oc.owner_member_id
                JOIN users u ON u.id=m.user_id WHERE oc.org_id=r.org_id AND oc.creator_id=r.creator_id
                ORDER BY oc.engaged_at DESC NULLS LAST LIMIT 1)) AS last_owner_name,
            COALESCE(lb.name,(SELECT b.name FROM outreach_claims oc JOIN org_branches b ON b.id=oc.branch_id
                WHERE oc.org_id=r.org_id AND oc.creator_id=r.creator_id ORDER BY oc.engaged_at DESC NULLS LAST LIMIT 1))
                AS last_branch
        FROM brand_creator_relationships r
        LEFT JOIN org_members lm ON lm.id=r.last_owner_member_id LEFT JOIN users lu ON lu.id=lm.user_id
        LEFT JOIN org_branches lb ON lb.id=r.last_owner_branch_id
        WHERE r.org_id=%s AND r.first_engaged_at IS NOT NULL
        """, (org_id,)).fetchall()
    return {"claims": claims, "cooldowns": cooldowns, "past": past}


@router.get("/audit")
def audit_log(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_AUDIT_ACTIVITY_VIEW, collection=True,
                conditions=("own_branch", "payments_only", "view_only"))
    return {"entries": conn.execute("""
        SELECT a.id,a.occurred_at,a.action,a.entity_type,a.entity_id,a.deal_id,u.full_name AS actor_name,
            a.actor_capacity::text AS actor_capacity,c.display_name AS on_behalf_of_creator
        FROM audit_log a LEFT JOIN users u ON u.id=a.actor_user_id
        LEFT JOIN creators c ON c.id=a.on_behalf_of_creator_id
        LEFT JOIN deals d ON d.id=a.deal_id
        WHERE a.on_behalf_of_org_id=%s OR d.org_id=%s
           OR a.actor_user_id IN (SELECT user_id FROM org_members WHERE org_id=%s)
        ORDER BY a.occurred_at DESC,a.id DESC LIMIT 100
        """, (org_id, org_id, org_id)).fetchall()}


@router.get("/calendar")
def calendar(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    return {"entries": conn.execute("""
        SELECT id,kind::text AS kind,title,description,starts_at,ends_at,all_day,created_by_user_id
        FROM calendar_entries WHERE org_id=%s AND party='brand' AND kind='manual' AND created_by_user_id=%s
        ORDER BY starts_at,id
        """, (org_id, uid)).fetchall()}


@router.post("/calendar", status_code=201)
def add_task(org_id: UUID, data: Task, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    return conn.execute("""
        INSERT INTO calendar_entries(party,org_id,branch_id,kind,title,description,starts_at,all_day,created_by_user_id)
        VALUES ('brand',%s,%s,'manual',%s,%s,%s,%s,%s)
        RETURNING id,kind::text AS kind,title,description,starts_at,ends_at,all_day,created_by_user_id
        """, (org_id, member["home_branch_id"], data.title, data.description, data.starts_at, data.all_day,
              uid)).fetchone()


@router.delete("/calendar/{entry_id}")
def delete_task(org_id: UUID, entry_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    if not conn.execute("""
        DELETE FROM calendar_entries WHERE id=%s AND org_id=%s AND kind='manual' AND created_by_user_id=%s
        """, (entry_id, org_id, uid)).rowcount:
        raise missing()
    return {"deleted": True}
