"""Local demo sign-in for the seeded personas. Disabled unless DEMO_AUTH=true (never in production).

The browser picks a seeded persona, the API signs a short-lived token for that persona's demo subject,
and every later request goes through the same token verification and permission checks as a real user.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from core.security import DEMO_PREFIX, demo_enabled, issue_demo_token, subject
from modules.messaging.repository import account, connection

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


def require_demo():
    if not demo_enabled():
        raise HTTPException(404, "Not found")


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1, max_length=60, pattern=r"^[a-z0-9-]+$")


class StepUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: Literal["contract_acceptance", "contract_signature", "fund_hold", "release_funds", "payout_change",
                     "role_change", "owner_change", "dispute_action", "review_submit"]
    entity_type: Literal["contract_version", "deal", "payment_release", "dispute", "creator", "org_member",
                         "organization"]
    entity_id: UUID


@router.get("/personas", dependencies=[Depends(require_demo)])
def personas():
    with connection() as conn:
        users = conn.execute("""
            SELECT id, full_name, email, substr(neon_auth_subject, %s) AS key FROM users
            WHERE neon_auth_subject LIKE %s AND status='active' AND deleted_at IS NULL
            ORDER BY full_name, id
            """, (len(DEMO_PREFIX) + 1, DEMO_PREFIX + "%")).fetchall()
        out = []
        for user in users:
            info = account(conn, {"id": user["id"], "full_name": user["full_name"]})
            workspaces = [{"id": w["id"], "name": w["name"], "side": w["side"], "role": w["role"],
                           "role_key": w["role_key"], "branch": w.get("branch")} for w in info["workspaces"]]
            if workspaces:
                out.append({"key": user["key"], "full_name": user["full_name"], "email": user["email"],
                            "workspaces": workspaces})
    return {"personas": out}


@router.post("/session", dependencies=[Depends(require_demo)])
def session(data: SessionRequest):
    sub = DEMO_PREFIX + data.key
    with connection() as conn:
        user = conn.execute("""
            SELECT id FROM users WHERE neon_auth_subject=%s AND status='active' AND deleted_at IS NULL
            """, (sub,)).fetchone()
    if user is None:
        raise HTTPException(404, "Unknown demo persona")
    token, expires = issue_demo_token(sub)
    return {"token": token, "expires_at": expires.isoformat(), "subject": sub}


@router.post("/step-up", status_code=201, dependencies=[Depends(require_demo)])
def step_up(data: StepUpRequest, sub: str = Depends(subject)):
    """Stand-in for the biometric or TOTP prompt: records a fresh, single-use verification."""
    if not sub.startswith(DEMO_PREFIX):
        raise HTTPException(403, "Demo verification is only available to demo personas")
    with connection() as conn:
        user = conn.execute("""
            SELECT id FROM users WHERE neon_auth_subject=%s AND status='active' AND deleted_at IS NULL
            """, (sub,)).fetchone()
        if user is None:
            raise HTTPException(403, "Account setup is required")
        row = conn.execute("""
            INSERT INTO step_up_events(user_id,purpose,method,entity_type,entity_id,succeeded,expires_at)
            VALUES (%s,%s,'totp',%s,%s,true,now()+interval '10 minutes') RETURNING id,expires_at
            """, (user["id"], data.purpose, data.entity_type, data.entity_id)).fetchone()
    return row
