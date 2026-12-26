"""Creator profile editing: option lists and limits, platforms and handles, profile photo and cover image.

Platforms and languages come from creator_platform_options and creator_language_options, limits from
creator_profile_limits, and upload types and sizes from upload_purposes and upload_rules. The UI reads all of
them from GET /creators/{id}/profile-options. Bio, languages, portfolio and discoverability are saved by
PATCH /creators/{id}/profile in creators.py, which uses `language_codes` from here.
"""
from typing import Literal
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException
from pydantic import AnyHttpUrl, Field

from modules.messaging import attachments
from modules.rbac import keys as k

from . import uploads
from .access import Context, conflict, missing, require_creator
from .common import audit
from .schemas import Input, Name

router = APIRouter(prefix="/api/v1/creators/{creator_id}", tags=["creator profile"])
Kind = Literal["avatar", "cover"]
COLUMN = {"avatar": "avatar_file_id", "cover": "cover_file_id"}
PLATFORM = """
SELECT p.id,p.platform::text AS platform,p.handle,p.profile_url,p.follower_count AS followers,p.avg_views AS average_views,
    p.engagement_rate,p.is_verified AS verified,p.last_synced_at
FROM creator_platforms p"""


class PlatformEntry(Input):
    platform: str = Field(min_length=1, max_length=40)
    handle: Name
    profile_url: AnyHttpUrl | None = None


class PlatformsInput(Input):
    platforms: list[PlatformEntry] = Field(max_length=100)


class MediaFile(Input):
    file_id: UUID


def limit(conn, key):
    return conn.execute("SELECT value FROM creator_profile_limits WHERE key=%s", (key,)).fetchone()["value"]


def language_codes(conn, values):
    """Language codes for a list of codes or labels, in order and without repeats. 422 for an unknown one."""
    if not values:
        return []
    rows = conn.execute("SELECT code,label FROM creator_language_options WHERE is_active").fetchall()
    known = {**{r["label"].lower(): r["code"] for r in rows}, **{r["code"]: r["code"] for r in rows}}
    codes = []
    for value in values:
        code = known.get(value.strip().lower())
        if code is None:
            raise HTTPException(422, f"Unknown language: {value}")
        if code not in codes:
            codes.append(code)
    if len(codes) > limit(conn, "max_languages"):
        raise HTTPException(422, f"Choose at most {limit(conn, 'max_languages')} languages")
    return codes


def read_platforms(conn, creator_id):
    return conn.execute(PLATFORM + " WHERE p.creator_id=%s ORDER BY p.platform,p.id", (creator_id,)).fetchall()


@router.get("/profile-options")
def profile_options(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_VIEW)
    return {
        "platforms": conn.execute("""
            SELECT code,label FROM creator_platform_options WHERE is_active ORDER BY sort_order,label""").fetchall(),
        "languages": conn.execute("""
            SELECT code,label FROM creator_language_options WHERE is_active ORDER BY sort_order,label""").fetchall(),
        "limits": {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM creator_profile_limits")},
        "uploads": {kind: uploads.purpose_rules(conn, f"creator_{kind}") for kind in COLUMN},
    }


# ---------------------------------------------------------------- platforms
@router.get("/platforms")
def platforms(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_VIEW)
    return {"platforms": read_platforms(conn, creator_id)}


@router.put("/platforms")
def save_platforms(creator_id: UUID, data: PlatformsInput, ctx: Context):
    """Replace the platform list. Followers and views stay on handles that remain; they are refreshed, not typed."""
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_EDIT_PLATFORMS)
    conn.execute("SELECT id FROM creators WHERE id=%s FOR UPDATE", (creator_id,))
    options = {r["code"] for r in conn.execute("SELECT code FROM creator_platform_options WHERE is_active")}
    if any(p.platform not in options for p in data.platforms):
        raise HTTPException(422, "Unknown platform")
    entries = [(p.platform, p.handle.lstrip("@").strip(), str(p.profile_url) if p.profile_url else None) for p in data.platforms]
    if any(not handle for _, handle, _ in entries):
        raise HTTPException(422, "Enter a handle")
    if len({(platform, handle.lower()) for platform, handle, _ in entries}) != len(entries):
        raise HTTPException(422, "Each platform and handle can be listed once")
    if len(entries) > limit(conn, "max_platforms"):
        raise HTTPException(422, f"List at most {limit(conn, 'max_platforms')} platforms")
    current = {(r["platform"], r["handle"].lower()): r["id"] for r in conn.execute(
        "SELECT id,platform::text AS platform,handle FROM creator_platforms WHERE creator_id=%s", (creator_id,))}
    keep = {(platform, handle.lower()) for platform, handle, _ in entries}
    removed = [row_id for key, row_id in current.items() if key not in keep]
    if removed:
        conn.execute("DELETE FROM creator_platforms WHERE id=ANY(%s::uuid[])", (removed,))
    for platform, handle, url in entries:
        existing = current.get((platform, handle.lower()))
        if existing:
            conn.execute("UPDATE creator_platforms SET handle=%s,profile_url=%s WHERE id=%s", (handle, url, existing))
        else:
            conn.execute("INSERT INTO creator_platforms(creator_id,platform,handle,profile_url) VALUES (%s,%s,%s,%s)",
                         (creator_id, platform, handle, url))
    audit(conn, uid, "profile.platforms_updated", "creator", creator_id, creator_id=creator_id,
          manager_id=actor["manager_id"], metadata={"count": len(entries)})
    return {"platforms": read_platforms(conn, creator_id)}


# ---------------------------------------------------------------- profile photo and cover image
def _prepare(conn, uid, creator_id, purpose, data):
    info = uploads.purpose_rules(conn, purpose)
    mime = data.mime_type.split(";")[0].strip().lower()
    rule = next((t for t in info["types"] if t["mime_type"] == mime), None)
    if rule is None or data.size_bytes > rule["max_mb"] * 1024 ** 2:
        raise HTTPException(422, "This file type or size is not accepted")
    open_uploads = conn.execute("""
        SELECT count(*) AS n FROM file_uploads WHERE purpose=%s AND creator_id=%s AND consumed_at IS NULL
          AND expires_at>now()""", (purpose, creator_id)).fetchone()["n"]
    if open_uploads >= info["max_files"]:
        raise conflict("Too many unfinished uploads. Finish or wait for one to expire.")
    s3, bucket = attachments.storage()
    key = f"{purpose}/quarantine/{uuid4()}"
    file_id = conn.execute("""
        INSERT INTO files(storage_key,original_name,mime_type,size_bytes,uploaded_by) VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (key, data.filename, mime, data.size_bytes, uid)).fetchone()["id"]
    conn.execute("""
        INSERT INTO file_uploads(file_id,purpose,creator_id,uploaded_by,expires_at)
        VALUES (%s,%s,%s,%s,now()+make_interval(hours=>%s))
        """, (file_id, purpose, creator_id, uid, info["expires_hours"]))
    url = s3.generate_presigned_url("put_object", Params={"Bucket": bucket, "Key": key, "ContentType": mime},
                                    ExpiresIn=info["url_ttl_minutes"] * 60)
    return {"id": file_id, "url": url, "content_type": mime}


def _upload(conn, uid, creator_id, file_id, purpose):
    row = conn.execute("""
        SELECT f.storage_key,f.mime_type,f.size_bytes,f.scan_status::text AS scan_status,u.completed_at,u.consumed_at,
               u.expires_at>now() AS live
        FROM file_uploads u JOIN files f ON f.id=u.file_id
        WHERE u.file_id=%s AND u.purpose=%s AND u.creator_id=%s AND u.uploaded_by=%s FOR UPDATE OF u
        """, (file_id, purpose, creator_id, uid)).fetchone()
    if row is None or not row["live"] and row["consumed_at"] is None:
        raise missing()
    return row


def _complete(conn, uid, creator_id, file_id, purpose):
    row = _upload(conn, uid, creator_id, file_id, purpose)
    if row["completed_at"]:
        return {"status": row["scan_status"]}
    s3, bucket = attachments.storage()
    try:
        head = s3.head_object(Bucket=bucket, Key=row["storage_key"])
    except (ClientError, BotoCoreError):
        raise HTTPException(422, "Upload not found") from None
    if head["ContentLength"] != row["size_bytes"] or head.get("ContentType") != row["mime_type"]:
        raise HTTPException(422, "File metadata mismatch")
    key = f"{purpose}/pending/{uuid4()}"
    s3.copy_object(Bucket=bucket, Key=key, CopySource={"Bucket": bucket, "Key": row["storage_key"]},
                   CopySourceIfMatch=head["ETag"])
    conn.execute("UPDATE files SET storage_key=%s WHERE id=%s", (key, file_id))
    conn.execute("UPDATE file_uploads SET completed_at=now() WHERE file_id=%s", (file_id,))
    return {"status": "pending"}


def _media(conn, creator_id):
    row = conn.execute("SELECT avatar_file_id,cover_file_id FROM creators WHERE id=%s", (creator_id,)).fetchone()
    out = {}
    for kind, column in COLUMN.items():
        file_id = row[column]
        out[kind] = None
        if file_id:
            info = conn.execute("SELECT scan_status::text AS scan_status FROM files WHERE id=%s", (file_id,)).fetchone()
            ready = info["scan_status"] == "clean"
            out[kind] = {"file_id": file_id, "status": info["scan_status"],
                         "url": uploads.download_url(conn, file_id, inline=True)["url"] if ready else None}
    return out


@router.get("/media")
def media(creator_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_VIEW)
    return _media(conn, creator_id)


@router.post("/media/{kind}/uploads", status_code=201)
def prepare_media(creator_id: UUID, kind: Kind, data: uploads.UploadRequest, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO)
    return _prepare(conn, uid, creator_id, f"creator_{kind}", data)


@router.post("/media/{kind}/uploads/{file_id}/complete")
def complete_media(creator_id: UUID, kind: Kind, file_id: UUID, ctx: Context):
    conn, uid = ctx
    require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO)
    return _complete(conn, uid, creator_id, file_id, f"creator_{kind}")


@router.put("/media/{kind}")
def set_media(creator_id: UUID, kind: Kind, data: MediaFile, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO)
    purpose = f"creator_{kind}"
    row = _upload(conn, uid, creator_id, data.file_id, purpose)
    if not row["completed_at"]:
        raise conflict("Finish the upload first")
    if row["consumed_at"]:
        raise conflict("This file is already in use")
    if row["scan_status"] in ("infected", "failed"):
        raise conflict("This file did not pass the safety scan")
    conn.execute("UPDATE file_uploads SET consumed_at=now() WHERE file_id=%s", (data.file_id,))
    conn.execute(f"UPDATE creators SET {COLUMN[kind]}=%s,updated_at=now() WHERE id=%s", (data.file_id, creator_id))
    audit(conn, uid, f"creator.{kind}.changed", "creator", creator_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return _media(conn, creator_id)


@router.delete("/media/{kind}")
def clear_media(creator_id: UUID, kind: Kind, ctx: Context):
    conn, uid = ctx
    actor = require_creator(conn, uid, creator_id, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO)
    conn.execute(f"UPDATE creators SET {COLUMN[kind]}=NULL,updated_at=now() WHERE id=%s", (creator_id,))
    audit(conn, uid, f"creator.{kind}.removed", "creator", creator_id, creator_id=creator_id,
          manager_id=actor["manager_id"])
    return _media(conn, creator_id)
