"""Scheduled work, grouped by how often the Cloudflare cron Worker calls it (docs/context/free-tier-hosting.md, section 5).

Each job takes an open connection and returns a small dict for the response. Every job is idempotent: cron can fire
twice and Render may be mid-wake-up. A failing job is reported and does not stop the others in the same run.
Add a job by appending (name, callable) to one of the lists below.
"""
import logging

log = logging.getLogger("collabonet.jobs")


def _outreach(conn):
    from modules.workspace import outreach_jobs
    return outreach_jobs.run(conn)


def _expire_access(conn):
    rows = conn.execute("SELECT kind, ended FROM fn_end_expired_access()").fetchall()
    return {row["kind"]: row["ended"] for row in rows}


def _notifications(conn):
    from modules.company import notifications
    return notifications.dispatch(conn)


def _retention(conn):
    from modules.company import retention
    return retention.run(conn)


def _storage_sweep(conn):
    from modules.company import storage_sweeper
    return storage_sweeper.sweep(conn)


def _agency_requests(conn):
    rows = conn.execute("SELECT kind, expired FROM fn_expire_agency_requests()").fetchall()
    return {row["kind"]: row["expired"] for row in rows}


SCHEDULES = {
    "frequent": [("outreach", _outreach), ("notifications", _notifications)],  # every 5 minutes
    "hourly": [("expire_access", _expire_access), ("agency_requests", _agency_requests)],
    "daily": [("retention", _retention), ("storage_sweep", _storage_sweep)],
}


def run(schedule):
    """Run every job of one schedule, each in its own transaction."""
    from modules.messaging.repository import connection
    results = {}
    for name, job in SCHEDULES[schedule]:
        try:
            with connection() as conn:
                results[name] = {"ok": True, **(job(conn) or {})}
        except Exception as exc:  # report the class only: messages can carry data
            log.exception("job %s failed", name)
            results[name] = {"ok": False, "error": type(exc).__name__}
    return results

