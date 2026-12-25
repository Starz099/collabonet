from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from psycopg import Connection, IntegrityError, OperationalError

from core.security import subject
from modules.accounts.router import identity
from modules.messaging.repository import connection


def request_context(sub: Annotated[str, Depends(subject)]) -> Iterator[tuple[Connection, UUID]]:
    try:
        with connection() as conn:
            user = identity(conn, sub)
            if user is None:
                raise HTTPException(403, "Account setup is required")
            conn.execute("SET LOCAL TIME ZONE 'UTC'")
            yield conn, user["id"]
    except IntegrityError:
        raise HTTPException(409, "The operation conflicts with the current record or workflow state") from None
    except OperationalError:
        raise HTTPException(503, "Database is temporarily unavailable") from None


Context = Annotated[tuple[Connection, UUID], Depends(request_context, scope="function")]


def missing():
    return HTTPException(404, "Resource unavailable")


def conflict(message):
    return HTTPException(409, message)


def brand_grant(conn, user_id, org_id, key, *, branch=None, owners=(), collection=False,
                conditions=(), flag=None, limit=None, step_up=False):
    """Evaluate role grants against the actual resource context, with explicit denies."""
    grants = conn.execute("""
        SELECT v.*, m.home_branch_id, a.is_authorized_signatory, a.approval_limit, a.signing_limit, a.member_id AS authority_member_id
        FROM v_org_member_permissions v
        JOIN organizations o ON o.id=v.org_id AND o.status='active'
        JOIN org_members m ON m.id=v.member_id
        LEFT JOIN org_member_authority a ON a.member_id=m.id
        LEFT JOIN org_branches b ON b.id=v.role_branch_id AND b.org_id=v.org_id
        WHERE v.user_id=%s AND v.org_id=%s AND v.permission_key=%s
          AND (v.role_branch_id IS NULL OR b.status='active')
        ORDER BY (v.role_branch_id IS NULL) DESC, v.role_branch_id NULLS FIRST,
            (v.condition_key IS NULL) DESC, (v.limit_kind IS NULL) DESC, v.role_name
        """, (user_id, org_id, key)).fetchall()
    for grant in grants:
        role_branch = grant["role_branch_id"]
        target_branch = (role_branch if collection else branch)
        if role_branch and target_branch != role_branch:
            continue
        if grant["scope"] == "branch" and not role_branch:
            continue
        if grant["scope"] == "own" and grant["member_id"] not in owners:
            continue
        if grant["scope"] not in ("organization", "branch", "own"):
            continue
        if grant["condition_key"] is not None and grant["condition_key"] not in conditions:
            continue
        if (grant["requires_flag"] not in (None, flag) or grant["limit_kind"] not in (None, limit)
                or (grant["requires_step_up"] and not step_up)):
            continue
        if conn.execute("""
            SELECT 1 FROM org_member_permission_overrides x JOIN permissions p ON p.id=x.permission_id
            WHERE x.member_id=%s AND p.key=%s AND x.effect='deny'
              AND (x.valid_until IS NULL OR x.valid_until>now())
              AND (x.branch_id IS NULL OR x.branch_id=%s)
            """, (grant["member_id"], key, target_branch)).fetchone():
            continue
        return grant
    return None


def require_brand(*args, **kwargs):
    grant = brand_grant(*args, **kwargs)
    if grant is None:
        raise missing()
    return grant


def creator_grant(conn, user_id, creator_id, key, *, deal_id=None, item_key=None, step_up=False):
    creator = conn.execute("""
        SELECT c.id, c.owner_user_id FROM creators c JOIN users u ON u.id=c.owner_user_id
        WHERE c.id=%s AND c.status='active' AND u.status='active' AND u.deleted_at IS NULL
        """, (creator_id,)).fetchone()
    if creator is None:
        return None
    if creator["owner_user_id"] == user_id:
        return {**creator, "manager_id": None, "ask_me_first": False}
    manager = conn.execute("""
        SELECT cm.id AS manager_id, cm.ask_me_first, cm.delegated_signing_enabled,
               cm.delegated_signing_cap, cm.delegated_signing_currency
        FROM creator_managers cm
        JOIN creator_roles r ON r.id=cm.role_id AND r.archived_at IS NULL
          AND (r.creator_id IS NULL OR r.creator_id=cm.creator_id)
        JOIN permissions p ON p.key=%s AND p.side='creator' AND p.is_delegable
        WHERE cm.creator_id=%s AND cm.manager_user_id=%s AND cm.status='active'
          AND cm.revoked_at IS NULL AND (NOT p.requires_step_up OR %s)
          AND (EXISTS (SELECT 1 FROM creator_role_permissions rp WHERE rp.role_id=r.id AND rp.permission_id=p.id)
            OR EXISTS (SELECT 1 FROM creator_manager_overrides x WHERE x.manager_id=cm.id
              AND x.permission_id=p.id AND x.effect='allow' AND (x.valid_until IS NULL OR x.valid_until>now())
              AND (x.deal_id IS NULL OR x.deal_id=%s) AND (x.item_key IS NULL OR x.item_key=%s)
              AND x.cap_amount IS NULL))
          AND NOT EXISTS (SELECT 1 FROM creator_manager_overrides x WHERE x.manager_id=cm.id
            AND x.permission_id=p.id AND x.effect='deny' AND (x.valid_until IS NULL OR x.valid_until>now())
            AND (x.deal_id IS NULL OR x.deal_id=%s) AND (x.item_key IS NULL OR x.item_key=%s))
        """, (key, creator_id, user_id, step_up, deal_id, item_key, deal_id, item_key)).fetchone()
    return {**creator, **manager} if manager else None


def require_creator(*args, **kwargs):
    grant = creator_grant(*args, **kwargs)
    if grant is None:
        raise missing()
    return grant
