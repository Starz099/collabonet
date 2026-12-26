"""Owner-only actions: transfer ownership and close the company (flow v3, 10.19).

Both need the company owner and a fresh step-up verification. What blocks a close is listed in
company_close_blockers (migration 0020).
"""
from uuid import UUID

from fastapi import APIRouter, HTTPException

from modules.rbac import keys as k
from modules.workspace.access import Context, conflict, missing, require_org
from modules.workspace.common import audit, consume_step_up, membership
from modules.workspace.schemas import Input
from modules.workspace.team_admin import lock_team, require_proof

from .common import emit

router = APIRouter(prefix="/api/v1/organizations/{org_id}/owner", tags=["company owner"])


class TransferInput(Input):
    new_owner_member_id: UUID
    confirm_name: str
    previous_owner_role_id: UUID | None = None
    step_up_event_id: UUID | None = None


class CloseInput(Input):
    confirm_name: str
    reason: str | None = None
    step_up_event_id: UUID | None = None


def require_owner(conn, uid, org_id, key, **options):
    grant = require_org(conn, uid, org_id, key, **options)
    if not grant["owner"]:
        raise missing()
    return grant


def blockers(conn, org_id):
    return [{"key": b["key"], "label": b["label"],
             "count": conn.execute("SELECT fn_close_blocker_count(%s,%s) AS n", (org_id, b["key"])).fetchone()["n"]}
            for b in conn.execute("SELECT * FROM company_close_blockers ORDER BY sort_order").fetchall()]


def company_name(conn, org_id):
    return conn.execute("SELECT name FROM organizations WHERE id=%s", (org_id,)).fetchone()["name"]


def check_name(conn, org_id, typed):
    if typed.strip().casefold() != company_name(conn, org_id).strip().casefold():
        raise HTTPException(422, "Type the company name exactly to confirm.")


@router.get("")
def owner_panel(org_id: UUID, ctx: Context):
    conn, uid = ctx
    require_owner(conn, uid, org_id, k.ORG_OWNER_OWNERSHIP_TRANSFER, step_up_gap=True)
    me = membership(conn, uid, org_id)
    candidates = conn.execute("""
        SELECT m.id AS member_id, u.full_name AS name, m.job_title FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.status='active' AND m.id<>%s AND u.status='active' AND u.deleted_at IS NULL
          AND u.account_kind <> 'company_staff' ORDER BY u.full_name, m.id
        """, (org_id, me["id"])).fetchall()
    roles = conn.execute("SELECT id,name FROM org_roles WHERE org_id=%s AND archived_at IS NULL ORDER BY name", (org_id,)).fetchall()
    return {"company_name": company_name(conn, org_id), "candidates": candidates, "roles": roles,
            "blockers": blockers(conn, org_id)}


@router.post("/transfer")
def transfer_ownership(org_id: UUID, data: TransferInput, ctx: Context):
    conn, uid = ctx
    require_owner(conn, uid, org_id, k.ORG_OWNER_OWNERSHIP_TRANSFER, step_up_gap=True)
    require_proof(data)
    check_name(conn, org_id, data.confirm_name)
    lock_team(conn, org_id)
    me = membership(conn, uid, org_id)
    target = conn.execute("""
        SELECT m.id, m.user_id, u.full_name, u.account_kind FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (org_id, data.new_owner_member_id)).fetchone()
    if target is None:
        raise missing()
    if target["id"] == me["id"]:
        raise HTTPException(422, "Choose someone other than yourself.")
    if target["account_kind"] == "company_staff":
        raise HTTPException(422, "A staff account cannot own the company. Choose a person with their own sign-in.")
    role = None
    if data.previous_owner_role_id:
        role = conn.execute("SELECT id,name FROM org_roles WHERE id=%s AND org_id=%s AND archived_at IS NULL",
                            (data.previous_owner_role_id, org_id)).fetchone()
        if role is None:
            raise missing()
    proof = consume_step_up(conn, uid, data.step_up_event_id, "owner_change", "organization", org_id)
    conn.execute("UPDATE organizations SET owner_user_id=%s, updated_at=now() WHERE id=%s", (target["user_id"], org_id))
    conn.execute("""
        INSERT INTO org_member_authority(org_id,member_id,is_authorized_signatory,is_funder,
            approval_limit,signing_limit,release_limit,spend_limit)
        VALUES (%s,%s,true,true,NULL,NULL,NULL,NULL)
        ON CONFLICT (member_id) DO UPDATE SET
            is_authorized_signatory=true,is_funder=true,approval_limit=NULL,signing_limit=NULL,
            release_limit=NULL,spend_limit=NULL,updated_at=now()
        """, (org_id, target["id"]))
    conn.execute("""
        INSERT INTO org_member_authority(org_id,member_id,is_authorized_signatory,is_funder,
            approval_limit,signing_limit,release_limit,spend_limit)
        VALUES (%s,%s,false,false,0,0,0,0)
        ON CONFLICT (member_id) DO UPDATE SET
            is_authorized_signatory=false,is_funder=false,approval_limit=0,signing_limit=0,
            release_limit=0,spend_limit=0,updated_at=now()
        """, (org_id, me["id"]))
    if role:
        conn.execute("""
            INSERT INTO org_member_roles(org_id,member_id,role_id,granted_by_member_id,step_up_event_id)
            VALUES (%s,%s,%s,%s,%s)
            """, (org_id, me["id"], role["id"], target["id"], proof["id"]))
    audit(conn, uid, "org.ownership_transferred", "organization", org_id, org_id=org_id,
          metadata={"new_owner_member_id": str(target["id"]), "new_owner": target["full_name"],
                    "previous_owner_role": role["name"] if role else None})
    emit(conn, "ownership.transferred", org_id, owners=[me["id"], target["id"]], entity_type="organization",
         entity_id=org_id, payload={"subject": f"{target['full_name']} is now the owner of {company_name(conn, org_id)}."})
    return {"owner_member_id": target["id"], "owner_name": target["full_name"]}


@router.post("/close")
def close_company(org_id: UUID, data: CloseInput, ctx: Context):
    conn, uid = ctx
    require_owner(conn, uid, org_id, k.ORG_OWNER_COMPANY_CLOSE, step_up_gap=True)
    require_proof(data)
    check_name(conn, org_id, data.confirm_name)
    lock_team(conn, org_id)
    found = [b for b in blockers(conn, org_id) if b["count"] > 0]
    if found:
        raise HTTPException(409, {"code": "close_blocked", "blockers": found,
                                  "message": "Finish or cancel these before closing: "
                                             + ", ".join(f"{b['label'].lower()} ({b['count']})" for b in found) + "."})
    consume_step_up(conn, uid, data.step_up_event_id, "owner_change", "organization", org_id)
    changed = conn.execute("""
        UPDATE organizations SET status='closed', closed_at=now(), updated_at=now() WHERE id=%s AND status='active'
        """, (org_id,)).rowcount
    if not changed:
        raise conflict("This company is already closed.")
    audit(conn, uid, "org.closed", "organization", org_id, org_id=org_id,
          metadata={"reason": (data.reason or "").strip() or None})
    return {"status": "closed"}
