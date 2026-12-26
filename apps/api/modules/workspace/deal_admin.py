"""Deal room administration (company side): owner and backup, participants, cancel, People and Activity tabs."""
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from modules.notify import notify

from .access import Context, conflict, missing
from .common import consume_step_up, audit
from .deals import deal_access, deal_summary, load_deal
from .room_access import capabilities, need_org, org_action, require_reason, room_settings
from .schemas import Input, Note
from modules.rbac import keys as k

router = APIRouter(prefix="/api/v1", tags=["deal-room"])
CANCELLABLE = ("draft", "negotiating", "pending_signature", "pending_funding")
OPEN_VERSIONS = ("draft", "pending_internal_approval", "internal_rejected", "sent", "changes_requested", "accepted")
INTERNAL = {"internal": True}


class Owners(Input):
    owner_member_id: UUID | None = None
    backup_owner_member_id: UUID | None = None


class ParticipantInput(Input):
    member_id: UUID
    role: str


class Cancel(Input):
    reason: Note | None = None
    step_up_event_id: UUID | None = None


def link(deal):
    return f"/brand/deals/{deal['id']}"


def active_members(conn, org_id, member_ids):
    ids = [m for m in dict.fromkeys(member_ids) if m]
    rows = conn.execute("""
        SELECT m.id,m.user_id FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.id=ANY(%s) AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (org_id, ids)).fetchall()
    found = {row["id"]: row for row in rows}
    if len(found) != len(ids):
        raise HTTPException(422, "Choose active members of this company")
    return found


@router.get("/deal-room/config")
def config(ctx: Context):
    """Limits, option lists and defaults for the deal room, read from the database."""
    conn, _ = ctx
    row = room_settings(conn)
    row.pop("singleton"), row.pop("updated_at")
    row["refund_reasons"] = [r["enumlabel"] for r in conn.execute(
        "SELECT enumlabel FROM pg_enum WHERE enumtypid='refund_reason'::regtype ORDER BY enumsortorder").fetchall()]
    return row


@router.get("/deals/{deal_id}/room/capabilities")
def room_capabilities(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, can = capabilities(conn, uid, deal)
    member = conn.execute("SELECT id FROM org_members WHERE org_id=%s AND user_id=%s AND status='active'",
                          (deal["org_id"], uid)).fetchone() if party == "brand" else None
    return {"party": party, "can": can, "member_id": member["id"] if member else None}


@router.get("/deals/{deal_id}/people")
def people(deal_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    need_org(conn, uid, deal, "people_view")
    rows = conn.execute("""
        SELECT p.id,p.party::text AS party,p.participant_role::text AS role,p.org_member_id,u.full_name AS name,
            p.added_at FROM deal_participants p JOIN users u ON u.id=p.user_id
        WHERE p.deal_id=%s AND p.removed_at IS NULL ORDER BY p.added_at,p.id
        """, (deal_id,)).fetchall()
    out = {"owner_member_id": deal["owner_member_id"], "backup_owner_member_id": deal["backup_owner_member_id"],
           "participants": rows,
           "signatures": conn.execute("""
               SELECT s.party::text AS party,s.capacity::text AS capacity,u.full_name AS signer_name,s.signed_at
               FROM contract_signatures s JOIN users u ON u.id=s.signer_user_id WHERE s.deal_id=%s
               ORDER BY s.signed_at,s.id
               """, (deal_id,)).fetchall(), "candidates": []}
    if org_action(conn, uid, deal, "owner_change", gap=True) or org_action(conn, uid, deal, "participants_edit", gap=True):
        out["candidates"] = conn.execute("""
            SELECT m.id,u.full_name AS name,m.job_title FROM org_members m JOIN users u ON u.id=m.user_id
            WHERE m.org_id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL ORDER BY u.full_name
            """, (deal["org_id"],)).fetchall()
    return out


@router.put("/deals/{deal_id}/owners")
def change_owners(deal_id: UUID, data: Owners, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    need_org(conn, uid, deal, "owner_change")
    sent = data.model_fields_set
    if not sent & {"owner_member_id", "backup_owner_member_id"}:
        raise HTTPException(422, "Give an owner or a backup")
    if "owner_member_id" in sent and data.owner_member_id is None:
        raise HTTPException(422, "A deal always has an owner")
    if deal["status"] in ("completed", "cancelled"):
        raise conflict("This deal is closed")
    owner = data.owner_member_id if "owner_member_id" in sent else deal["owner_member_id"]
    backup = data.backup_owner_member_id if "backup_owner_member_id" in sent else deal["backup_owner_member_id"]
    if owner == backup:
        raise conflict("The backup must be a different person from the owner")
    members = active_members(conn, deal["org_id"], (owner, backup))
    conn.execute("UPDATE deals SET owner_member_id=%s,backup_owner_member_id=%s,updated_at=now() WHERE id=%s",
                 (owner, backup, deal_id))
    affected = []
    for role, old, new in (("owner", deal["owner_member_id"], owner),
                           ("backup_owner", deal["backup_owner_member_id"], backup)):
        if old == new:
            continue
        conn.execute("""
            UPDATE deal_participants SET removed_at=now() WHERE deal_id=%s AND participant_role=%s AND removed_at IS NULL
            """, (deal_id, role))
        if new:
            conn.execute("""
                INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id,added_by_user_id)
                VALUES (%s,%s,'brand',%s,%s,%s)
                """, (deal_id, members[new]["user_id"], role, new, uid))
            affected.append(members[new]["user_id"])
        if old:
            affected += [r["user_id"] for r in conn.execute("SELECT user_id FROM org_members WHERE id=%s", (old,))]
    notify(conn, [u for u in affected if u != uid], "deal.owner_changed", "Deal ownership changed",
           body=deal["title"], org_id=deal["org_id"], entity_type="deal", entity_id=deal_id, deal_id=deal_id,
           deep_link=link(deal))
    audit(conn, uid, "deal.owner_changed", "deal", deal_id, org_id=deal["org_id"], deal_id=deal_id,
          metadata={**INTERNAL, "owner": str(owner), "backup": str(backup) if backup else None})
    return deal_summary(load_deal(conn, deal_id))


@router.post("/deals/{deal_id}/participants", status_code=201)
def add_participant(deal_id: UUID, data: ParticipantInput, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    need_org(conn, uid, deal, "participants_edit")
    if data.role not in room_settings(conn)["assignable_participant_roles"]:
        raise HTTPException(422, "This role cannot be assigned here")
    if deal["status"] in ("completed", "cancelled"):
        raise conflict("This deal is closed")
    member = active_members(conn, deal["org_id"], [data.member_id])[data.member_id]
    if conn.execute("""
        SELECT 1 FROM deal_participants WHERE deal_id=%s AND user_id=%s AND participant_role=%s AND removed_at IS NULL
        """, (deal_id, member["user_id"], data.role)).fetchone():
        raise conflict("This person already has that role on the deal")
    row = conn.execute("""
        INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id,added_by_user_id)
        VALUES (%s,%s,'brand',%s,%s,%s) RETURNING id,participant_role::text AS role,org_member_id,added_at
        """, (deal_id, member["user_id"], data.role, data.member_id, uid)).fetchone()
    notify(conn, [member["user_id"]] if member["user_id"] != uid else [], "deal.participant_added",
           f"You were added to a deal as {data.role}", body=deal["title"], org_id=deal["org_id"],
           entity_type="deal", entity_id=deal_id, deal_id=deal_id, deep_link=link(deal))
    audit(conn, uid, "deal.participant_added", "deal", deal_id, org_id=deal["org_id"], deal_id=deal_id,
          metadata={**INTERNAL, "role": data.role, "member_id": str(data.member_id)})
    return row


@router.delete("/deals/{deal_id}/participants/{participant_id}")
def remove_participant(deal_id: UUID, participant_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    need_org(conn, uid, deal, "participants_edit")
    row = conn.execute("""
        SELECT id,participant_role::text AS role FROM deal_participants
        WHERE id=%s AND deal_id=%s AND party='brand' AND removed_at IS NULL FOR UPDATE
        """, (participant_id, deal_id)).fetchone()
    if row is None:
        raise missing()
    if row["role"] not in room_settings(conn)["assignable_participant_roles"]:
        raise conflict("Change the owner or backup from the owner control")
    conn.execute("UPDATE deal_participants SET removed_at=now() WHERE id=%s", (participant_id,))
    audit(conn, uid, "deal.participant_removed", "deal", deal_id, org_id=deal["org_id"], deal_id=deal_id,
          metadata={**INTERNAL, "role": row["role"]})
    return {"removed": True}


@router.post("/deals/{deal_id}/cancel")
def cancel_deal(deal_id: UUID, data: Cancel, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    need_org(conn, uid, deal, "deal_cancel")
    if deal["status"] not in CANCELLABLE:
        raise conflict("A deal can be cancelled only before it becomes active")
    reason = require_reason(room_settings(conn), data.reason)
    if conn.execute("""
        SELECT 1 FROM payment_holds WHERE deal_id=%s AND status NOT IN ('failed','cancelled','refunded')
        """, (deal_id,)).fetchone():
        raise conflict("Refund the protected hold before cancelling")
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    consume_step_up(conn, uid, data.step_up_event_id, "security_change", "deal", deal_id)
    versions = conn.execute("""
        SELECT v.id FROM contract_versions v WHERE v.deal_id=%s AND v.status::text=ANY(%s)
        AND NOT EXISTS (SELECT 1 FROM contract_signatures s WHERE s.version_id=v.id) FOR UPDATE
        """, (deal_id, list(OPEN_VERSIONS))).fetchall()
    ids = [v["id"] for v in versions]
    if ids:
        conn.execute("UPDATE contract_change_requests SET status='withdrawn' WHERE version_id=ANY(%s) AND status='open'",
                     (ids,))
        conn.execute("""
            UPDATE approval_requests SET status='cancelled',decided_at=now()
            WHERE subject_type='contract_version' AND subject_id=ANY(%s) AND status='pending'
            """, (ids,))
        conn.execute("UPDATE contract_versions SET status='withdrawn' WHERE id=ANY(%s)", (ids,))
    conn.execute("UPDATE deals SET status='cancelled',cancel_reason=%s,updated_at=now() WHERE id=%s",
                 (reason, deal_id))
    fee = conn.execute("""
        SELECT cancellation_fee_percent FROM contract_versions WHERE id=%s
        """, (deal["signed_version_id"] or deal["current_version_id"],)).fetchone() \
        if deal["signed_version_id"] or deal["current_version_id"] else None
    creator = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (deal["creator_id"],)).fetchone()
    notify(conn, [creator["owner_user_id"]], "deal.cancelled", "A deal was cancelled", body=deal["title"],
           creator_id=deal["creator_id"], entity_type="deal", entity_id=deal_id, deal_id=deal_id,
           deep_link=f"/creator/deals/{deal_id}")
    audit(conn, uid, "deal.cancelled", "deal", deal_id, org_id=deal["org_id"], deal_id=deal_id,
          metadata={"reason": reason})
    return {**deal_summary(load_deal(conn, deal_id)),
            "cancellation_fee_percent": fee["cancellation_fee_percent"] if fee else None}


@router.get("/deals/{deal_id}/activity")
def activity(deal_id: UUID, ctx: Context, limit: int | None = Query(None, ge=1, le=200),
             offset: int = Query(0, ge=0)):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, _ = deal_access(conn, uid, deal, k.CREATOR_DEALS_ACTIVITY_VIEW, k.ORG_DEALS_ACTIVITY_VIEW)
    if party == "brand":
        need_org(conn, uid, deal, "activity_view")
    limit = limit or room_settings(conn)["activity_page_size"]
    rows = conn.execute("""
        SELECT a.id,a.occurred_at,a.action,a.entity_type,a.entity_id,a.actor_capacity::text AS actor_capacity,
            u.full_name AS actor_name,a.metadata
        FROM audit_log a LEFT JOIN users u ON u.id=a.actor_user_id
        WHERE a.deal_id=%s AND (%s OR NOT COALESCE((a.metadata->>'internal')::boolean,false)
            AND a.action LIKE ANY (SELECT unnest(creator_activity_actions) FROM deal_room_settings))
        ORDER BY a.occurred_at DESC,a.id DESC LIMIT %s OFFSET %s
        """, (deal_id, party == "brand", limit, offset)).fetchall()
    if party != "brand":
        for row in rows:
            row["metadata"] = {}
    return {"activity": rows}
