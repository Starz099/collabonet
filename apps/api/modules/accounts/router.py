"""Identity and workspace onboarding. Never accept client-supplied role grants."""
from typing import Literal
from uuid import uuid4
import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from core.security import subject
from modules.messaging.repository import connection, account

router = APIRouter(prefix="/api/v1/account", tags=["account"])


def identity(c, sub):
    row = c.execute("SELECT id, full_name, status, deleted_at FROM users WHERE neon_auth_subject=%s", (sub,)).fetchone()
    if row and (row["status"] != "active" or row["deleted_at"]):
        raise HTTPException(403, "Account disabled. Contact support.")
    return row


@router.get("")
def current_account(sub=Depends(subject)):
    with connection() as c:
        row = identity(c, sub)
        if row is None:
            return {"state": "onboarding", "user": None, "subject": sub}
        return {"state": "ready", "subject": sub, "user": account(c, {"id":row["id"],"full_name":row["full_name"]})}


class Onboarding(BaseModel):
    persona: Literal["brand", "creator"]
    name: str = Field(min_length=2, max_length=120)
    model_config = {"extra": "forbid"}


@router.post("/onboard", status_code=201)
def onboard(data: Onboarding, sub=Depends(subject)):
    name = data.name.strip()
    if len(name) < 2:
        raise HTTPException(422, "Enter a workspace name.")
    with connection() as c:
        # Serialize repeat signup by immutable provider subject.
        c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", ("onboard:"+sub,))
        existing = identity(c, sub)
        if existing:
            # Never grant a new role by retrying onboarding.
            return {"state":"ready","user":account(c,{"id":existing["id"],"full_name":existing["full_name"]})}
        # Provider identity is read from the trusted Neon Auth schema on this DB branch.
        # No email or subject supplied by the browser may link an existing account.
        if not c.execute("SELECT to_regclass('neon_auth.user') AS t").fetchone()["t"]:
            raise HTTPException(503, "Account provisioning is not configured on this database.")
        provider = c.execute('SELECT email, name, "emailVerified" AS verified FROM neon_auth."user" WHERE id::text=%s',(sub,)).fetchone()
        if not provider or not provider["verified"] or not provider["email"]:
            raise HTTPException(403, "Verify your email with the sign-in provider before creating a workspace.")
        if c.execute("SELECT 1 FROM users WHERE email=%s",(provider["email"],)).fetchone():
            raise HTTPException(409, "An existing account uses this email. Ask an administrator to link your identity.")
        try:
            row = c.execute("""INSERT INTO users(email,email_verified_at,full_name,status,signup_persona,onboarding_completed_at,neon_auth_subject,mfa_required)
               VALUES (%s,now(),%s,'active',%s,now(),%s,%s) RETURNING id,full_name""",
                (provider["email"],provider["name"] or name,data.persona,sub,data.persona=="brand")).fetchone()
            if data.persona == "creator":
                c.execute("INSERT INTO creators(owner_user_id,display_name,handle,is_discoverable) VALUES (%s,%s,%s,false)",
                          (row["id"],name,"creator-"+uuid4().hex))
            else:
                org=c.execute("INSERT INTO organizations(name,slug,created_by_user_id) VALUES (%s,%s,%s) RETURNING id",
                              (name,"brand-"+uuid4().hex,row["id"])).fetchone()["id"]
                c.execute("INSERT INTO org_settings(org_id) VALUES (%s)",(org,))
                branch=c.execute("INSERT INTO org_branches(org_id,name) VALUES (%s,'Main') RETURNING id",(org,)).fetchone()["id"]
                member=c.execute("INSERT INTO org_members(org_id,user_id,status,home_branch_id,joined_at) VALUES (%s,%s,'active',%s,now()) RETURNING id",
                                 (org,row["id"],branch)).fetchone()["id"]
                result=c.execute("INSERT INTO org_member_roles(org_id,member_id,role_id) SELECT %s,%s,id FROM org_roles WHERE system_key='owner' AND archived_at IS NULL",
                                 (org,member))
                if result.rowcount != 1:
                    raise HTTPException(503,"Workspace roles are not configured.")
                # No financial authority or signatory flags granted by onboarding.
                c.execute("INSERT INTO org_member_authority(org_id,member_id) VALUES (%s,%s)",(org,member))
            return {"state":"ready","user":account(c,row)}
        except psycopg.errors.UniqueViolation:
            raise HTTPException(409,"Account already exists. Retry or contact support.") from None
