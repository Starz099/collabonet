from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import model_validator

from modules.messaging.repository import event
from modules.notify import member_users, notify
from modules.rbac import keys as k

from .access import Context, conflict, missing, org_grant, require_org
from .collisions import manager_contacts
from .outreach import CAMPAIGNS, active_target, lock_pair, member_id
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/organizations/{org_id}/outreach", tags=["outreach and invitations"])


class HandoffRequest(Input):
    kind: Literal["ask_owner", "handoff", "delegation", "notify_when_free"]
    reason: Note | None = None
    target: Literal["brief", "event"] | None = None
    campaign_id: UUID | None = None

    @model_validator(mode="after")
    def campaign_for_delegation(self):
        if (self.target is None) != (self.campaign_id is None):
            raise ValueError("Supply both the campaign type and ID")
        if self.kind == "delegation" and self.campaign_id is None:
            raise ValueError("Delegation requires a campaign")
        if self.kind != "delegation" and self.campaign_id is not None:
            raise ValueError("Only delegation is limited to a campaign")
        return self


class HandoffDecision(Input):
    decision: Literal["approved", "rejected"]
    note: Note | None = None


def live_claim(conn, org_id, creator_id):
    return conn.execute("""
        SELECT id,owner_member_id,branch_id FROM outreach_claims
        WHERE org_id=%s AND creator_id=%s AND released_at IS NULL
          AND NOT (state='claimed' AND claim_expires_at<=now()) FOR UPDATE
        """, (org_id, creator_id)).fetchone()


def request_scope(conn, uid, org_id, member, target=None, campaign_id=None):
    if not target:
        return require_org(conn, uid, org_id, k.ORG_OUTREACH_HANDOFF_REQUEST, collection=True, owners=(member,))
    table = CAMPAIGNS[target]
    campaign = conn.execute(f"SELECT branch_id FROM {table} WHERE id=%s AND org_id=%s",
                            (campaign_id, org_id)).fetchone()
    if not campaign:
        raise missing()
    return require_org(conn, uid, org_id, k.ORG_OUTREACH_HANDOFF_REQUEST, branch=campaign["branch_id"], owners=(member,))


@router.post("/{creator_id}/handoff-requests", status_code=201)
def create_handoff(org_id: UUID, creator_id: UUID, data: HandoffRequest, ctx: Context):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    request_scope(conn, uid, org_id, member, data.target, data.campaign_id)
    active_target(conn, creator_id)
    lock_pair(conn, org_id, creator_id)
    claim = live_claim(conn, org_id, creator_id)
    if not claim:
        # Blocked by the manager contact lock: the request goes to the colleague who talks to the manager.
        contacts = manager_contacts(conn, org_id, creator_id, member)
        if not contacts or data.kind == "handoff":
            raise conflict("The creator is available to claim")
        claim = {"id": contacts[0]["claim_id"], "owner_member_id": contacts[0]["owner_member_id"]}
    if claim["owner_member_id"] == member:
        raise conflict("You already own this relationship")
    brief_id = data.campaign_id if data.target == "brief" else None
    event_id = data.campaign_id if data.target == "event" else None
    current = conn.execute("""
        SELECT * FROM outreach_handoff_requests WHERE org_id=%s AND claim_id=%s AND requested_by_member_id=%s
          AND kind=%s AND brief_id IS NOT DISTINCT FROM %s AND event_id IS NOT DISTINCT FROM %s
          AND status IN ('pending','escalated')
        """, (org_id, claim["id"], member, data.kind, brief_id, event_id)).fetchone()
    if current:
        return current
    created = conn.execute("""
        INSERT INTO outreach_handoff_requests(org_id,creator_id,claim_id,requested_by_member_id,kind,
            brief_id,event_id,reason,due_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,
            CASE WHEN %s='notify_when_free' THEN NULL ELSE now()+make_interval(hours =>
                (SELECT handoff_escalation_hours FROM org_settings WHERE org_id=%s)) END)
        RETURNING *
        """, (org_id, creator_id, claim["id"], member, data.kind, brief_id, event_id,
              data.reason, data.kind, org_id)).fetchone()
    if data.kind != "notify_when_free":
        notify(conn, member_users(conn, [claim["owner_member_id"]]), "handoff.requested",
               "A teammate is asking about your creator", body=data.reason, org_id=org_id,
               entity_type="handoff_request", entity_id=created["id"], reason="relationship_owner")
    return created


@router.get("/{creator_id}/handoff-requests")
def handoffs(org_id: UUID, creator_id: UUID, ctx: Context,
             limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    request_scope(conn, uid, org_id, member)
    return {"requests": conn.execute("""
        SELECT r.*, (r.kind='notify_when_free' AND NOT EXISTS (
            SELECT 1 FROM outreach_claims live WHERE live.org_id=r.org_id AND live.creator_id=r.creator_id
              AND live.released_at IS NULL AND NOT (live.state='claimed' AND live.claim_expires_at<=now())
        )) AS creator_available
        FROM outreach_handoff_requests r JOIN outreach_claims oc ON oc.id=r.claim_id
        WHERE r.org_id=%s AND r.creator_id=%s
          AND (r.requested_by_member_id=%s OR oc.owner_member_id=%s AND r.kind<>'notify_when_free')
        ORDER BY r.created_at DESC,r.id LIMIT %s OFFSET %s
        """, (org_id, creator_id, member, member, limit, offset)).fetchall()}


def transfer(conn, org_id, creator_id, claim, handoff, requester, requester_grant, uid, data, decider, kind):
    branch = requester_grant["role_branch_id"] or requester_grant["home_branch_id"]
    conn.execute("""
        UPDATE outreach_claims SET owner_member_id=%s,branch_id=%s,last_owner_activity_at=now(),
            inactivity_warning_sent_at=NULL WHERE id=%s
        """, (requester["id"], branch, claim["id"]))
    conn.execute("""
        INSERT INTO outreach_claim_transfers(org_id,claim_id,from_member_id,to_member_id,
            kind,handoff_request_id,decided_by_member_id,reason)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (org_id, claim["id"], claim["owner_member_id"], requester["id"], kind,
              handoff["id"], decider, data.note))
    conn.execute("""
        UPDATE outreach_delegations SET status='ended',ended_at=now() WHERE claim_id=%s AND status='active'
        """, (claim["id"],))
    key = ":".join(sorted((str(org_id), str(creator_id))))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))
    thread = conn.execute("SELECT id FROM chat_threads WHERE org_id=%s AND creator_id=%s",
                          (org_id, creator_id)).fetchone()
    if thread:
        tid = thread["id"]
        conn.execute("""
            UPDATE chat_participants SET is_primary_contact=false WHERE thread_id=%s AND side='brand'
                AND is_primary_contact AND removed_at IS NULL
            """, (tid,))
        conn.execute("""
            INSERT INTO chat_participants(thread_id,user_id,side,org_member_id,label,branch_id,is_primary_contact,added_by_user_id)
            SELECT %s,u.id,'brand',%s,o.name || ', contact ' || u.full_name,%s,true,%s
            FROM users u, organizations o WHERE u.id=%s AND o.id=%s
            ON CONFLICT (thread_id,user_id) WHERE removed_at IS NULL
            DO UPDATE SET branch_id=excluded.branch_id,is_primary_contact=true WHERE chat_participants.side='brand'
            """, (tid, requester["id"], branch, uid, requester["user_id"], org_id))
        event(conn, tid, "conversation.updated")


@router.post("/{creator_id}/handoff-requests/{request_id}/decision")
def decide_handoff(org_id: UUID, creator_id: UUID, request_id: UUID, data: HandoffDecision, ctx: Context):
    conn, uid = ctx
    member = member_id(conn, uid, org_id)
    lock_pair(conn, org_id, creator_id)
    handoff = conn.execute("""
        SELECT * FROM outreach_handoff_requests WHERE id=%s AND org_id=%s AND creator_id=%s
            AND kind<>'notify_when_free' FOR UPDATE
        """, (request_id, org_id, creator_id)).fetchone()
    if not handoff:
        raise missing()
    # Usually the claim on this creator; for the manager contact lock it is the colleague's other claim.
    claim = conn.execute("""
        SELECT id,owner_member_id,branch_id FROM outreach_claims
        WHERE id=%s AND org_id=%s AND released_at IS NULL
          AND NOT (state='claimed' AND claim_expires_at<=now()) FOR UPDATE
        """, (handoff["claim_id"], org_id)).fetchone()
    if not claim:
        raise missing()
    owns = claim["owner_member_id"] == member
    if owns:
        require_org(conn, uid, org_id, k.ORG_OUTREACH_HANDOFF_RESPOND, branch=claim["branch_id"], owners=(member,))
    elif not (handoff["status"] == "escalated" and org_grant(
            conn, uid, org_id, k.ORG_OUTREACH_HANDOFF_ESCALATE_DECIDE, branch=claim["branch_id"])):
        raise missing()
    if handoff["status"] not in ("pending", "escalated"):
        raise conflict("This request has already been decided")
    if handoff["requested_by_member_id"] == member:
        raise HTTPException(403, "A teammate must decide your request")
    if data.decision == "approved" and handoff["kind"] in ("handoff", "delegation"):
        requester = conn.execute("""
            SELECT m.id,m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
            WHERE m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
            """, (handoff["requested_by_member_id"],)).fetchone()
        if not requester:
            raise conflict("The requester no longer has an active membership")
        if handoff["kind"] == "handoff":
            grant = request_scope(conn, requester["user_id"], org_id, requester["id"])
            transfer(conn, org_id, creator_id, claim, handoff, requester, grant, uid, data, member,
                     "handoff_approved" if owns else "escalated_decision")
        else:
            target = "brief" if handoff["brief_id"] else "event"
            request_scope(conn, requester["user_id"], org_id, requester["id"], target, handoff[f"{target}_id"])
            conn.execute("""
                INSERT INTO outreach_delegations(org_id,claim_id,delegate_member_id,granted_by_member_id,brief_id,event_id)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
                """, (org_id, claim["id"], requester["id"], claim["owner_member_id"],
                  handoff["brief_id"], handoff["event_id"]))
    decided = conn.execute("""
        UPDATE outreach_handoff_requests SET status=%s,decided_by_member_id=%s,decided_at=now(),
            decision_note=%s WHERE id=%s RETURNING *
        """, (data.decision, member, data.note, request_id)).fetchone()
    notify(conn, member_users(conn, [handoff["requested_by_member_id"]]), "handoff.decided",
           "Your request was approved" if data.decision == "approved" else "Your request was refused",
           body=data.note, org_id=org_id, entity_type="handoff_request", entity_id=request_id, reason="requester")
    return decided
