"""Creator administration: manager invites, the payout account change and manager access requests."""
import hashlib
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import StringConstraints

from modules.rbac import keys as k
from modules.rbac.legacy import OLD_FOR

from .access import Context, conflict, missing, require_creator
from .common import audit, consume_step_up
from .network import team
from .schemas import Input, Name, ShortText

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator administration"])
# pydantic's EmailStr needs the email-validator package, which the API does not ship: a shape check instead.
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
BankName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[^\x00]+$")]
# Locked items a manager can ask for, and the permission an approval would grant.
# Written as an allow override on the old key, which the engine counts for the new one (modules/rbac/legacy.py).
ACCESS_ITEMS = {"Contract terms": OLD_FOR[k.CREATOR_CONTRACTS_TERMS_VIEW], "Payments": OLD_FOR[k.CREATOR_MONEY_STATUS_VIEW],
                "Deliverables": OLD_FOR[k.CREATOR_MONEY_STATUS_VIEW], "Chat": OLD_FOR[k.CREATOR_INBOX_MESSAGES_READ]}
ACCESS = """
SELECT r.id,r.reason AS item,d.id AS deal_id,d.title AS deal_title,r.status::text AS status,
    u.full_name AS requested_by_name,r.created_at,r.decided_at,r.valid_until
FROM access_requests r JOIN users u ON u.id=r.requested_by_user_id
LEFT JOIN deals d ON d.id=r.resource_id AND r.resource_type='deal'"""


class ManagerInvite(Input):
    email: Email
    role_id: UUID


class PayoutChange(Input):
    bank_name: BankName
    account_last4: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}$")]
    step_up_event_id: UUID | None = None


class AccessRequest(Input):
    item: ShortText
    deal_id: UUID | None = None


def xact_lock(conn, key):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))


@router.post("/managers", status_code=201)
def invite_manager(creator_id: UUID, data: ManagerInvite, ctx: Context):
    conn, uid = ctx
    # Creator-only and step-up in the catalog; the invite endpoint does not ask for step-up yet.
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    xact_lock(conn, f"managers:{creator_id}")
    if conn.execute("SELECT 1 FROM users WHERE id=%s AND email=%s::citext", (uid, data.email)).fetchone():
        raise conflict("You cannot invite yourself.")
    if conn.execute("""
        SELECT 1 FROM creator_managers cm LEFT JOIN users u ON u.id=cm.manager_user_id
        WHERE cm.creator_id=%s AND cm.revoked_at IS NULL AND (cm.invited_email=%s::citext OR u.email=%s::citext)
        """, (creator_id, data.email, data.email)).fetchone():
        raise conflict("This person is already your manager or has a pending invite.")
    # Only the hash is kept. The token belongs in the invite email and is never returned by the API.
    token_hash = hashlib.sha256(secrets.token_urlsafe(32).encode()).digest()
    role = conn.execute("""
        SELECT id, name FROM creator_roles WHERE id=%s AND creator_id=%s AND archived_at IS NULL
        """, (data.role_id, creator_id)).fetchone()
    if role is None:
        raise missing()
    manager_id = conn.execute("""
        INSERT INTO creator_managers(creator_id,invited_email,invite_token_hash,status,role_id,
            invited_by_user_id,invite_expires_at)
        VALUES (%s,%s,%s,'invited',%s,%s,now()+interval '7 days') RETURNING id
        """, (creator_id, data.email, token_hash, role["id"], uid)).fetchone()["id"]
    audit(conn, uid, "manager.invited", "creator_manager", manager_id, creator_id=creator_id,
          metadata={"role_id": str(role["id"]), "role": role["name"]})
    return team(creator_id, ctx)


@router.post("/payout-account", status_code=201)
def change_payout_account(creator_id: UUID, data: PayoutChange, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_MONEY_PAYOUT_CHANGE, step_up=True)  # proof consumed below
    if data.step_up_event_id is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    xact_lock(conn, f"payout:{creator_id}")
    proof = consume_step_up(conn, uid, data.step_up_event_id, "payout_change", "creator", creator_id)
    # The old account stays (no longer primary): signed deals keep paying it. New contracts wait for the cooling-off.
    previous = conn.execute("""
        UPDATE creator_payout_accounts SET is_primary=false WHERE creator_id=%s AND is_primary AND disabled_at IS NULL
        RETURNING id,country,currency
        """, (creator_id,)).fetchone() or {}
    mask = "****" + data.account_last4
    account = conn.execute("""
        INSERT INTO creator_payout_accounts(creator_id,provider,provider_ref,holder_name,account_mask,country,currency,
            status,is_primary,created_by_user_id,step_up_event_id,usable_from)
        SELECT c.id,%s,%s,u.full_name,%s,%s,%s,'cooling_off',true,%s,%s,now()+interval '48 hours'
        FROM creators c JOIN users u ON u.id=c.owner_user_id WHERE c.id=%s
        RETURNING id,usable_from
        """, (data.bank_name, "demo_" + secrets.token_hex(8), mask, previous.get("country") or "IN",
              previous.get("currency") or "INR", uid, proof["id"], creator_id)).fetchone()
    details = {"payout_account_id": str(account["id"]), "account_mask": mask,
               "previous_payout_account_id": str(previous["id"]) if previous else None,
               "usable_from": account["usable_from"].isoformat()}
    conn.execute("INSERT INTO risk_alerts(creator_id,alert_type,details) VALUES (%s,'payout_change',%s)",
                 (creator_id, Jsonb(details)))
    conn.execute("""
        INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id,
            deep_link)
        VALUES (%s,'creator',%s,'payout.changed','Payout account changed',%s,'creator_payout_account',%s,'/creator/team')
        """, (actor["owner_user_id"], creator_id,
              f"New payouts go to {data.bank_name} {mask} after a 48 hour cooling-off. "
              "If you did not make this change, secure your account now.", account["id"]))
    audit(conn, uid, "payout.changed", "creator_payout_account", account["id"], creator_id=creator_id,
          metadata=details)
    return team(creator_id, ctx)


@router.post("/access-requests", status_code=201)
def request_access(creator_id: UUID, data: AccessRequest, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_DEALS_OVERVIEW_VIEW)
    if actor["manager_id"] is None:
        raise conflict("You already have full access.")
    if data.deal_id and not conn.execute("SELECT 1 FROM deals WHERE id=%s AND creator_id=%s",
                                         (data.deal_id, creator_id)).fetchone():
        raise missing()
    xact_lock(conn, f"access:{creator_id}:{uid}")
    if conn.execute("""
        SELECT 1 FROM access_requests WHERE party='creator' AND creator_id=%s AND requested_by_user_id=%s
          AND status='pending' AND reason=%s AND resource_id IS NOT DISTINCT FROM %s
        """, (creator_id, uid, data.item, data.deal_id)).fetchone():
        raise conflict("You already asked for access to this.")
    request_id = conn.execute("""
        INSERT INTO access_requests(party,creator_id,requested_by_user_id,permission_id,resource_type,resource_id,reason)
        VALUES ('creator',%s,%s,(SELECT id FROM permissions WHERE key=%s),%s,%s,%s) RETURNING id
        """, (creator_id, uid, ACCESS_ITEMS.get(data.item), "deal" if data.deal_id else "workspace", data.deal_id,
              data.item)).fetchone()["id"]
    # No deal_id on the entry: the brand's audit lists every entry of its deals, and this is creator-internal.
    audit(conn, uid, "access.requested", "access_request", request_id, creator_id=creator_id,
          manager_id=actor["manager_id"],
          metadata={"item": data.item, "deal_id": str(data.deal_id) if data.deal_id else None})
    return conn.execute(ACCESS + " WHERE r.id=%s", (request_id,)).fetchone()


@router.get("/access-requests")
def access_requests(creator_id: UUID, ctx: Context):
    """The creator sees every request; a manager sees only their own."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_DEALS_OVERVIEW_VIEW)
    return {"requests": conn.execute(ACCESS + """
        WHERE r.party='creator' AND r.creator_id=%s AND (%s::uuid IS NULL OR r.requested_by_user_id=%s)
        ORDER BY r.created_at DESC,r.id DESC
        """, (creator_id, actor["manager_id"], uid)).fetchall()}
