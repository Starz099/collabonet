"""Company portfolio: edit as a draft, then publish (flow v3 sections 10.14 and 19.11).

Basics (name, tagline, ...) and logo or cover changes wait in org_portfolio_drafts. Sections (gallery, case studies,
branch sections) hold their unpublished text in `draft` and their unpublished media in rows with is_published=false.
Publishing applies everything at once. The kinds of section, their limits and the permission that edits each kind
are rows in portfolio_section_kinds. A case study that features a creator is published only after that creator consents.
"""
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field, StringConstraints

from modules.notify import holders, notify
from modules.rbac import keys as k

from . import uploads
from .access import Context, conflict, missing, org_grant, require_creator, require_org
from .common import audit, membership
from .schemas import Input, Name, Note, Patch, ShortText

router = APIRouter(prefix="/api/v1", tags=["company portfolio"])
PURPOSE = "portfolio_media"
BASICS = ("name", "tagline", "description", "industry", "company_size", "founded_year", "website_url", "hq_country")
FILES = ("logo_file_id", "cover_file_id")
EDIT_ANY = (k.ORG_PORTFOLIO_BASICS_EDIT, k.ORG_PORTFOLIO_MEDIA_EDIT, k.ORG_PORTFOLIO_BRANCH_SECTION_EDIT,
            k.ORG_PORTFOLIO_CASE_STUDIES_EDIT)
Website = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300, pattern=r"^https?://[^\s\x00]+$")]


class BasicsChanges(Patch):
    name: Name | None = None
    tagline: ShortText | None = None
    description: Note | None = None
    industry: Name | None = None
    company_size: Name | None = None
    founded_year: int | None = Field(None, ge=1800, le=2200)
    website_url: Website | None = None
    hq_country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    logo_file_id: UUID | None = None
    cover_file_id: UUID | None = None


class SectionInput(Input):
    kind: str
    branch_id: UUID | None = None
    title: Name
    body: Note | None = None
    creator_id: UUID | None = None


class SectionChanges(Patch):
    title: Name | None = None
    body: Note | None = None
    sort_order: int | None = Field(None, ge=0, le=1000)


class MediaInput(Input):
    file_id: UUID
    caption: ShortText | None = None


class Consent(Input):
    decision: Literal["granted", "declined"]


# ---------------------------------------------------------------- permissions
def draft_access(conn, uid, org_id):
    """Whoever can edit any part of the page can see its draft, even where the role lacks the separate view key."""
    return any(org_grant(conn, uid, org_id, key, collection=True)
               for key in (k.ORG_PORTFOLIO_DRAFT_VIEW, *EDIT_ANY))


def require_draft_access(conn, uid, org_id):
    if not draft_access(conn, uid, org_id):
        raise missing()


def kind_row(conn, kind):
    row = conn.execute("SELECT * FROM portfolio_section_kinds WHERE kind=%s", (kind,)).fetchone()
    if row is None:
        raise missing()
    return row


def may_edit(conn, uid, org_id, kind, branch_id):
    return org_grant(conn, uid, org_id, kind["edit_permission"],
                     branch=branch_id if kind["scope"] == "branch" else None) is not None


def abilities(conn, uid, org_id):
    kinds = conn.execute("SELECT * FROM portfolio_section_kinds ORDER BY sort_order").fetchall()
    branches = conn.execute("SELECT id,name FROM org_branches WHERE org_id=%s AND status='active' ORDER BY name",
                            (org_id,)).fetchall()
    listing = []
    for kind in kinds:
        row = {key: kind[key] for key in ("kind", "label", "scope", "max_sections", "max_media", "allows_creator")}
        row["edit_permission"] = kind["edit_permission"]
        row["branch_ids"] = ([b["id"] for b in branches if may_edit(conn, uid, org_id, kind, b["id"])]
                             if kind["scope"] == "branch" else [])
        row["can_edit"] = bool(row["branch_ids"]) if kind["scope"] == "branch" else may_edit(conn, uid, org_id, kind, None)
        listing.append(row)
    return {
        "basics": org_grant(conn, uid, org_id, k.ORG_PORTFOLIO_BASICS_EDIT) is not None,
        "media": org_grant(conn, uid, org_id, k.ORG_PORTFOLIO_MEDIA_EDIT) is not None,
        "publish": org_grant(conn, uid, org_id, k.ORG_PORTFOLIO_CHANGES_PUBLISH) is not None,
        "draft_view": draft_access(conn, uid, org_id),
    }, listing, branches


# ---------------------------------------------------------------- read model
def file_info(conn, file_ids):
    ids = [f for f in file_ids if f]
    if not ids:
        return {}
    return {r["id"]: r for r in conn.execute(
        "SELECT id,original_name AS name,mime_type,size_bytes,scan_status::text AS scan_status FROM files WHERE id=ANY(%s)",
        (ids,)).fetchall()}


def build(conn, org_id, draft):
    org = conn.execute("""
        SELECT id,name,tagline,description,industry,company_size,founded_year,website_url,hq_country,logo_file_id,
            cover_file_id,verification_status::text AS verification_status FROM organizations WHERE id=%s
        """, (org_id,)).fetchone()
    pending = conn.execute("SELECT changes,updated_at,last_published_at FROM org_portfolio_drafts WHERE org_id=%s",
                           (org_id,)).fetchone() or {"changes": {}, "updated_at": None, "last_published_at": None}
    changes = pending["changes"] if draft else {}
    basics = {key: changes.get(key, org[key]) for key in (*BASICS, *FILES)}
    for key in FILES:
        if isinstance(basics[key], str):
            basics[key] = UUID(basics[key])
    sections = conn.execute("""
        SELECT s.id,s.kind,s.branch_id,b.name AS branch,s.title,s.body,s.sort_order,s.is_published,s.removal_pending,
            s.draft,s.creator_id,c.display_name AS creator_name,s.consent_status,s.published_at
        FROM org_portfolio_sections s LEFT JOIN org_branches b ON b.id=s.branch_id
        LEFT JOIN creators c ON c.id=s.creator_id
        WHERE s.org_id=%s AND (%s OR s.is_published) ORDER BY s.sort_order,s.created_at,s.id
        """, (org_id, draft)).fetchall()
    media = conn.execute("""
        SELECT m.id,m.section_id,m.file_id,m.caption,m.sort_order,m.is_published,m.removal_pending
        FROM org_portfolio_media m JOIN org_portfolio_sections s ON s.id=m.section_id
        WHERE s.org_id=%s AND (%s OR m.is_published) ORDER BY m.sort_order,m.id
        """, (org_id, draft)).fetchall()
    files = file_info(conn, [m["file_id"] for m in media] + [basics["logo_file_id"], basics["cover_file_id"]])
    out_sections, changed = [], bool(changes)
    for section in sections:
        pending_draft = section["draft"] if draft else None
        state = ("new" if not section["is_published"] else "removed" if section["removal_pending"] and draft
                 else "changed" if pending_draft else "published")
        items = []
        for m in (x for x in media if x["section_id"] == section["id"]):
            item_state = "new" if not m["is_published"] else "removed" if m["removal_pending"] and draft else "published"
            changed = changed or item_state != "published"
            items.append({"id": m["id"], "file_id": m["file_id"], "caption": m["caption"], "sort_order": m["sort_order"],
                          "state": item_state, "file": files.get(m["file_id"])})
        changed = changed or state != "published"
        shown = {"title": section["title"], "body": section["body"], "sort_order": section["sort_order"],
                 **(pending_draft or {})}
        out_sections.append({
            "id": section["id"], "kind": section["kind"], "branch_id": section["branch_id"], "branch": section["branch"],
            **shown, "state": state, "media": items,
            "creator": {"id": section["creator_id"], "name": section["creator_name"],
                        "consent_status": section["consent_status"]} if section["creator_id"] else None})
    return {
        "basics": {**basics, "verification_status": org["verification_status"]},
        "logo": files.get(basics["logo_file_id"]), "cover": files.get(basics["cover_file_id"]),
        "sections": out_sections, "has_changes": changed, "last_published_at": pending["last_published_at"]}


@router.get("/organizations/{org_id}/portfolio")
def get_portfolio(org_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    can, kinds, branches = abilities(conn, uid, org_id)
    editor = can["draft_view"]
    view = build(conn, org_id, draft=editor)
    return {**view, "draft": editor, "can": can, "kinds": kinds, "branches": branches,
            "upload_rules": uploads.purpose_rules(conn, PURPOSE)}


# ---------------------------------------------------------------- basics
def attach_file(conn, uid, org_id, file_id):
    # A file already used by this portfolio (published or draft) can be chosen again.
    if conn.execute("""
            SELECT 1 FROM file_uploads WHERE file_id=%s AND org_id=%s AND purpose=%s AND consumed_at IS NOT NULL
            """, (file_id, org_id, PURPOSE)).fetchone():
        return
    uploads.consume(conn, uid, file_id, PURPOSE, org_id=org_id)


@router.patch("/organizations/{org_id}/portfolio/basics")
def edit_basics(org_id: UUID, data: BasicsChanges, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_draft_access(conn, uid, org_id)
    changes = data.changes()
    if any(key in changes for key in BASICS):
        require_org(conn, uid, org_id, k.ORG_PORTFOLIO_BASICS_EDIT)
    if any(key in changes for key in FILES):
        require_org(conn, uid, org_id, k.ORG_PORTFOLIO_MEDIA_EDIT)
    if changes.get("name", "x") is None:
        raise conflict("The company name cannot be empty")
    for key in FILES:
        if changes.get(key):
            attach_file(conn, uid, org_id, changes[key])
    current = conn.execute("SELECT changes FROM org_portfolio_drafts WHERE org_id=%s FOR UPDATE", (org_id,)).fetchone()
    merged = {**(current["changes"] if current else {}), **{key: (str(v) if isinstance(v, UUID) else v)
                                                              for key, v in changes.items()}}
    conn.execute("""
        INSERT INTO org_portfolio_drafts(org_id,changes,updated_by_member_id) VALUES (%s,%s,%s)
        ON CONFLICT (org_id) DO UPDATE SET changes=excluded.changes,updated_by_member_id=excluded.updated_by_member_id,
            updated_at=now()
        """, (org_id, Jsonb(merged), member["id"]))
    audit(conn, uid, "portfolio.basics_edited", "organization", org_id, org_id=org_id, metadata={"fields": sorted(changes)})
    return build(conn, org_id, draft=True)


# ---------------------------------------------------------------- uploads
def require_any_edit(conn, uid, org_id):
    if not any(org_grant(conn, uid, org_id, key, collection=True) for key in EDIT_ANY):
        raise missing()


@router.post("/organizations/{org_id}/portfolio/uploads", status_code=201)
def prepare_upload(org_id: UUID, data: uploads.UploadRequest, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    require_any_edit(conn, uid, org_id)
    return uploads.prepare(conn, uid, PURPOSE, data, org_id=org_id)


@router.post("/organizations/{org_id}/portfolio/uploads/{file_id}/complete")
def complete_upload(org_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    require_any_edit(conn, uid, org_id)
    return uploads.complete(conn, uid, file_id, PURPOSE, org_id=org_id)


@router.get("/organizations/{org_id}/portfolio/files/{file_id}/download")
def download(org_id: UUID, file_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    editor = draft_access(conn, uid, org_id)
    used = conn.execute("""
        SELECT 1 FROM org_portfolio_media m JOIN org_portfolio_sections s ON s.id=m.section_id
        WHERE s.org_id=%(o)s AND m.file_id=%(f)s AND (%(d)s OR m.is_published)
        UNION SELECT 1 FROM organizations WHERE id=%(o)s AND %(f)s IN (logo_file_id,cover_file_id)
        UNION SELECT 1 FROM org_portfolio_drafts WHERE org_id=%(o)s AND %(d)s AND (changes->>'logo_file_id'=%(f)s::text
            OR changes->>'cover_file_id'=%(f)s::text)
        """, {"o": org_id, "f": file_id, "d": editor}).fetchone()
    if used is None:
        raise missing()
    return uploads.download_url(conn, file_id, inline=True)


# ---------------------------------------------------------------- sections
def load_section(conn, org_id, section_id):
    row = conn.execute("SELECT * FROM org_portfolio_sections WHERE id=%s AND org_id=%s FOR UPDATE",
                       (section_id, org_id)).fetchone()
    if row is None:
        raise missing()
    return row, kind_row(conn, row["kind"])


def section_view(conn, org_id, section_id):
    return next(s for s in build(conn, org_id, draft=True)["sections"] if s["id"] == section_id)


@router.post("/organizations/{org_id}/portfolio/sections", status_code=201)
def add_section(org_id: UUID, data: SectionInput, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_draft_access(conn, uid, org_id)
    kind = kind_row(conn, data.kind)
    if (kind["scope"] == "branch") != (data.branch_id is not None):
        raise conflict("This kind of section belongs to a branch" if kind["scope"] == "branch"
                       else "This kind of section belongs to the company")
    if data.branch_id and not conn.execute("SELECT 1 FROM org_branches WHERE id=%s AND org_id=%s AND status='active'",
                                           (data.branch_id, org_id)).fetchone():
        raise missing()
    require_org(conn, uid, org_id, kind["edit_permission"], branch=data.branch_id)
    if data.creator_id and not kind["allows_creator"]:
        raise conflict("This kind of section cannot feature a creator")
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"portfolio:{org_id}",))
    count = conn.execute("""
        SELECT count(*) AS n FROM org_portfolio_sections WHERE org_id=%s AND kind=%s AND NOT removal_pending
          AND branch_id IS NOT DISTINCT FROM %s
        """, (org_id, data.kind, data.branch_id)).fetchone()["n"]
    if count >= kind["max_sections"]:
        raise conflict(f"A company can have {kind['max_sections']} of this kind of section")
    consent = None
    if data.creator_id:
        if not conn.execute("""
                SELECT 1 FROM deals WHERE org_id=%s AND creator_id=%s AND status='completed' LIMIT 1
                """, (org_id, data.creator_id)).fetchone():
            raise conflict("A case study can feature a creator you completed a deal with")
        consent = "pending"
    order = conn.execute("SELECT COALESCE(max(sort_order)+1,0) AS n FROM org_portfolio_sections WHERE org_id=%s",
                         (org_id,)).fetchone()["n"]
    section_id = conn.execute("""
        INSERT INTO org_portfolio_sections(org_id,branch_id,kind,title,body,sort_order,is_published,updated_by_member_id,
            creator_id,consent_status) VALUES (%s,%s,%s,%s,%s,%s,false,%s,%s,%s) RETURNING id
        """, (org_id, data.branch_id, data.kind, data.title, data.body, order, member["id"], data.creator_id,
              consent)).fetchone()["id"]
    audit(conn, uid, "portfolio.section_added", "portfolio_section", section_id, org_id=org_id,
          metadata={"kind": data.kind})
    if consent:
        owner = conn.execute("SELECT owner_user_id FROM creators WHERE id=%s", (data.creator_id,)).fetchone()
        notify(conn, [owner["owner_user_id"]], "portfolio.consent_requested",
               "A company wants to feature you in a case study", creator_id=data.creator_id,
               entity_type="portfolio_section", entity_id=section_id, deep_link="/creator/dashboard",
               reason="consent")
    return section_view(conn, org_id, section_id)


@router.patch("/organizations/{org_id}/portfolio/sections/{section_id}")
def edit_section(org_id: UUID, section_id: UUID, data: SectionChanges, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    row, kind = load_section(conn, org_id, section_id)
    require_draft_access(conn, uid, org_id)
    require_org(conn, uid, org_id, kind["edit_permission"], branch=row["branch_id"] if kind["scope"] == "branch" else None)
    changes = data.changes()
    if row["removal_pending"]:
        raise conflict("This section is waiting to be removed")
    if changes.get("title", "x") is None:
        raise conflict("The title cannot be empty")
    if not row["is_published"]:
        # Never published: the section row is itself the draft.
        for key, value in changes.items():
            conn.execute(f"UPDATE org_portfolio_sections SET {key}=%s WHERE id=%s", (value, section_id))
    else:
        conn.execute("UPDATE org_portfolio_sections SET draft=%s WHERE id=%s",
                     (Jsonb({**(row["draft"] or {}), **changes}), section_id))
    conn.execute("UPDATE org_portfolio_sections SET updated_by_member_id=%s,updated_at=now() WHERE id=%s",
                 (member["id"], section_id))
    audit(conn, uid, "portfolio.section_edited", "portfolio_section", section_id, org_id=org_id,
          metadata={"kind": row["kind"]})
    return section_view(conn, org_id, section_id)


@router.delete("/organizations/{org_id}/portfolio/sections/{section_id}")
def remove_section(org_id: UUID, section_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    row, kind = load_section(conn, org_id, section_id)
    require_draft_access(conn, uid, org_id)
    require_org(conn, uid, org_id, kind["edit_permission"], branch=row["branch_id"] if kind["scope"] == "branch" else None)
    if row["is_published"]:
        conn.execute("UPDATE org_portfolio_sections SET removal_pending=true,updated_at=now() WHERE id=%s", (section_id,))
    else:
        conn.execute("DELETE FROM org_portfolio_sections WHERE id=%s", (section_id,))
    audit(conn, uid, "portfolio.section_removed", "portfolio_section", section_id, org_id=org_id,
          metadata={"kind": row["kind"]})
    return {"id": section_id, "state": "removed" if row["is_published"] else "deleted"}


@router.post("/organizations/{org_id}/portfolio/sections/{section_id}/media", status_code=201)
def add_media(org_id: UUID, section_id: UUID, data: MediaInput, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    row, kind = load_section(conn, org_id, section_id)
    require_draft_access(conn, uid, org_id)
    require_org(conn, uid, org_id, kind["edit_permission"], branch=row["branch_id"] if kind["scope"] == "branch" else None)
    if row["removal_pending"]:
        raise conflict("This section is waiting to be removed")
    count = conn.execute("SELECT count(*) AS n FROM org_portfolio_media WHERE section_id=%s AND NOT removal_pending",
                         (section_id,)).fetchone()["n"]
    if count >= kind["max_media"]:
        raise conflict(f"This section holds up to {kind['max_media']} files")
    uploads.consume(conn, uid, data.file_id, PURPOSE, org_id=org_id)
    media_id = conn.execute("""
        INSERT INTO org_portfolio_media(section_id,file_id,caption,sort_order,is_published) VALUES (%s,%s,%s,%s,false)
        RETURNING id
        """, (section_id, data.file_id, data.caption, count)).fetchone()["id"]
    audit(conn, uid, "portfolio.media_added", "portfolio_section", section_id, org_id=org_id)
    return {"id": media_id, "section": section_view(conn, org_id, section_id)}


@router.delete("/organizations/{org_id}/portfolio/sections/{section_id}/media/{media_id}")
def remove_media(org_id: UUID, section_id: UUID, media_id: UUID, ctx: Context):
    conn, uid = ctx
    membership(conn, uid, org_id)
    row, kind = load_section(conn, org_id, section_id)
    require_draft_access(conn, uid, org_id)
    require_org(conn, uid, org_id, kind["edit_permission"], branch=row["branch_id"] if kind["scope"] == "branch" else None)
    media = conn.execute("SELECT is_published FROM org_portfolio_media WHERE id=%s AND section_id=%s FOR UPDATE",
                         (media_id, section_id)).fetchone()
    if media is None:
        raise missing()
    if media["is_published"]:
        conn.execute("UPDATE org_portfolio_media SET removal_pending=true WHERE id=%s", (media_id,))
    else:
        conn.execute("DELETE FROM org_portfolio_media WHERE id=%s", (media_id,))
    audit(conn, uid, "portfolio.media_removed", "portfolio_section", section_id, org_id=org_id)
    return section_view(conn, org_id, section_id)


# ---------------------------------------------------------------- publish
@router.post("/organizations/{org_id}/portfolio/publish")
def publish(org_id: UUID, ctx: Context):
    conn, uid = ctx
    member = membership(conn, uid, org_id)
    require_draft_access(conn, uid, org_id)
    require_org(conn, uid, org_id, k.ORG_PORTFOLIO_CHANGES_PUBLISH)
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"portfolio:{org_id}",))
    draft = conn.execute("SELECT changes FROM org_portfolio_drafts WHERE org_id=%s FOR UPDATE", (org_id,)).fetchone()
    changes = draft["changes"] if draft else {}
    # Files that failed the safety scan never go public.
    bad = conn.execute("""
        SELECT 1 FROM files WHERE scan_status IN ('infected','failed') AND id IN (
            SELECT file_id FROM org_portfolio_media m JOIN org_portfolio_sections s ON s.id=m.section_id
            WHERE s.org_id=%s AND NOT m.is_published
            UNION SELECT (changes->>'logo_file_id')::uuid FROM org_portfolio_drafts WHERE org_id=%s
            UNION SELECT (changes->>'cover_file_id')::uuid FROM org_portfolio_drafts WHERE org_id=%s)
        """, (org_id, org_id, org_id)).fetchone()
    if bad:
        raise conflict("A file in your draft did not pass the safety scan. Remove it first.")
    if changes:
        assignments = [f"{key}=%s" for key in changes if key in (*BASICS, *FILES)]
        values = [changes[key] for key in changes if key in (*BASICS, *FILES)]
        if assignments:
            conn.execute(f"UPDATE organizations SET {','.join(assignments)},updated_at=now() WHERE id=%s",
                         (*values, org_id))
    skipped = []
    for section in conn.execute("SELECT * FROM org_portfolio_sections WHERE org_id=%s FOR UPDATE", (org_id,)).fetchall():
        if section["removal_pending"]:
            conn.execute("DELETE FROM org_portfolio_sections WHERE id=%s", (section["id"],))
            continue
        if section["creator_id"] and section["consent_status"] != "granted":
            if section["draft"] or not section["is_published"]:
                skipped.append({"id": section["id"], "reason": "creator_consent_" + section["consent_status"]})
            continue
        shown = {"title": section["title"], "body": section["body"], "sort_order": section["sort_order"],
                 **(section["draft"] or {})}
        conn.execute("""
            UPDATE org_portfolio_sections SET title=%s,body=%s,sort_order=%s,draft=NULL,is_published=true,
                published_at=COALESCE(published_at,now()),updated_at=now() WHERE id=%s
            """, (shown["title"], shown["body"], shown["sort_order"], section["id"]))
        conn.execute("DELETE FROM org_portfolio_media WHERE section_id=%s AND removal_pending", (section["id"],))
        conn.execute("UPDATE org_portfolio_media SET is_published=true WHERE section_id=%s", (section["id"],))
    conn.execute("""
        INSERT INTO org_portfolio_drafts(org_id,changes,last_published_at,last_published_by_member_id)
        VALUES (%s,'{}'::jsonb,now(),%s)
        ON CONFLICT (org_id) DO UPDATE SET changes='{}'::jsonb,last_published_at=now(),
            last_published_by_member_id=excluded.last_published_by_member_id
        """, (org_id, member["id"]))
    audit(conn, uid, "portfolio.published", "organization", org_id, org_id=org_id,
          metadata={"skipped": len(skipped)})
    notify(conn, [u for u in holders(conn, org_id, k.ORG_PORTFOLIO_DRAFT_VIEW) if u != uid], "portfolio.published",
           "The company portfolio was published", org_id=org_id, entity_type="organization", entity_id=org_id,
           deep_link="/brand/portfolio", reason="portfolio_editor")
    return {**build(conn, org_id, draft=True), "skipped": skipped}


# ---------------------------------------------------------------- creator consent
@router.get("/creators/{creator_id}/portfolio-consents")
def pending_consents(creator_id: UUID, ctx: Context):
    """Case studies waiting for the creator's answer. Only the creator answers, so only the creator lists."""
    conn, uid = ctx
    if not conn.execute("SELECT 1 FROM creators WHERE id=%s AND owner_user_id=%s", (creator_id, uid)).fetchone():
        raise missing()
    return {"requests": conn.execute("""
        SELECT s.id,o.name AS organization_name,s.title,s.body,s.draft->>'title' AS draft_title,
            s.draft->>'body' AS draft_body
        FROM org_portfolio_sections s JOIN organizations o ON o.id=s.org_id AND o.status='active'
        WHERE s.creator_id=%s AND s.consent_status='pending' AND NOT s.removal_pending ORDER BY s.id
        """, (creator_id,)).fetchall()}


@router.post("/creators/{creator_id}/portfolio-consents/{section_id}")
def answer_consent(creator_id: UUID, section_id: UUID, data: Consent, ctx: Context):
    """The featured creator agrees to, or declines, appearing in a company's case study. Managers cannot answer."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_VIEW)
    if actor["manager_id"]:
        raise HTTPException(403, "Only the creator answers this request.")
    row = conn.execute("""
        UPDATE org_portfolio_sections SET consent_status=%s,consent_responded_at=now()
        WHERE id=%s AND creator_id=%s AND consent_status='pending' RETURNING id,org_id
        """, (data.decision, section_id, creator_id)).fetchone()
    if row is None:
        raise missing()
    audit(conn, uid, f"portfolio.consent_{data.decision}", "portfolio_section", section_id, creator_id=creator_id)
    notify(conn, holders(conn, row["org_id"], k.ORG_PORTFOLIO_CASE_STUDIES_EDIT), "portfolio.consent_answered",
           f"A creator {data.decision} a case study request", org_id=row["org_id"], entity_type="portfolio_section",
           entity_id=section_id, deep_link="/brand/portfolio", reason="portfolio_editor")
    return {"id": section_id, "consent_status": data.decision}
