"""Retention job: chat deletion, audit archive (the log stays append-only), bounded batches, settings text."""
import psycopg
import pytest
from psycopg.rows import dict_row

from db.seed import sid
from modules import jobs
from modules.company import retention
from tests.test_demo_workspace import demo, sql  # noqa: F401 - demo fixture and helpers

ORG = f"/organizations/{sid('org')}"


def run_job(demo):
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        return retention.run(conn)


def set_setting(demo, key, value):
    sql(demo, """INSERT INTO company_setting_values(org_id,key,value) VALUES (%s,%s,%s::jsonb)
                 ON CONFLICT (org_id,key) DO UPDATE SET value=EXCLUDED.value RETURNING key""", sid("org"), key, str(value))


def old_messages(demo, count, age="400 days"):
    """Old text messages in one of the company's threads; returns (thread_id, [message ids])."""
    thread, participant, user = sql(demo, """
        SELECT t.id, p.id, p.user_id FROM chat_threads t JOIN chat_participants p ON p.thread_id=t.id
        WHERE t.org_id=%s ORDER BY t.id, p.id LIMIT 1""", sid("org"))[0]
    ids = [r[0] for r in sql(demo, f"""
        INSERT INTO chat_messages(thread_id, sender_participant_id, sender_user_id, kind, body, created_at)
        SELECT %s, %s, %s, 'text', 'old ' || g, now() - interval '{age}' FROM generate_series(1, %s) g RETURNING id
        """, thread, participant, user, count)]
    return thread, ids


def test_daily_schedule_runs_retention():
    assert "retention" in dict(jobs.SCHEDULES["daily"])


def test_export_link_setting_is_gone_and_the_warning_removed(demo):
    keys = {s["key"]: s for g in demo("GET", ORG + "/settings", "olivia")["groups"] for s in g["settings"]}
    assert "export_link_days" not in keys
    assert {"audit_retention_months", "chat_retention_months"} <= set(keys)
    assert not any("nothing is deleted" in (s["description"] or "") for s in keys.values())
    assert sql(demo, "SELECT count(*) FROM company_setting_definitions WHERE key='export_link_days'")[0][0] == 0


def test_chat_older_than_the_setting_is_deleted_with_attachments_and_files_are_queued(demo):
    thread, ids = old_messages(demo, 3)
    keep = old_messages(demo, 1, "5 days")[1][0]
    cited = old_messages(demo, 1)[1][0]  # old but cited in a dispute: kept
    sql(demo, """INSERT INTO dispute_evidence(dispute_id, party, kind, submitted_by_user_id, chat_message_id)
                 SELECT d.id, 'brand', 'chat_reference', d.requested_by_user_id, %s FROM disputes d LIMIT 1 RETURNING id""", cited)
    file_id = sql(demo, """INSERT INTO files(storage_key, original_name, mime_type, size_bytes, uploaded_by)
                           VALUES ('chat/old.png','old.png','image/png',10,%s) RETURNING id""", sid("user:riya"))[0][0]
    shared = sql(demo, """INSERT INTO files(storage_key, original_name, mime_type, size_bytes, uploaded_by)
                          VALUES ('chat/shared.png','shared.png','image/png',10,%s) RETURNING id""", sid("user:riya"))[0][0]
    sql(demo, "INSERT INTO chat_message_attachments(message_id,file_id) VALUES (%s,%s),(%s,%s) RETURNING id", ids[0], file_id, ids[1], shared)
    sql(demo, """INSERT INTO dispute_evidence(dispute_id, party, kind, submitted_by_user_id, file_id)
                 SELECT d.id, 'brand', 'file', d.requested_by_user_id, %s FROM disputes d LIMIT 1 RETURNING id""", shared)
    sql(demo, "UPDATE chat_messages SET reply_to_message_id=%s WHERE id=%s RETURNING id", ids[0], keep)

    assert run_job(demo)["chat_deleted"] == 0  # setting 0 keeps chat for as long as the company exists
    set_setting(demo, "chat_retention_months", 6)
    result = run_job(demo)
    assert result["chat_deleted"] >= 3 and result["files_queued"] == 1
    left = {r[0] for r in sql(demo, "SELECT id FROM chat_messages WHERE id = ANY(%s)", ids + [keep, cited])}
    assert left == {keep, cited}
    assert sql(demo, "SELECT reply_to_message_id FROM chat_messages WHERE id=%s", keep)[0][0] is None
    assert sql(demo, "SELECT count(*) FROM chat_message_attachments WHERE message_id = ANY(%s)", ids)[0][0] == 0
    assert sql(demo, "SELECT count(*) FROM files WHERE id=%s", file_id)[0][0] == 0
    assert sql(demo, "SELECT storage_key FROM storage_delete_queue") == [("chat/old.png",)]
    assert sql(demo, "SELECT count(*) FROM files WHERE id=%s", shared)[0][0] == 1  # still used as dispute evidence
    assert run_job(demo)["chat_deleted"] == 0  # idempotent


def test_batches_are_bounded_by_database_settings(demo):
    _thread, _ids = old_messages(demo, 7)
    set_setting(demo, "chat_retention_months", 6)
    before = sql(demo, "SELECT count(*) FROM chat_messages WHERE created_at < now() - interval '6 months'")[0][0]
    sql(demo, "UPDATE job_settings SET value=2 WHERE key='retention_batch_size' RETURNING key")
    sql(demo, "UPDATE job_settings SET value=2 WHERE key='retention_max_batches' RETURNING key")
    assert run_job(demo)["chat_deleted"] == 4  # 2 batches of 2
    assert sql(demo, "SELECT count(*) FROM chat_messages WHERE created_at < now() - interval '6 months'")[0][0] == before - 4
    sql(demo, "UPDATE job_settings SET value=50 WHERE key='retention_max_batches' RETURNING key")
    run_job(demo)
    assert sql(demo, "SELECT count(*) FROM chat_messages WHERE created_at < now() - interval '6 months'")[0][0] == 0


def add_audit(demo, age, count=1):
    return [r[0] for r in sql(demo, f"""
        INSERT INTO audit_log(occurred_at, actor_user_id, actor_capacity, on_behalf_of_party, on_behalf_of_org_id, action,
                              entity_type, entity_id)
        SELECT now() - interval '{age}', %s, 'brand_member', 'brand', %s, 'test.old', 'organization', %s
        FROM generate_series(1, %s) RETURNING id""", sid("user:olivia"), sid("org"), sid("org"), count)]


def test_old_audit_rows_move_to_the_archive_and_the_log_stays_append_only(demo):
    old = add_audit(demo, "5 years", 3)
    recent = add_audit(demo, "1 day")[0]
    # Append-only still holds for everyone else: no update, no delete, with or without the flag.
    for statement in ("DELETE FROM audit_log WHERE id=%s", "UPDATE audit_log SET action='x' WHERE id=%s"):
        with pytest.raises(psycopg.errors.RestrictViolation):
            sql(demo, statement, old[0])
    with psycopg.connect(demo.url) as conn, pytest.raises(psycopg.errors.RestrictViolation):
        conn.execute("SELECT set_config('collabonet.audit_archiving','on',true)")
        conn.execute("DELETE FROM audit_log WHERE id=%s", (old[0],))  # flag alone is not enough: no archived copy

    assert run_job(demo)["audit_archived"] >= 3  # default keeps 36 months
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE id = ANY(%s)", old)[0][0] == 0
    assert sql(demo, "SELECT count(*) FROM audit_log_archive WHERE id = ANY(%s) AND action='test.old'", old)[0][0] == 3
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE id=%s", recent)[0][0] == 1
    with pytest.raises(psycopg.errors.RestrictViolation):
        sql(demo, "DELETE FROM audit_log_archive WHERE id=%s", old[0])
    with pytest.raises(psycopg.errors.RestrictViolation):
        sql(demo, "UPDATE audit_log_archive SET action='x' WHERE id=%s", old[0])
    # The setting decides: a company that keeps 120 months loses nothing from the last 5 years.
    set_setting(demo, "audit_retention_months", 120)
    more = add_audit(demo, "5 years")
    run_job(demo)
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE id = ANY(%s)", more)[0][0] == 1
