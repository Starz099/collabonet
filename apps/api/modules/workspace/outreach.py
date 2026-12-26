from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from modules.messaging.repository import event
from modules.rbac import keys as k

from .access import Context, conflict, creator_grant, missing, org_grant, require_creator, require_org
from .collisions import check_manager_lock, manager_contacts
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1", tags=["outreach and invitations"])
CAMPAIGNS = {"brief": "briefs", "event": "events"}
INVITE_COLUMNS = """
    SELECT i.id,i.org_id,i.creator_id,i.target,i.brief_id,i.event_id,i.message,
           CASE WHEN i.status='invited' AND i.expires_at<=now() THEN 'expired' ELSE i.status::text END AS status,
           i.sent_at,i.expires_at,i.responded_at,i.decline_reason,i.withdrawn_at,
           o.name AS organization_name,(SELECT decline_cooldown_days FROM org_settings WHERE org_id=i.org_id) AS cooldown_days,coalesce(b.title,e.title) AS campaign_title,
           u.full_name AS contact_name, t.thread_id"""
INVITE_FROM = """
    FROM invitations i JOIN organizations o ON o.id=i.org_id
    JOIN org_members m ON m.id=i.sent_by_member_id JOIN users u ON u.id=m.user_id
    LEFT JOIN briefs b ON b.id=i.brief_id LEFT JOIN events e ON e.id=i.event_id
    LEFT JOIN chat_thread_origins t ON t.invitation_id=i.id
"""
INVITE = INVITE_COLUMNS + INVITE_FROM


class Claim(Input):
    branch_id: UUID | None = None
    target: Literal["brief", "event"] | None = None
    campaign_id: UUID | None = None


class Invitation(Input):
    creator_id: UUID
    target: Literal["brief", "event"]
    campaign_id: UUID
    message: Note | None = None


class Response(Input):
    decision: Literal["accepted", "declined"]
    reason: Note | None = None


def member_id(conn, uid, org_id):
    member = conn.execute("SELECT id FROM org_members WHERE org_id=%s AND user_id=%s AND status='active'",
                          (org_id, uid)).fetchone()
    if member is None:
        raise missing()
    return member["id"]


def lock_pair(conn, org_id, creator_id):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"outreach:{org_id}:{creator_id}",))


def expire_invites(conn, org_id, creator_id):
    conn.execute("""
        UPDATE invitations SET status='expired',updated_at=now()
        WHERE org_id=%s AND creator_id=%s AND status='invited' AND expires_at<=now()
        """, (org_id, creator_id))


def active_target(conn, creator_id):
    if not conn.execute("""
        SELECT 1 FROM creators c JOIN users u ON u.id=c.owner_user_id
        WHERE c.id=%s AND c.status='active' AND c.is_discoverable AND u.status='active' AND u.deleted_at IS NULL
        """, (creator_id,)).fetchone():
        raise missing()


def claim_for(conn, org_id, creator_id, member, branch, brief=None, event_id=None):
    expire_invites(conn, org_id, creator_id)
    return conn.execute("""
        SELECT * FROM fn_claim_creator(%s,%s,%s,%s,%s,%s)
        """, (org_id, creator_id, member, branch, brief, event_id)).fetchone()


@router.get("/organizations/{org_id}/outreach/{creator_id}")
def outreach_status(org_id: UUID, creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_OUTREACH_STATUS_VIEW, collection=True, conditions=("view_only",))
    active_target(conn, creator_id)
    member = member_id(conn, uid, org_id)
    row = conn.execute("""
        SELECT chip,owner_member_id,branch_id,until_at FROM v_outreach_chip
        WHERE org_id=%s AND creator_id=%s
        """, (org_id, creator_id)).fetchone()
    if row and row["chip"] != "worked_with_before":
        return row
    contacts = manager_contacts(conn, org_id, creator_id, member)
    if contacts and conn.execute("""
            SELECT 1 FROM org_settings WHERE org_id=%s AND manager_contact_lock<>'off'
            """, (org_id,)).fetchone():
        return {"chip": "manager_in_contact", "owner_member_id": contacts[0]["owner_member_id"],
                "branch_id": contacts[0]["branch_id"], "until_at": None}
    return row or {"chip": "available"}


@router.post("/organizations/{org_id}/outreach/{creator_id}/claim")
def claim(org_id: UUID, creator_id: UUID, data: Claim, ctx: Context):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    grant = require_org(conn, uid, org_id, k.ORG_OUTREACH_CLAIM_TAKE, branch=data.branch_id, owners=(member,),
                        collection=data.branch_id is None)
    branch = data.branch_id or grant["role_branch_id"] or grant["home_branch_id"]
    if branch and not conn.execute("""
        SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'
        """, (branch, org_id)).fetchone():
        raise missing()
    if branch is not None and data.branch_id is None:
        require_org(conn, uid, org_id, k.ORG_OUTREACH_CLAIM_TAKE, branch=branch, owners=(member,))
    active_target(conn, creator_id)
    lock_pair(conn, org_id, creator_id)
    brief = data.campaign_id if data.target == "brief" else None
    event_id = data.campaign_id if data.target == "event" else None
    warning = check_manager_lock(conn, org_id, creator_id, member, brief, event_id)
    row = claim_for(conn, org_id, creator_id, member, branch)
    if not row["granted"]:
        raise conflict("Another teammate owns this relationship")
    return {**row, "manager_contact": warning}


@router.delete("/organizations/{org_id}/outreach/{creator_id}/claim")
def release(org_id: UUID, creator_id: UUID, ctx: Context):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    lock_pair(conn, org_id, creator_id)
    claim_row = conn.execute("""
        SELECT id,branch_id FROM outreach_claims WHERE org_id=%s AND creator_id=%s
        AND owner_member_id=%s AND released_at IS NULL FOR UPDATE
        """, (org_id, creator_id, member)).fetchone()
    if not claim_row:
        raise missing()
    require_org(conn, uid, org_id, k.ORG_OUTREACH_CLAIM_RELEASE, branch=claim_row["branch_id"], owners=(member,))
    if not conn.execute("SELECT fn_release_claim_if_idle(%s,'draft_abandoned') AS released",
                        (claim_row["id"],)).fetchone()["released"]:
        raise conflict("The relationship has an active invitation or engagement")
    conn.execute("UPDATE outreach_claims SET released_by_member_id=%s WHERE id=%s", (member, claim_row["id"]))
    return {"released": True}


def read_invite(conn, invitation_id):
    return conn.execute(INVITE + " WHERE i.id=%s", (invitation_id,)).fetchone()


@router.post("/organizations/{org_id}/invitations", status_code=201)
def invite(org_id: UUID, data: Invitation, ctx: Context):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    table = CAMPAIGNS[data.target]
    campaign = conn.execute(
        f"SELECT branch_id FROM {table} WHERE id=%s AND org_id=%s FOR SHARE",
        (data.campaign_id, org_id)).fetchone()
    if campaign is None:
        raise missing()
    require_org(conn, uid, org_id, k.ORG_OUTREACH_INVITE_SEND, branch=campaign["branch_id"], owners=(member,))
    active_target(conn, data.creator_id)
    lock_pair(conn, org_id, data.creator_id)
    brief = data.campaign_id if data.target == "brief" else None
    event_id = data.campaign_id if data.target == "event" else None
    if brief and conn.execute("""
            SELECT 1 FROM applications WHERE brief_id=%s AND creator_id=%s AND status IN ('applied','accepted')
            """, (brief, data.creator_id)).fetchone():
        raise conflict("This creator already applied to this brief. Answer their application instead.")
    check_manager_lock(conn, org_id, data.creator_id, member, brief, event_id)
    claim_row = claim_for(conn, org_id, data.creator_id, member, campaign["branch_id"], brief, event_id)
    delegation = None
    if not claim_row["granted"]:
        delegation = conn.execute("""
            SELECT id FROM outreach_delegations WHERE claim_id=%s AND delegate_member_id=%s
              AND status='active' AND brief_id IS NOT DISTINCT FROM %s AND event_id IS NOT DISTINCT FROM %s
            """, (claim_row["claim_id"], member, brief, event_id)).fetchone()
        if not delegation:
            raise conflict("Another teammate owns this relationship")
    invitation = conn.execute("""
        INSERT INTO invitations(org_id,creator_id,target,brief_id,event_id,claim_id,sent_by_member_id,
            delegation_id,status,message,expires_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'invited',%s,now()+interval '7 days') RETURNING id
        """, (org_id, data.creator_id, data.target, brief, event_id, claim_row["claim_id"], member,
              delegation["id"] if delegation else None, data.message)).fetchone()
    return read_invite(conn, invitation["id"])


@router.get("/organizations/{org_id}/invitations")
def brand_invitations(org_id: UUID, ctx: Context, limit: int = Query(50, ge=1, le=100),
                      offset: int = Query(0, ge=0)):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_BRIEFS_INVITEES_VIEW, owners=(member,), collection=True)
    rows = []
    with conn.cursor(name="workspace_invitations") as cursor:
        # Scope invitations to the campaign branch, which can differ from the claim's branch.
        query = INVITE_COLUMNS + """, COALESCE(b.branch_id,e.branch_id) AS campaign_branch,
               i.sent_by_member_id, oc.owner_member_id""" + INVITE_FROM
        cursor.execute(query + """
            LEFT JOIN outreach_claims oc ON oc.id=i.claim_id
            WHERE i.org_id=%s ORDER BY i.created_at DESC,i.id
            """, (org_id,))
        for row in cursor:
            owners = (row.pop("sent_by_member_id"), row.pop("owner_member_id"))
            if not org_grant(conn, uid, org_id, k.ORG_BRIEFS_INVITEES_VIEW, branch=row.pop("campaign_branch"), owners=owners):
                continue
            if offset:
                offset -= 1
                continue
            rows.append(row)
            if len(rows) == limit:
                break
    return {"invitations": rows}


@router.get("/creators/{creator_id}/invitations")
def creator_invitations(creator_id: UUID, ctx: Context, limit: int = Query(50, ge=1, le=100),
                        offset: int = Query(0, ge=0)):
    conn, uid = ctx
    grant = require_creator(conn, uid, creator_id, k.CREATOR_INVITES_LIST_VIEW)
    rows = conn.execute(INVITE + """
        WHERE i.creator_id=%s AND i.sent_at IS NOT NULL AND o.status='active'
        ORDER BY i.created_at DESC,i.id LIMIT %s OFFSET %s
        """, (creator_id, limit, offset)).fetchall()
    if grant["manager_id"] and not creator_grant(conn, uid, creator_id, k.CREATOR_INVITES_DETAILS_VIEW):
        for row in rows:
            row.pop("message")
            row.pop("decline_reason")
    return {"invitations": rows}


def lock_invitation(conn, invitation_id, *, creator_id=None, org_id=None):
    row = conn.execute("""
        SELECT org_id,creator_id FROM invitations WHERE id=%s
          AND (%s::uuid IS NULL OR creator_id=%s) AND (%s::uuid IS NULL OR org_id=%s)
        """, (invitation_id, creator_id, creator_id, org_id, org_id)).fetchone()
    if row is None:
        raise missing()
    lock_pair(conn, row["org_id"], row["creator_id"])
    return conn.execute("""
        SELECT i.*,oc.branch_id,oc.owner_member_id,i.expires_at<=now() AS expired,
            COALESCE(b.branch_id,e.branch_id) AS campaign_branch
        FROM invitations i LEFT JOIN outreach_claims oc ON oc.id=i.claim_id
        LEFT JOIN briefs b ON b.id=i.brief_id LEFT JOIN events e ON e.id=i.event_id
        JOIN organizations o ON o.id=i.org_id AND o.status='active'
        WHERE i.id=%s FOR UPDATE OF i
        """, (invitation_id,)).fetchone()


@router.post("/organizations/{org_id}/invitations/{invitation_id}/withdraw")
def withdraw(org_id: UUID, invitation_id: UUID, ctx: Context):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    invitation = lock_invitation(conn, invitation_id, org_id=org_id)
    if invitation is None or member not in (invitation["sent_by_member_id"], invitation["owner_member_id"]):
        raise missing()
    require_org(conn, uid, org_id, k.ORG_OUTREACH_INVITE_WITHDRAW, branch=invitation["campaign_branch"], owners=(member,))
    if invitation["status"] == "withdrawn":
        return read_invite(conn, invitation_id)
    if invitation["status"] not in ("invited", "held") or invitation["expired"]:
        raise conflict("This invitation can no longer be withdrawn")
    conn.execute("""
        UPDATE invitations SET status='withdrawn',withdrawn_by_member_id=%s,updated_at=now() WHERE id=%s
        """, (member, invitation_id))
    return read_invite(conn, invitation_id)


def open_chat(conn, inv, actor, uid):
    # Use the same pair lock as messaging.service.open_conversation.
    key = ":".join(sorted((str(inv["org_id"]), str(inv["creator_id"]))))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))
    thread = conn.execute("""
        INSERT INTO chat_threads(thread_type,org_id,creator_id) VALUES ('brand_creator',%s,%s)
        ON CONFLICT (org_id,creator_id) WHERE thread_type='brand_creator'
        DO UPDATE SET archived_at=NULL RETURNING id
        """, (inv["org_id"], inv["creator_id"])).fetchone()["id"]
    conn.execute("""
        INSERT INTO chat_thread_origins(thread_id,origin_type,invitation_id) VALUES (%s,'invitation',%s)
        """, (thread, inv["id"]))
    conn.execute("""
        INSERT INTO chat_participants(thread_id,user_id,side,label)
        VALUES (%s,%s,'creator','Creator') ON CONFLICT DO NOTHING
        """, (thread, actor["owner_user_id"]))
    if actor["manager_id"]:
        conn.execute("""
            INSERT INTO chat_participants(thread_id,user_id,side,label,creator_manager_id)
            VALUES (%s,%s,'creator','Manager',%s) ON CONFLICT DO NOTHING
            """, (thread, uid, actor["manager_id"]))
    conn.execute("""
        INSERT INTO chat_participants(thread_id,user_id,side,org_member_id,label,branch_id,is_primary_contact)
        SELECT %s,m.user_id,'brand',m.id,o.name || ', contact ' || u.full_name,%s,
               NOT EXISTS (SELECT 1 FROM chat_participants p WHERE p.thread_id=%s AND p.side='brand'
                           AND p.is_primary_contact AND p.removed_at IS NULL)
        FROM org_members m JOIN users u ON u.id=m.user_id JOIN organizations o ON o.id=m.org_id
        WHERE m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        ON CONFLICT DO NOTHING
        """, (thread, inv["branch_id"], thread, inv["owner_member_id"]))
    event(conn, thread, "conversation.updated")


@router.post("/creators/{creator_id}/invitations/{invitation_id}/respond")
def respond(creator_id: UUID, invitation_id: UUID, data: Response, ctx: Context):
    conn, uid = ctx
    key = k.CREATOR_INVITES_INVITE_ACCEPT if data.decision == "accepted" else k.CREATOR_INVITES_INVITE_DECLINE
    actor = require_creator(conn, uid, creator_id, key)  # binding: refuses a manager with Ask me first on
    if data.decision == "accepted" and data.reason is not None:
        raise HTTPException(422, "A reason is only supported for declining")
    inv = lock_invitation(conn, invitation_id, creator_id=creator_id)
    if inv is None or inv["sent_at"] is None:
        raise missing()
    if inv["status"] == data.decision and inv["responded_by_user_id"] == uid:
        return read_invite(conn, invitation_id)
    if inv["status"] != "invited" or inv["expired"]:
        raise conflict("This invitation is no longer open")
    conn.execute("""
        UPDATE invitations SET status=%s,responded_by_user_id=%s,responded_via_manager_id=%s,
            decline_reason=%s,updated_at=now() WHERE id=%s
        """, (data.decision, uid, actor["manager_id"], data.reason, invitation_id))
    if data.decision == "accepted":
        open_chat(conn, inv, actor, uid)
    return read_invite(conn, invitation_id)
