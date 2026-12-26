"""Daily retention: enforces the company settings audit_retention_months and chat_retention_months.

Chat: messages older than the setting are deleted with their reactions, edits and attachment rows. Files that
nothing else uses are queued in storage_delete_queue; the object store is not called here.
Audit log: the table is append-only, so old rows move to audit_log_archive (fn_archive_audit_log, SECURITY
DEFINER) instead of being deleted.
Work is bounded: retention_batch_size rows per batch, at most retention_max_batches batches per company per run,
taking one batch per company in turn so a large backlog in one company does not starve the others.
"""
import logging

log = logging.getLogger(__name__)

DUE = """
    SELECT o.id AS org_id,
           (COALESCE(a.value, ad.default_value) #>> '{}')::int AS audit_months,
           (COALESCE(c.value, cd.default_value) #>> '{}')::int AS chat_months
    FROM organizations o
    CROSS JOIN company_setting_definitions ad CROSS JOIN company_setting_definitions cd
    LEFT JOIN company_setting_values a ON a.org_id=o.id AND a.key=ad.key
    LEFT JOIN company_setting_values c ON c.org_id=o.id AND c.key=cd.key
    WHERE ad.key='audit_retention_months' AND cd.key='chat_retention_months'
    ORDER BY o.id
"""


def _setting(conn, key):
    return conn.execute("SELECT value FROM job_settings WHERE key=%s", (key,)).fetchone()["value"]


def _cutoff(conn, months):
    return conn.execute("SELECT now() - make_interval(months => %s) AS t", (months,)).fetchone()["t"]


def run(conn):
    batch = _setting(conn, "retention_batch_size")
    rounds = _setting(conn, "retention_max_batches")
    orgs = conn.execute(DUE).fetchall()
    totals = {"audit_archived": 0, "chat_deleted": 0, "files_queued": 0}
    pending = {r["org_id"]: {"audit": True, "chat": r["chat_months"] > 0} for r in orgs}
    months = {r["org_id"]: r for r in orgs}
    for _ in range(rounds):
        progressed = False
        for org_id, todo in pending.items():
            if todo["audit"] and months[org_id]["audit_months"] > 0:
                n = conn.execute("SELECT fn_archive_audit_log(%s,%s,%s) AS n",
                                 (org_id, _cutoff(conn, months[org_id]["audit_months"]), batch)).fetchone()["n"]
                totals["audit_archived"] += n
                todo["audit"] = n >= batch
                progressed = progressed or n > 0
            if todo["chat"]:
                out = conn.execute("SELECT fn_purge_chat(%s,%s,%s) AS r",
                                   (org_id, _cutoff(conn, months[org_id]["chat_months"]), batch)).fetchone()["r"]
                totals["chat_deleted"] += out["messages"]
                totals["files_queued"] += out["files_queued"]
                todo["chat"] = out["messages"] >= batch
                progressed = progressed or out["messages"] > 0
            conn.commit()  # release the row locks between batches
        if not progressed:
            break
    return totals
