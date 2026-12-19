import os
from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from fastapi import HTTPException

@contextmanager
def connection():
    url = os.getenv("DATABASE_URL")
    if not url:
        raise HTTPException(503, "Database not configured")
    with psycopg.connect(url, row_factory=dict_row, connect_timeout=5) as conn:
        yield conn

def user(conn, subject):
    row = conn.execute("""SELECT id, full_name FROM users
        WHERE neon_auth_subject=%s AND status='active' AND deleted_at IS NULL""", (subject,)).fetchone()
    if not row:
        raise HTTPException(403, "Account not provisioned for messaging")
    return row

def account(conn, row):
    row["sides"] = []
    if conn.execute("""SELECT 1 FROM org_members m JOIN organizations o ON o.id=m.org_id
       WHERE m.user_id=%s AND m.status='active' AND o.status='active' LIMIT 1""",(row["id"],)).fetchone():
        row["sides"].append("brand")
    if conn.execute("""SELECT 1 FROM creators c WHERE c.status='active' AND
       (c.owner_user_id=%s OR EXISTS(SELECT 1 FROM creator_managers cm
         WHERE cm.creator_id=c.id AND cm.manager_user_id=%s AND cm.status='active')) LIMIT 1""",
       (row["id"],row["id"])).fetchone():
        row["sides"].append("creator")
    return row

def event(conn, thread_id, kind):
    conn.execute("INSERT INTO chat_outbox(thread_id,event_type) VALUES (%s,%s)", (thread_id,kind))

def throttle(conn, user_id):
    row = conn.execute("""INSERT INTO chat_rate_limits(user_id,bucket)
        VALUES (%s,date_trunc('minute',now())) ON CONFLICT(user_id,bucket)
        DO UPDATE SET count=chat_rate_limits.count+1 RETURNING count""", (user_id,)).fetchone()
    if row["count"] > 60:
        raise HTTPException(429, "Too many messaging actions; try again shortly")
