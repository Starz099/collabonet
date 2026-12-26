"""Deletes the stored objects that retention queued in storage_delete_queue.

A key stays queued until storage confirms the delete, so a failed run is retried on the next one.
"""
import logging

from modules.messaging.attachments import storage

log = logging.getLogger("collabonet.jobs")


def sweep(conn):
    size = conn.execute("SELECT value FROM job_settings WHERE key='retention_batch_size'").fetchone()["value"]
    rows = conn.execute("""
        SELECT id,storage_key FROM storage_delete_queue WHERE deleted_at IS NULL
        ORDER BY attempts,id LIMIT %s FOR UPDATE SKIP LOCKED
        """, (size,)).fetchall()
    if not rows:
        return {"objects_deleted": 0, "objects_failed": 0}
    client, bucket = storage()
    done, failed = [], []
    for row in rows:
        try:
            client.delete_object(Bucket=bucket, Key=row["storage_key"])
            done.append(row["id"])
        except Exception as exc:  # report the class only: messages can carry keys
            log.warning("object delete failed: %s", type(exc).__name__)
            failed.append(row["id"])
    conn.execute("UPDATE storage_delete_queue SET deleted_at=now(),attempts=attempts+1 WHERE id=ANY(%s)", (done,))
    conn.execute("UPDATE storage_delete_queue SET attempts=attempts+1 WHERE id=ANY(%s)", (failed,))
    return {"objects_deleted": len(done), "objects_failed": len(failed)}
