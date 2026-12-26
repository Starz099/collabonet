"""Private R2 storage. Pending uploads remain quarantined until a trusted scanner marks clean."""
import os
from urllib.parse import quote
from uuid import uuid4
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException
from .permissions import attachment_action, require
from .repository import throttle

LIMITS={"image/jpeg":10,"image/png":10,"image/webp":10,"image/gif":10,"application/pdf":25,
        "audio/webm":15,"audio/ogg":15,"audio/mpeg":15,"audio/mp4":15,"video/mp4":100,"video/webm":100}
def storage():
    vals=[os.getenv(k) for k in ("R2_ENDPOINT_URL","R2_ACCESS_KEY_ID","R2_SECRET_ACCESS_KEY","R2_BUCKET")]
    if not all(vals) or not vals[0].startswith(("https://","http://") if os.getenv("R2_ALLOW_INSECURE_ENDPOINT")=="1" else "https://"): raise HTTPException(503,"Attachment storage not configured")
    return boto3.client("s3",endpoint_url=vals[0],aws_access_key_id=vals[1],aws_secret_access_key=vals[2],
                        region_name="auto",config=Config(signature_version="s3v4")),vals[3]

def prepare(conn,tid,uid,data):
    mime=data.mime_type.split(";")[0].lower()
    # The upload needs the key for its type (document, media or voice), not just the right to write.
    require(conn,tid,uid,attachment_action(mime))
    throttle(conn,uid)
    if mime not in LIMITS or data.size_bytes>LIMITS[mime]*1024**2: raise HTTPException(422,"Unsupported file type or size")
    s3,bucket=storage()
    key=f"chat/quarantine/{uuid4()}"
    row=conn.execute("""INSERT INTO files(storage_key,original_name,mime_type,size_bytes,uploaded_by)
         VALUES (%s,%s,%s,%s,%s) RETURNING id""",(key,data.filename,mime,data.size_bytes,uid)).fetchone()
    conn.execute("INSERT INTO chat_uploads(file_id,thread_id,expires_at) VALUES (%s,%s,now()+interval '1 day')",(row["id"],tid))
    url=s3.generate_presigned_url("put_object",Params={"Bucket":bucket,"Key":key,"ContentType":mime},ExpiresIn=300)
    return {"id":row["id"],"url":url,"content_type":mime}

def complete(conn,fid,uid):
    f=conn.execute("""SELECT f.*,up.thread_id,up.completed_at FROM files f JOIN chat_uploads up ON up.file_id=f.id
      WHERE f.id=%s AND f.uploaded_by=%s AND up.expires_at>now() AND up.consumed_at IS NULL FOR UPDATE OF up""",(fid,uid)).fetchone()
    if not f: raise HTTPException(404,"Upload unavailable")
    require(conn,f["thread_id"],uid,attachment_action(f["mime_type"]))
    if f["completed_at"]: return {"status":f["scan_status"]}
    s3,bucket=storage()
    try: h=s3.head_object(Bucket=bucket,Key=f["storage_key"])
    except (ClientError,BotoCoreError): raise HTTPException(422,"Upload not found") from None
    if h["ContentLength"]!=f["size_bytes"] or h.get("ContentType")!=f["mime_type"]: raise HTTPException(422,"File metadata mismatch")
    # Copy to a different key so the still-valid upload URL cannot replace scanned bytes.
    key=f"chat/pending/{uuid4()}"
    s3.copy_object(Bucket=bucket,Key=key,CopySource={"Bucket":bucket,"Key":f["storage_key"]},CopySourceIfMatch=h["ETag"])
    conn.execute("UPDATE files SET storage_key=%s WHERE id=%s",(key,fid))
    conn.execute("UPDATE chat_uploads SET completed_at=now() WHERE file_id=%s",(fid,))
    return {"status":"pending"}

def disposition(kind,name):
    """Content-Disposition that saves a download under the original file name, not the storage key."""
    clean="".join(ch for ch in (name or "") if ch.isprintable() and ch not in '"\\/:*?<>|').strip()
    if not clean: return kind
    ascii_name=clean.encode("ascii","replace").decode().replace("?","_")
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(clean,safe='')}"

def download(conn,fid,uid,inline=False):
    f=conn.execute("""SELECT f.storage_key,f.mime_type,f.original_name,a.message_id,m.thread_id FROM files f JOIN chat_message_attachments a ON a.file_id=f.id
        JOIN chat_messages m ON m.id=a.message_id WHERE f.id=%s AND f.scan_status='clean' AND m.deleted_at IS NULL""",(fid,)).fetchone()
    if not f: raise HTTPException(404,"File unavailable")
    require(conn,f["thread_id"],uid,"download")
    s3,bucket=storage()
    # Only allow inline rendering of the explicitly accepted passive media types.
    render_inline=inline and f["mime_type"] in LIMITS and f["mime_type"].startswith(("image/","audio/","video/"))
    return {"url":s3.generate_presigned_url("get_object",Params={"Bucket":bucket,"Key":f["storage_key"],
       "ResponseContentType":f["mime_type"],"ResponseContentDisposition":disposition("inline" if render_inline else "attachment",f["original_name"])},ExpiresIn=60)}
