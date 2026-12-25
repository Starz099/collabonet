from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AnyHttpUrl

from modules.messaging.repository import account
from modules.rbac import keys as k

from .access import Context, missing, require_org
from .schemas import Name, Note, Patch, ShortText, patch_row

router = APIRouter(prefix="/api/v1", tags=["users and organizations"])
USER = "id, email, full_name, display_name, locale, timezone"
ORG = "id, name, slug, base_currency, description, tagline, industry, website_url, verification_status"


class UserPatch(Patch):
    display_name: Name | None = None
    full_name: Name = None
    locale: Name = None
    timezone: Name = None


class OrganizationPatch(Patch):
    name: Name = None
    description: Note | None = None
    tagline: ShortText | None = None
    industry: Name | None = None
    website_url: AnyHttpUrl | None = None


@router.get("/users/me")
def get_user(ctx: Context):
    conn, uid = ctx
    return patch_row(conn, "users", uid, {}, USER)


@router.patch("/users/me")
def update_user(data: UserPatch, ctx: Context):
    conn, uid = ctx
    if data.timezone and not conn.execute("SELECT 1 FROM pg_timezone_names WHERE name=%s",
                                         (data.timezone,)).fetchone():
        raise HTTPException(422, "Use an IANA time zone")
    return patch_row(conn, "users", uid, data.changes(), USER)


@router.get("/organizations")
def organizations(ctx: Context):
    conn, uid = ctx
    workspaces = account(conn, {"id": uid})["workspaces"]
    grouped = {}
    for workspace in workspaces:
        if workspace["side"] != "brand":
            continue
        org = grouped.setdefault(workspace["id"], {
            "id": workspace["id"], "name": workspace["name"],
            "member_id": workspace["member_id"], "assignments": [],
        })
        org["assignments"].append({key: workspace[key] for key in (
            "role", "role_key", "branch_id", "branch", "permissions",
        )})
    return {"organizations": sorted(grouped.values(), key=lambda org: (org["name"], org["id"]))}


def organization_access(conn, uid, org_id):
    workspaces = account(conn, {"id": uid})["workspaces"]
    memberships = [w for w in workspaces if w["side"] == "brand" and w["id"] == org_id]
    if not memberships:
        raise missing()
    return memberships


@router.get("/organizations/{org_id}")
def organization(org_id: UUID, ctx: Context):
    conn, uid = ctx
    organization_access(conn, uid, org_id)
    return patch_row(conn, "organizations", org_id, {}, ORG)


@router.patch("/organizations/{org_id}")
def update_organization(org_id: UUID, data: OrganizationPatch, ctx: Context):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_PORTFOLIO_BASICS_EDIT)
    return patch_row(conn, "organizations", org_id, data.model_dump(mode="json", exclude_unset=True), ORG)


@router.get("/organizations/{org_id}/branches")
def branches(org_id: UUID, ctx: Context):
    conn, uid = ctx
    memberships = organization_access(conn, uid, org_id)
    ids = [w["branch_id"] for w in memberships if w["branch_id"]]
    return {"branches": conn.execute("""
        SELECT id, name, city, country, timezone FROM org_branches
        WHERE org_id=%s AND status='active' AND (%s OR id=ANY(%s::uuid[])) ORDER BY name, id
        """, (org_id, any(w["branch_id"] is None for w in memberships), ids)).fetchall()}


@router.get("/organizations/{org_id}/members")
def members(org_id: UUID, ctx: Context, branch_id: UUID | None = None,
            limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    conn, uid = ctx
    require_org(conn, uid, org_id, k.ORG_TEAM_MEMBERS_VIEW, branch=branch_id)
    return {"members": conn.execute("""
        SELECT m.id, u.full_name, m.job_title, m.home_branch_id
        FROM org_members m JOIN users u ON u.id=m.user_id
        WHERE m.org_id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
          AND (%s::uuid IS NULL OR m.home_branch_id=%s)
        ORDER BY u.full_name, m.id LIMIT %s OFFSET %s
        """, (org_id, branch_id, branch_id, limit, offset)).fetchall()}
