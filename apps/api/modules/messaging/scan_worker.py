"""Run on a trusted worker with ClamAV and the file(1) utility installed.
python -m modules.messaging.scan_worker
No browser or API operation can mark a file clean.
"""
import os
import subprocess
import tempfile
from pathlib import Path
from .attachments import storage
from .repository import connection

def scan_one():
    with connection() as c:
        f=c.execute("""SELECT f.* FROM files f JOIN (SELECT file_id,completed_at,expires_at FROM chat_uploads
           UNION ALL SELECT file_id,completed_at,expires_at FROM deliverable_uploads WHERE discarded_at IS NULL
           UNION ALL SELECT file_id,completed_at,expires_at FROM file_uploads) u ON u.file_id=f.id
           WHERE f.scan_status='pending' AND u.completed_at IS NOT NULL AND u.expires_at>now()
           ORDER BY u.completed_at LIMIT 1 FOR UPDATE OF f SKIP LOCKED""").fetchone()
        if not f: return False
        s3,bucket=storage()
        status="failed"
        try:
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/"attachment"
                response=s3.get_object(Bucket=bucket,Key=f["storage_key"])
                if response["ContentLength"]!=f["size_bytes"]: raise ValueError("size mismatch")
                with path.open("wb") as target:
                    total=0
                    for chunk in response["Body"].iter_chunks(chunk_size=65536):
                        total+=len(chunk)
                        if total>f["size_bytes"]: raise ValueError("size mismatch")
                        target.write(chunk)
                if total!=f["size_bytes"]: raise ValueError("size mismatch")
                actual=subprocess.run(["file","--brief","--mime-type",str(path)],check=True,capture_output=True,text=True,timeout=15).stdout.strip()
                if actual!=f["mime_type"] and not (f["mime_type"]=="audio/webm" and actual=="video/webm"):
                    raise ValueError("signature mismatch")
                result=subprocess.run(["clamscan","--no-summary",str(path)],capture_output=True,timeout=180)
                status={0:"clean",1:"infected"}.get(result.returncode,"failed")
        except Exception:
            status="failed"
        c.execute("UPDATE files SET scan_status=%s WHERE id=%s",(status,f["id"]))
        return True

def scan_batch(limit):
    """Scan at most `limit` pending files. Returns how many were scanned."""
    done=0
    while done<limit and scan_one(): done+=1
    return done

if __name__=="__main__":
    limit=int(os.getenv("SCAN_MAX_FILES","50"))
    print(f"scan worker: scanned {scan_batch(limit)} file(s), limit {limit}",flush=True)
    # SCAN_LOOP_SECONDS keeps the process running (local docker only). GitHub Actions runs once and exits.
    if os.getenv("SCAN_LOOP_SECONDS"):
        import time
        while True:
            time.sleep(int(os.environ["SCAN_LOOP_SECONDS"]))
            scan_batch(limit)
