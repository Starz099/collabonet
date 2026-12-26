"""Collision rules: the manager contact lock (R3), company outreach settings and the handoff inbox.

All numbers and the lock mode come from org_settings; nothing here carries a default.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import Field

from modules.rbac import keys as k

from .access import Context, conflict, org_grant, require_org
from .schemas import Patch

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["collision rules"])

LOCK_MODES = ("strict", "warn", "off")
RULE_COLUMNS = ("claim_lock_minutes", "decline_cooldown_days", "owner_inactive_days",
                "owner_inactive_warning_days", "handoff_escalation_hours", "preferred_contact_days",
                "manager_contact_lock")

# Live claims held by colleagues on other creators who share an active manager with the creator in `cm`.
_CONTACTS = """
    FROM creator_managers cm
    JOIN creator_managers other ON other.manager_user_id=cm.manager_user_id AND other.creator_id<>cm.creator_id
      AND other.status='active' AND other.revoked_at IS NULL
      AND (other.access_ends_at IS NULL OR other.access_ends_at>now())
    JOIN outreach_claims oc ON oc.creator_id=other.creator_id AND oc.org_id=%(org)s AND oc.released_at IS NULL
      AND NOT (oc.state='claimed' AND oc.claim_expires_at<=now())
    JOIN org_members m ON m.id=oc.owner_member_id JOIN users u ON u.id=m.user_id
    LEFT JOIN org_branches b ON b.id=oc.branch_id
    WHERE cm.status='active' AND cm.revoked_at IS NULL AND (cm.access_ends_at IS NULL OR cm.access_ends_at>now())
      AND oc.owner_member_id<>%(member)s
"""


def rules(conn, org_id):
    return conn.execute(f"SELECT {','.join(RULE_COLUMNS)} FROM org_settings WHERE org_id=%s", (org_id,)).fetchone()


def manager_contacts(conn, org_id, creator_id, member_id):
    return conn.execute("""
        SELECT oc.id AS claim_id,oc.owner_member_id,u.full_name AS owner_name,oc.branch_id,b.name AS branch
        """ + _CONTACTS + " AND cm.creator_id=%(creator)s ORDER BY (oc.state='engaged') DESC,oc.claimed_at,oc.id",
                        {"org": org_id, "creator": creator_id, "member": member_id}).fetchall()


def has_delegation(conn, claim_ids, member_id, brief_id=None, event_id=None):
    """A delegation on the colleague's claim lets this member reach the shared manager. Without a campaign
    (the short lock taken while composing) any of them counts; the invite itself checks the campaign."""
    return conn.execute("""
        SELECT 1 FROM outreach_delegations WHERE claim_id=ANY(%s) AND delegate_member_id=%s AND status='active'
          AND (%s::uuid IS NULL AND %s::uuid IS NULL OR brief_id=%s OR event_id=%s)
        """, (claim_ids, member_id, brief_id, event_id, brief_id, event_id)).fetchone() is not None


def check_manager_lock(conn, org_id, creator_id, member_id, brief_id=None, event_id=None):
    """Call before taking a new claim, inside the same transaction. Returns the contact to warn about, or None.

    The per-manager advisory lock makes two simultaneous claims on two creators of one manager queue up.
    """
    mode = rules(conn, org_id)["manager_contact_lock"]
    if mode == "off" or conn.execute("""
            SELECT 1 FROM outreach_claims WHERE org_id=%s AND creator_id=%s AND owner_member_id=%s
              AND released_at IS NULL
            """, (org_id, creator_id, member_id)).fetchone():
        return None
    for row in conn.execute("""
            SELECT manager_user_id FROM creator_managers WHERE creator_id=%s AND status='active'
              AND revoked_at IS NULL AND manager_user_id IS NOT NULL ORDER BY manager_user_id
            """, (creator_id,)).fetchall():
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",
                     (f"manager:{org_id}:{row['manager_user_id']}",))
    contacts = manager_contacts(conn, org_id, creator_id, member_id)
    if not contacts or has_delegation(conn, [c["claim_id"] for c in contacts], member_id, brief_id, event_id):
        return None
    contact = contacts[0]
    if mode == "strict":
        where = f", {contact['branch']}," if contact["branch"] else ""
        raise conflict(f"{contact['owner_name']}{where} is already in contact with this creator's manager. "
                       "Ask for delegation.")
    return {"owner_name": contact["owner_name"], "branch": contact["branch"]}


def chips(conn, org_id, member_id):
    """One row per creator that a colleague's contact with a shared manager affects, for the status chip."""
    mode = rules(conn, org_id)["manager_contact_lock"]
    if mode == "off":
        return []
    rows = conn.execute("""
        SELECT DISTINCT ON (cm.creator_id) cm.creator_id,oc.id AS claim_id,oc.owner_member_id,
            u.full_name AS owner_name,b.name AS branch,%(mode)s::text AS mode,
            ARRAY(SELECT COALESCE(d.brief_id,d.event_id) FROM outreach_delegations d
                  WHERE d.claim_id=oc.id AND d.delegate_member_id=%(member)s AND d.status='active') AS delegated_refs
        """ + _CONTACTS + """
          AND NOT EXISTS (SELECT 1 FROM outreach_claims own WHERE own.org_id=%(org)s AND own.creator_id=cm.creator_id
                            AND own.released_at IS NULL)
        ORDER BY cm.creator_id,(oc.state='engaged') DESC,oc.claimed_at,oc.id
        """, {"org": org_id, "member": member_id, "mode": mode}).fetchall()
    return rows


class RulesPatch(Patch):
    claim_lock_minutes: int | None = Field(None, ge=1, le=1440)
    decline_cooldown_days: int | None = Field(None, ge=0, le=365)
    owner_inactive_days: int | None = Field(None, ge=2, le=365)
    owner_inactive_warning_days: int | None = Field(None, ge=1, le=364)
    handoff_escalation_hours: int | None = Field(None, ge=1, le=720)
    preferred_contact_days: int | None = Field(None, ge=0, le=730)
    manager_contact_lock: Literal["strict", "warn", "off"] | None = None


def _rules_view(conn, uid, org_id):
    can_edit = org_grant(conn, uid, org_id, k.ORG_OUTREACH_RULES_EDIT, collection=True) is not None
    return {"rules": rules(conn, org_id), "lock_modes": list(LOCK_MODES), "can_edit": can_edit}


@router.get("/outreach-rules")
def read_rules(org_id: UUID, ctx: Context):
    from .common import membership  # common imports outreach, which imports this module
    conn, uid = ctx
    membership(conn, uid, org_id)
    if not org_grant(conn, uid, org_id, k.ORG_OUTREACH_RULES_EDIT, collection=True):
        require_org(conn, uid, org_id, k.ORG_OUTREACH_STATUS_VIEW, collection=True, conditions=("view_only",))
    return _rules_view(conn, uid, org_id)


@router.patch("/outreach-rules")
def update_rules(org_id: UUID, data: RulesPatch, ctx: Context):
    from .common import audit, membership  # common imports outreach, which imports this module
    conn, uid = ctx
    membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_OUTREACH_RULES_EDIT)
    changes = {key: value for key, value in data.changes().items() if value is not None}
    if not changes:
        return _rules_view(conn, uid, org_id)
    merged = {**rules(conn, org_id), **changes}
    if merged["owner_inactive_warning_days"] >= merged["owner_inactive_days"]:
        raise HTTPException(422, "The warning day must come before the release day")
    # Column names come from RulesPatch, which forbids unknown fields.
    assignments = ",".join(f"{column}=%s" for column in changes)
    conn.execute(f"UPDATE org_settings SET {assignments},updated_at=now() WHERE org_id=%s",
                 (*changes.values(), org_id))
    audit(conn, uid, "outreach.rules_updated", "organization", org_id, org_id=org_id, metadata=changes)
    return _rules_view(conn, uid, org_id)


@router.get("/handoff-requests")
def handoff_inbox(org_id: UUID, ctx: Context):
    """Requests waiting on the caller (as owner, or as escalation decider) and the caller's own recent ones."""
    from .common import membership  # common imports outreach, which imports this module
    conn, uid = ctx
    member = membership(conn, uid, org_id)["id"]
    rows = conn.execute("""
        SELECT r.id,r.creator_id,c.display_name AS creator_name,r.kind::text AS kind,r.status::text AS status,
            r.reason,r.decision_note,r.due_at,r.created_at,r.requested_by_member_id,ru.full_name AS requester_name,
            oc.owner_member_id,ou.full_name AS owner_name,oc.branch_id,
            COALESCE(b.title,e.title) AS campaign_title,oc.released_at IS NULL AS claim_live
        FROM outreach_handoff_requests r
        JOIN creators c ON c.id=r.creator_id
        JOIN org_members rm ON rm.id=r.requested_by_member_id JOIN users ru ON ru.id=rm.user_id
        JOIN outreach_claims oc ON oc.id=r.claim_id
        JOIN org_members om ON om.id=oc.owner_member_id JOIN users ou ON ou.id=om.user_id
        LEFT JOIN briefs b ON b.id=r.brief_id LEFT JOIN events e ON e.id=r.event_id
        WHERE r.org_id=%s AND r.kind<>'notify_when_free'
          AND (r.requested_by_member_id=%s OR r.status IN ('pending','escalated') AND oc.released_at IS NULL)
        ORDER BY r.created_at DESC,r.id LIMIT 200
        """, (org_id, member)).fetchall()
    incoming, outgoing = [], []
    for row in rows:
        branch = row.pop("branch_id")
        live = row.pop("claim_live")
        if row["requested_by_member_id"] == member:
            outgoing.append(row)
            continue
        if not live:
            continue
        owns = row["owner_member_id"] == member and org_grant(
            conn, uid, org_id, k.ORG_OUTREACH_HANDOFF_RESPOND, branch=branch, owners=(member,))
        escalated = row["status"] == "escalated" and org_grant(
            conn, uid, org_id, k.ORG_OUTREACH_HANDOFF_ESCALATE_DECIDE, branch=branch)
        if owns or escalated:
            incoming.append(row)
    return {"incoming": incoming, "outgoing": outgoing[:20]}
