"""Direct-to-storage uploads for dispute evidence and portfolio media.

Same quarantine flow as chat attachments (modules/messaging/attachments.py): the browser PUTs to a short-lived
URL, `complete` verifies size and type and moves the object to a key the upload URL cannot overwrite, and a
scanner marks the file clean before anyone can download it. Types, size limits and file counts come from the
upload_purposes and upload_rules tables.
"""
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from pydantic import Field

from modules.messaging import attachments

from .access import conflict, missing
from .schemas import Input, Name


class UploadRequest(Input):
    filename: Name
    mime_type: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)


def purpose_rules(conn, purpose):
    info = conn.execute("SELECT purpose,label,max_files,url_ttl_minutes,expires_hours FROM upload_purposes WHERE purpose=%s",
                        (purpose,)).fetchone()
    if info is None:
        raise missing()
    info["types"] = conn.execute("SELECT mime_type,max_mb FROM upload_rules WHERE purpose=%s ORDER BY mime_type",
                                 (purpose,)).fetchall()
    return info


def _used(conn, purpose, org_id, dispute_id):
    return conn.execute("""
        SELECT count(*) AS n FROM file_uploads
        WHERE purpose=%s AND (org_id IS NOT DISTINCT FROM %s) AND (dispute_id IS NOT DISTINCT FROM %s)
          AND (consumed_at IS NOT NULL OR expires_at>now())
        """, (purpose, org_id, dispute_id)).fetchone()["n"]


def prepare(conn, uid, purpose, data, *, org_id=None, dispute_id=None):
    info = purpose_rules(conn, purpose)
    mime = data.mime_type.split(";")[0].strip().lower()
    rule = next((t for t in info["types"] if t["mime_type"] == mime), None)
    if rule is None or data.size_bytes > rule["max_mb"] * 1024 ** 2:
        raise HTTPException(422, "This file type or size is not accepted")
    if _used(conn, purpose, org_id, dispute_id) >= info["max_files"]:
        raise conflict(f"The limit of {info['max_files']} files was reached")
    s3, bucket = attachments.storage()
    key = f"{purpose}/quarantine/{uuid4()}"
    file_id = conn.execute("""
        INSERT INTO files(storage_key,original_name,mime_type,size_bytes,uploaded_by) VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (key, data.filename, mime, data.size_bytes, uid)).fetchone()["id"]
    conn.execute("""
        INSERT INTO file_uploads(file_id,purpose,org_id,dispute_id,uploaded_by,expires_at)
        VALUES (%s,%s,%s,%s,%s,now()+make_interval(hours=>%s))
        """, (file_id, purpose, org_id, dispute_id, uid, info["expires_hours"]))
    url = s3.generate_presigned_url("put_object", Params={"Bucket": bucket, "Key": key, "ContentType": mime},
                                    ExpiresIn=info["url_ttl_minutes"] * 60)
    return {"id": file_id, "url": url, "content_type": mime}


def _upload(conn, uid, file_id, purpose, org_id, dispute_id):
    row = conn.execute("""
        SELECT f.storage_key,f.mime_type,f.size_bytes,f.original_name,f.scan_status::text AS scan_status,u.completed_at,
               u.consumed_at,u.expires_at>now() AS live
        FROM file_uploads u JOIN files f ON f.id=u.file_id
        WHERE u.file_id=%s AND u.purpose=%s AND u.uploaded_by=%s AND (u.org_id IS NOT DISTINCT FROM %s)
          AND (u.dispute_id IS NOT DISTINCT FROM %s) FOR UPDATE OF u
        """, (file_id, purpose, uid, org_id, dispute_id)).fetchone()
    if row is None or not row["live"] and row["consumed_at"] is None:
        raise missing()
    return row


def complete(conn, uid, file_id, purpose, *, org_id=None, dispute_id=None):
    row = _upload(conn, uid, file_id, purpose, org_id, dispute_id)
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


def consume(conn, uid, file_id: UUID, purpose, *, org_id=None, dispute_id=None):
    """Attach a completed upload to its evidence or portfolio item. An upload attaches once."""
    row = _upload(conn, uid, file_id, purpose, org_id, dispute_id)
    if not row["completed_at"]:
        raise conflict("Finish the upload first")
    if row["consumed_at"]:
        raise conflict("This file is already attached")
    if row["scan_status"] in ("infected", "failed"):
        raise conflict("This file did not pass the safety scan")
    conn.execute("UPDATE file_uploads SET consumed_at=now() WHERE file_id=%s", (file_id,))
    return row


def release(conn, file_id):
    """An attachment was removed: the file can no longer be fetched through this module."""
    conn.execute("UPDATE file_uploads SET expires_at=now() WHERE file_id=%s AND consumed_at IS NULL", (file_id,))


def download_url(conn, file_id, *, inline=False):
    """Presigned GET for a clean file. Callers check the viewer's permission on the owning record first."""
    row = conn.execute("SELECT storage_key,mime_type,original_name,scan_status::text AS scan_status FROM files WHERE id=%s",
                       (file_id,)).fetchone()
    if row is None or row["scan_status"] != "clean":
        raise HTTPException(404, "File unavailable")
    s3, bucket = attachments.storage()
    show = inline and row["mime_type"].startswith(("image/", "video/", "audio/"))
    return {"url": s3.generate_presigned_url("get_object", Params={
        "Bucket": bucket, "Key": row["storage_key"], "ResponseContentType": row["mime_type"],
        "ResponseContentDisposition": attachments.disposition("inline" if show else "attachment", row["original_name"])}, ExpiresIn=60),
        "name": row["original_name"]}
