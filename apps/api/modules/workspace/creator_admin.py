"""Creator administration: manager invites, the payout account change and manager access requests."""
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, Field, StringConstraints

from modules.rbac import keys as k

from .access import Context, conflict, creator_grant, missing, require_creator
from .common import audit, consume_step_up
from .creator_team import PermissionKey, delegable_key, future, team_actor
from .network import team
from .schemas import Input, Note

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator administration"])
# pydantic's EmailStr needs the email-validator package, which the API does not ship: a shape check instead.
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
BankName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[^\x00]+$")]


def team_settings(conn, creator_id):
    """The creator's team defaults (creator_private_settings, migration 0008), created on first use."""
    conn.execute("INSERT INTO creator_private_settings(creator_id) VALUES (%s) ON CONFLICT (creator_id) DO NOTHING",
                 (creator_id,))
    return conn.execute("""
        SELECT access_grant_max_days, signing_currency::text AS signing_currency FROM creator_private_settings
        WHERE creator_id=%s
        """, (creator_id,)).fetchone()


ACCESS = """
SELECT r.id,p.key AS permission_key,p.description AS label,p.module,r.reason,d.id AS deal_id,d.title AS deal_title,
    r.status::text AS status,r.requested_by_user_id,u.full_name AS requested_by_name,r.created_at,r.decided_at,
    du.full_name AS decided_by_name,r.valid_until
FROM access_requests r JOIN users u ON u.id=r.requested_by_user_id
LEFT JOIN users du ON du.id=r.decided_by_user_id
LEFT JOIN permissions p ON p.id=r.permission_id
LEFT JOIN deals d ON d.id=r.resource_id AND r.resource_type='deal'"""
Cap = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class ManagerInvite(Input):
    email: Email
    role_id: UUID
    access_ends_at: AwareDatetime | None = None
    ask_me_first: bool = False
    delegated_signing_enabled: bool = False
    delegated_signing_cap: Cap | None = None


class PayoutChange(Input):
    bank_name: BankName
    account_last4: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}$")]
    step_up_event_id: UUID | None = None


class AccessRequest(Input):
    permission_key: PermissionKey
    deal_id: UUID | None = None
    reason: Note | None = None


class AccessDecision(Input):
    decision: Literal["approved", "denied"]
    valid_until: AwareDatetime | None = None
    note: Note | None = None


def xact_lock(conn, key):
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))


@router.post("/managers", status_code=201)
def invite_manager(creator_id: UUID, data: ManagerInvite, ctx: Context):
    conn, uid = ctx
    # Creator-only and step-up in the catalog; the invite endpoint does not ask for step-up yet.
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    if data.access_ends_at is not None:
        future(data.access_ends_at, "The access end date must be in the future.")
    if data.delegated_signing_enabled and data.delegated_signing_cap is None:
        raise HTTPException(422, "Set a signing cap before turning on delegated signing")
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
            invited_by_user_id,invite_expires_at,access_ends_at,ask_me_first,delegated_signing_enabled,
            delegated_signing_cap,delegated_signing_currency)
        VALUES (%s,%s,%s,'invited',%s,%s,now()+interval '7 days',%s,%s,%s,%s,
            CASE WHEN %s::numeric IS NULL THEN NULL ELSE %s END) RETURNING id
        """, (creator_id, data.email, token_hash, role["id"], uid, data.access_ends_at, data.ask_me_first,
              data.delegated_signing_enabled, data.delegated_signing_cap,
              data.delegated_signing_cap, team_settings(conn, creator_id)["signing_currency"])).fetchone()["id"]
    audit(conn, uid, "manager.invited", "creator_manager", manager_id, creator_id=creator_id,
          metadata={"role_id": str(role["id"]), "role": role["name"], "ask_me_first": data.ask_me_first,
                    "access_ends_at": data.access_ends_at.isoformat() if data.access_ends_at else None})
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
              (f"New payouts go to {data.bank_name} {mask} after a 48 hour cooling-off. "
               "If you did not make this change, secure your account now."), account["id"]))
    audit(conn, uid, "payout.changed", "creator_payout_account", account["id"], creator_id=creator_id,
          metadata=details)
    return team(creator_id, ctx)


@router.post("/access-requests", status_code=201)
def request_access(creator_id: UUID, data: AccessRequest, ctx: Context):
    """A manager asks for one delegable permission they lack, optionally for one deal."""
    conn, uid = ctx
    actor = team_actor(conn, uid, creator_id)
    if actor["owner"]:
        raise conflict("You already have full access.")
    permission = delegable_key(conn, data.permission_key)
    if data.deal_id and not conn.execute("SELECT 1 FROM deals WHERE id=%s AND creator_id=%s",
                                         (data.deal_id, creator_id)).fetchone():
        raise missing()
    if creator_grant(conn, uid, creator_id, data.permission_key, deal_id=data.deal_id):
        raise conflict("You already have this access.")
    xact_lock(conn, f"access:{creator_id}:{uid}")
    if conn.execute("""
        SELECT 1 FROM access_requests WHERE party='creator' AND creator_id=%s AND requested_by_user_id=%s
          AND status='pending' AND permission_id=%s AND resource_id IS NOT DISTINCT FROM %s
        """, (creator_id, uid, permission["id"], data.deal_id)).fetchone():
        raise conflict("You already asked for access to this.")
    request_id = conn.execute("""
        INSERT INTO access_requests(party,creator_id,requested_by_user_id,permission_id,resource_type,resource_id,reason)
        VALUES ('creator',%s,%s,%s,%s,%s,%s) RETURNING id
        """, (creator_id, uid, permission["id"], "deal" if data.deal_id else "workspace", data.deal_id,
              data.reason)).fetchone()["id"]
    conn.execute("""
        INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id,
            deep_link)
        VALUES (%s,'creator',%s,'access.requested','A manager asked for access',%s,'access_request',%s,'/creator/team')
        """, (actor["owner_user_id"], creator_id, f"{actor['user_name']} asked for: {permission['label']}",
              request_id))
    # No deal_id on the entry: the brand's audit lists every entry of its deals, and this is creator-internal.
    audit(conn, uid, "access.requested", "access_request", request_id, creator_id=creator_id,
          manager_id=actor["manager_id"],
          metadata={"permission_key": data.permission_key, "label": permission["label"],
                    "deal_id": str(data.deal_id) if data.deal_id else None})
    return conn.execute(ACCESS + " WHERE r.id=%s", (request_id,)).fetchone()


@router.get("/access-requests")
def access_requests(creator_id: UUID, ctx: Context):
    """The creator sees every request; a manager sees only their own."""
    conn, uid = ctx
    actor = team_actor(conn, uid, creator_id)
    return {"requests": conn.execute(ACCESS + """
        WHERE r.party='creator' AND r.creator_id=%s AND (%s OR r.requested_by_user_id=%s)
        ORDER BY r.created_at DESC,r.id DESC
        """, (creator_id, actor["owner"], uid)).fetchall()}


@router.post("/access-requests/{request_id}/decision")
def decide_access_request(creator_id: UUID, request_id: UUID, data: AccessDecision, ctx: Context):
    """Creator only. Approving writes an expiring allow override for the permission (and deal) asked for."""
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_TEAM_MANAGERS_MANAGE, step_up_gap=True)
    request = conn.execute("""
        SELECT * FROM access_requests WHERE id=%s AND party='creator' AND creator_id=%s FOR UPDATE
        """, (request_id, creator_id)).fetchone()
    if request is None:
        raise missing()
    if request["status"] != "pending":
        raise conflict("This request was already answered.")
    if data.decision == "denied" and data.valid_until is not None:
        raise HTTPException(422, "An end date applies only when approving")
    manager = conn.execute("""
        SELECT id FROM creator_managers WHERE creator_id=%s AND manager_user_id=%s AND status='active'
          AND revoked_at IS NULL AND (access_ends_at IS NULL OR access_ends_at>now())
        """, (creator_id, request["requested_by_user_id"])).fetchone()
    override_id = None
    if data.decision == "approved":
        if data.valid_until is None:
            raise HTTPException(422, "Choose when this access ends")
        future(data.valid_until, "The end date must be in the future.")
        max_days = team_settings(conn, creator_id)["access_grant_max_days"]
        if data.valid_until > datetime.now(UTC) + timedelta(days=max_days):
            raise HTTPException(422, f"Access can be granted for at most {max_days} days")
        if request["permission_id"] is None:
            raise conflict("This request does not name a permission. Deny it and ask for a new one.")
        if manager is None:
            raise conflict("This person is no longer your manager.")
        if not conn.execute("SELECT is_delegable AND NOT owner_only AS ok FROM permissions WHERE id=%s",
                            (request["permission_id"],)).fetchone()["ok"]:
            raise conflict("Only you can do this. It cannot be delegated.")
        override_id = conn.execute("""
            INSERT INTO creator_manager_overrides(creator_id,manager_id,permission_id,effect,deal_id,valid_until,
                granted_by_user_id)
            VALUES (%s,%s,%s,'allow',%s,%s,%s) RETURNING id
            """, (creator_id, manager["id"], request["permission_id"],
                  request["resource_id"] if request["resource_type"] == "deal" else None, data.valid_until,
                  uid)).fetchone()["id"]
    conn.execute("""
        UPDATE access_requests SET status=%s,decided_by_user_id=%s,decided_at=now(),valid_until=%s WHERE id=%s
        """, (data.decision, uid, data.valid_until, request_id))
    label = conn.execute("SELECT description FROM permissions WHERE id=%s",
                         (request["permission_id"],)).fetchone() if request["permission_id"] else None
    conn.execute("""
        INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title,body,entity_type,entity_id,
            deep_link)
        VALUES (%s,'creator',%s,%s,%s,%s,'access_request',%s,'/creator/team')
        """, (request["requested_by_user_id"], creator_id, f"access.{data.decision}",
              "Access request approved" if data.decision == "approved" else "Access request declined",
              (label["description"] if label else request["reason"]) or None, request_id))
    audit(conn, uid, f"access.{data.decision}", "access_request", request_id, creator_id=creator_id,
          metadata={"override_id": str(override_id) if override_id else None, "note": data.note,
                    "valid_until": data.valid_until.isoformat() if data.valid_until else None,
                    "manager_id": str(manager["id"]) if manager else None})
    return conn.execute(ACCESS + " WHERE r.id=%s", (request_id,)).fetchone()