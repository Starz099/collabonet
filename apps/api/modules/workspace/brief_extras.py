"""Briefs, company side: detail, duplicate, delete a draft, file attachments and the applicant shortlist.

Each endpoint applies its own sub-permission from modules/rbac/keys.py (org.briefs.*). Files use the
quarantine upload flow of uploads.py with the `brief_attachment` purpose; the per-brief file count is the
`brief_attachments_per_brief` row of module_limits.
"""
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field

from modules.rbac import keys as k

from . import uploads
from .access import Context, conflict, missing, org_grant, require_org
from .campaigns import APPLICATION, campaign_grant, load_brief, read_brief
from .common import audit, membership
from .discover_lists import limits
from .schemas import Input

router = APIRouter(prefix="/api/v1", tags=["brief extras"])
PURPOSE = "brief_attachment"


class AttachIn(Input):
    file_id: UUID


class ShortlistIn(Input):
    shortlisted: bool = True


class DeleteIn(Input):
    reason: str | None = Field(None, max_length=240)


def can_view_budget(conn, uid, org_id, brief):
    return bool(org_grant(conn, uid, org_id, k.ORG_BRIEFS_BUDGET_VIEW, branch=brief["branch_id"],
                          owners=(brief["owner_member_id"],)))


def hide_budget(conn, uid, org_id, brief):
    if not can_view_budget(conn, uid, org_id, brief):
        brief["budget_amount"] = brief["budget_cap"] = None
    return brief


def visible_brief(conn, uid, org_id, brief_id):
    brief = load_brief(conn, org_id, brief_id)
    if not campaign_grant(conn, uid, org_id, "briefs", brief["branch_id"], brief["owner_member_id"]):
        raise missing()
    return brief


def attachments_of(conn, brief_id):
    return conn.execute("""
        SELECT f.id,f.original_name AS name,f.mime_type,f.size_bytes,f.scan_status::text AS scan_status,a.created_at
        FROM brief_attachments a JOIN files f ON f.id=a.file_id WHERE a.brief_id=%s ORDER BY a.created_at,f.id
        """, (brief_id,)).fetchall()


def draft_only(brief):
    if brief["status"] != "draft":
        raise conflict("Only a draft brief can be changed this way")


def editable_draft(conn, uid, org_id, brief_id, key):
    brief = load_brief(conn, org_id, brief_id, lock=True)
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, key, branch=brief["branch_id"], owners=(brief["owner_member_id"],))
    draft_only(brief)
    if brief["approval_request_id"] and conn.execute(
            "SELECT 1 FROM approval_requests WHERE id=%s AND status='pending'", (brief["approval_request_id"],)).fetchone():
        raise conflict("This draft is waiting for approval")
    return brief, member


@router.get("/organizations/{org_id}/briefs/{brief_id}")
def brief_detail(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    visible_brief(conn, uid, org_id, brief_id)
    row = hide_budget(conn, uid, org_id, read_brief(conn, brief_id))
    row["attachments"] = attachments_of(conn, brief_id)
    row["attachment_limit"] = limits(conn, "briefs")["brief_attachments_per_brief"]
    row["applicant_count"] = conn.execute("SELECT count(*) AS n FROM applications WHERE brief_id=%s",
                                          (brief_id,)).fetchone()["n"]
    row["can"] = {name: bool(org_grant(conn, uid, org_id, key, branch=row["branch_id"], owners=(row["owner_member_id"],)))
                  for name, key in (("edit", k.ORG_BRIEFS_DRAFT_EDIT), ("edit_budget", k.ORG_BRIEFS_DRAFT_EDIT_BUDGET),
                                    ("attach", k.ORG_BRIEFS_DRAFT_ATTACH_FILES),
                                    ("duplicate", k.ORG_BRIEFS_DRAFT_DUPLICATE), ("delete", k.ORG_BRIEFS_DRAFT_DELETE),
                                    ("publish", k.ORG_BRIEFS_BRIEF_PUBLISH), ("close", k.ORG_BRIEFS_BRIEF_CLOSE),
                                    ("shortlist", k.ORG_BRIEFS_APPLICANTS_SHORTLIST))}
    return row


@router.post("/organizations/{org_id}/briefs/{brief_id}/duplicate", status_code=201)
def duplicate_brief(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    source = visible_brief(conn, uid, org_id, brief_id)
    member = membership(conn, uid, org_id)
    grant = require_org(conn, uid, org_id, k.ORG_BRIEFS_DRAFT_DUPLICATE, branch=source["branch_id"],
                        owners=(source["owner_member_id"],))
    # The copy is the caller's own draft, capped by the caller's approval limit like any new draft.
    # Owners have no limits (and nobody above them to approve).
    cap = source["budget_amount"] if grant["owner"] or member["approval_limit"] is None else member["approval_limit"]
    new_id = conn.execute("""
        INSERT INTO briefs(org_id,branch_id,owner_member_id,title,description,budget_amount,budget_cap,currency,
            deadline,min_followers,required_creator_count,compensation,location_mode,location_city,language)
        SELECT org_id,branch_id,%s,left(title,112) || ' (copy)',description,budget_amount,%s,currency,deadline,
               min_followers,required_creator_count,compensation,location_mode,location_city,language FROM briefs WHERE id=%s RETURNING id
        """, (member["id"], cap, brief_id)).fetchone()["id"]
    conn.execute("INSERT INTO brief_platforms(brief_id,platform) SELECT %s,platform FROM brief_platforms WHERE brief_id=%s",
                 (new_id, brief_id))
    conn.execute("INSERT INTO brief_genres(brief_id,genre_id) SELECT %s,genre_id FROM brief_genres WHERE brief_id=%s",
                 (new_id, brief_id))
    conn.execute("""
        INSERT INTO brief_deliverables(brief_id,position,title,platform,format,quantity,due_at,acceptance_criteria)
        SELECT %s,position,title,platform,format,quantity,due_at,acceptance_criteria FROM brief_deliverables WHERE brief_id=%s
        """, (new_id, brief_id))
    audit(conn, uid, "brief.duplicated", "brief", new_id, org_id=org_id, metadata={"from": str(brief_id)})
    return read_brief(conn, new_id)


@router.delete("/organizations/{org_id}/briefs/{brief_id}")
def delete_draft(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    brief, _member = editable_draft(conn, uid, org_id, brief_id, k.ORG_BRIEFS_DRAFT_DELETE)
    if conn.execute("""
            SELECT 1 FROM applications WHERE brief_id=%s UNION ALL SELECT 1 FROM invitations WHERE brief_id=%s LIMIT 1
            """, (brief_id, brief_id)).fetchone():
        raise conflict("This brief already has applications or invitations")
    conn.execute("DELETE FROM briefs WHERE id=%s", (brief_id,))
    audit(conn, uid, "brief.deleted", "brief", brief_id, org_id=org_id, metadata={"title": brief["title"]})
    return {"deleted": True}


# ---------------------------------------------------------------- attachments
@router.get("/organizations/{org_id}/briefs/{brief_id}/attachments/rules")
def attachment_rules(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    brief = visible_brief(conn, uid, org_id, brief_id)
    require_org(conn, uid, org_id, k.ORG_BRIEFS_DRAFT_ATTACH_FILES, branch=brief["branch_id"],
                owners=(brief["owner_member_id"],))
    return {**uploads.purpose_rules(conn, PURPOSE), "per_brief": limits(conn, "briefs")["brief_attachments_per_brief"]}


@router.post("/organizations/{org_id}/briefs/{brief_id}/attachments/uploads", status_code=201)
def prepare_attachment(org_id: UUID, brief_id: UUID, data: uploads.UploadRequest, ctx: Context):
    conn, uid = ctx
    editable_draft(conn, uid, org_id, brief_id, k.ORG_BRIEFS_DRAFT_ATTACH_FILES)
    return uploads.prepare(conn, uid, PURPOSE, data, org_id=org_id)


@router.post("/organizations/{org_id}/briefs/{brief_id}/attachments/uploads/{file_id}/complete")
def complete_attachment(org_id: UUID, brief_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    editable_draft(conn, uid, org_id, brief_id, k.ORG_BRIEFS_DRAFT_ATTACH_FILES)
    return uploads.complete(conn, uid, file_id, PURPOSE, org_id=org_id)


@router.post("/organizations/{org_id}/briefs/{brief_id}/attachments", status_code=201)
def attach_file(org_id: UUID, brief_id: UUID, data: AttachIn, ctx: Context):
    conn, uid = ctx
    _brief, member = editable_draft(conn, uid, org_id, brief_id, k.ORG_BRIEFS_DRAFT_ATTACH_FILES)
    cap = limits(conn, "briefs")["brief_attachments_per_brief"]
    if conn.execute("SELECT count(*) AS n FROM brief_attachments WHERE brief_id=%s", (brief_id,)).fetchone()["n"] >= cap:
        raise conflict(f"A brief holds at most {cap} files")
    uploads.consume(conn, uid, data.file_id, PURPOSE, org_id=org_id)
    conn.execute("INSERT INTO brief_attachments(brief_id,file_id,attached_by_member_id) VALUES (%s,%s,%s)",
                 (brief_id, data.file_id, member["id"]))
    audit(conn, uid, "brief.file_attached", "brief", brief_id, org_id=org_id)
    return {"attachments": attachments_of(conn, brief_id)}


@router.delete("/organizations/{org_id}/briefs/{brief_id}/attachments/{file_id}")
def remove_attachment(org_id: UUID, brief_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    editable_draft(conn, uid, org_id, brief_id, k.ORG_BRIEFS_DRAFT_ATTACH_FILES)
    if not conn.execute("DELETE FROM brief_attachments WHERE brief_id=%s AND file_id=%s RETURNING 1",
                        (brief_id, file_id)).fetchone():
        raise missing()
    return {"attachments": attachments_of(conn, brief_id)}


@router.get("/organizations/{org_id}/briefs/{brief_id}/attachments/{file_id}/download")
def download_attachment(org_id: UUID, brief_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    visible_brief(conn, uid, org_id, brief_id)
    if not conn.execute("SELECT 1 FROM brief_attachments WHERE brief_id=%s AND file_id=%s", (brief_id, file_id)).fetchone():
        raise missing()
    return uploads.download_url(conn, file_id)


# ---------------------------------------------------------------- applicants
@router.get("/organizations/{org_id}/briefs/{brief_id}/applicants")
def applicants(org_id: UUID, brief_id: UUID, ctx: Context):
    conn, uid = ctx
    brief = load_brief(conn, org_id, brief_id)
    require_org(conn, uid, org_id, k.ORG_BRIEFS_APPLICANTS_VIEW, branch=brief["branch_id"],
                owners=(brief["owner_member_id"],), conditions=("view_only",))
    quotes = org_grant(conn, uid, org_id, k.ORG_BRIEFS_APPLICANTS_VIEW_QUOTES, branch=brief["branch_id"],
                       owners=(brief["owner_member_id"],))
    rows = conn.execute(APPLICATION + " WHERE a.brief_id=%s ORDER BY a.created_at,a.id", (brief_id,)).fetchall()
    shortlist = {r["id"]: r for r in conn.execute("""
        SELECT a.id,a.shortlisted_at,u.full_name AS shortlisted_by FROM applications a
        LEFT JOIN org_members m ON m.id=a.shortlisted_by_member_id LEFT JOIN users u ON u.id=m.user_id
        WHERE a.brief_id=%s""", (brief_id,)).fetchall()}
    for row in rows:
        row["shortlisted_at"] = shortlist[row["id"]]["shortlisted_at"]
        row["shortlisted_by"] = shortlist[row["id"]]["shortlisted_by"]
        if not quotes:
            row["proposed_rate"] = None
    return {"applicants": rows, "can_shortlist": bool(org_grant(
        conn, uid, org_id, k.ORG_BRIEFS_APPLICANTS_SHORTLIST, branch=brief["branch_id"], owners=(brief["owner_member_id"],),
        conditions=("own_briefs",)))}


@router.put("/organizations/{org_id}/applications/{application_id}/shortlist")
def shortlist_applicant(org_id: UUID, application_id: UUID, data: ShortlistIn, ctx: Context):
    conn, uid = ctx
    application = conn.execute("""
        SELECT a.id,a.status::text AS status,b.branch_id,b.owner_member_id FROM applications a
        JOIN briefs b ON b.id=a.brief_id WHERE a.id=%s AND a.org_id=%s FOR UPDATE OF a
        """, (application_id, org_id)).fetchone()
    if application is None:
        raise missing()
    member = membership(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_BRIEFS_APPLICANTS_SHORTLIST, branch=application["branch_id"],
                owners=(application["owner_member_id"],), conditions=("own_briefs",))
    if application["status"] != "applied":
        raise conflict("Only a waiting application can be shortlisted")
    conn.execute("""
        UPDATE applications SET shortlisted_at=CASE WHEN %s THEN now() END,
               shortlisted_by_member_id=CASE WHEN %s THEN %s::uuid END WHERE id=%s
        """, (data.shortlisted, data.shortlisted, member["id"], application_id))
    audit(conn, uid, "application.shortlisted" if data.shortlisted else "application.unshortlisted",
          "application", application_id, org_id=org_id)
    return conn.execute(APPLICATION + " WHERE a.id=%s", (application_id,)).fetchone() | {"shortlisted": data.shortlisted}

