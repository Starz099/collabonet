"""Helpers shared by the campaign, payment and network routers."""
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from modules.messaging.repository import event
from .access import missing
from .outreach import lock_pair


def membership(conn, uid, org_id):
    row = conn.execute("""
        SELECT m.id, m.home_branch_id, a.approval_limit, a.signing_limit, a.release_limit, a.spend_limit,
               COALESCE(a.is_authorized_signatory,false) AS is_authorized_signatory, COALESCE(a.is_funder,false) AS is_funder
        FROM org_members m JOIN organizations o ON o.id=m.org_id AND o.status='active'
        LEFT JOIN org_member_authority a ON a.member_id=m.id
        WHERE m.org_id=%s AND m.user_id=%s AND m.status='active'
        """, (org_id, uid)).fetchone()
    if row is None:
        raise missing()
    return row


def consume_step_up(conn, uid, step_up_id, purpose, entity_type, entity_id):
    """Use a fresh, single-use verification for a privileged money action."""
    proof = conn.execute("""
        UPDATE step_up_events SET consumed_at=now()
        WHERE id=%s AND user_id=%s AND purpose=%s AND entity_type=%s AND entity_id=%s AND succeeded
          AND consumed_at IS NULL AND created_at BETWEEN now()-interval '10 minutes' AND now()
          AND (expires_at IS NULL OR expires_at>now())
        RETURNING id, method
        """, (step_up_id, uid, purpose, entity_type, entity_id)).fetchone()
    if proof is None:
        raise HTTPException(403, "A fresh verification for this action is required")
    return proof


def audit(conn, uid, action, entity_type, entity_id, *, org_id=None, creator_id=None, deal_id=None,
          manager_id=None, metadata=None):
    capacity = "manager_on_behalf" if manager_id else ("brand_member" if org_id else "self")
    party = "brand" if org_id else ("creator" if creator_id else None)
    conn.execute("""
        INSERT INTO audit_log(actor_user_id,actor_capacity,on_behalf_of_party,on_behalf_of_org_id,
            on_behalf_of_creator_id,creator_manager_id,action,entity_type,entity_id,deal_id,metadata)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (uid, capacity, party, org_id, creator_id, manager_id, action, entity_type, entity_id, deal_id,
              Jsonb(metadata or {})))


def engage_relationship(conn, org_id, creator_id, member_id, branch_id, *, brief_id=None, event_id=None):
    """Inbound acceptance makes the campaign owner the relationship owner when nobody else holds it."""
    lock_pair(conn, org_id, creator_id)
    claim = conn.execute("SELECT * FROM fn_claim_creator(%s,%s,%s,%s,%s,%s)",
                         (org_id, creator_id, member_id, branch_id, brief_id, event_id)).fetchone()
    if claim["granted"] and claim["state"] != "engaged":
        conn.execute("""
            UPDATE outreach_claims SET state='engaged',engaged_at=COALESCE(engaged_at,now()),last_owner_activity_at=now()
            WHERE id=%s AND released_at IS NULL
            """, (claim["claim_id"],))
    conn.execute("""
        INSERT INTO brand_creator_relationships(org_id,creator_id,first_engaged_at,last_engaged_at)
        VALUES (%s,%s,now(),now())
        ON CONFLICT (org_id,creator_id) DO UPDATE SET last_engaged_at=now(),updated_at=now(),
            ended_at=NULL,end_reason=NULL,ended_by_member_id=NULL
        """, (org_id, creator_id))
    return claim


def open_brand_thread(conn, org_id, creator_id, origin_type, origin_id, contact_member_id, branch_id):
    """Open (or reuse) the brand-creator thread once an application or walk-in spot is accepted."""
    key = ":".join(sorted((str(org_id), str(creator_id))))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (key,))
    thread = conn.execute("""
        INSERT INTO chat_threads(thread_type,org_id,creator_id) VALUES ('brand_creator',%s,%s)
        ON CONFLICT (org_id,creator_id) WHERE thread_type='brand_creator'
        DO UPDATE SET archived_at=NULL RETURNING id
        """, (org_id, creator_id)).fetchone()["id"]
    column = {"application": "application_id", "event_registration": "registration_id"}[origin_type]
    conn.execute(f"INSERT INTO chat_thread_origins(thread_id,origin_type,{column}) VALUES (%s,%s,%s)",
                 (thread, origin_type, origin_id))
    conn.execute("""
        INSERT INTO chat_participants(thread_id,user_id,side,label)
        SELECT %s,c.owner_user_id,'creator','Creator' FROM creators c WHERE c.id=%s
        ON CONFLICT DO NOTHING
        """, (thread, creator_id))
    conn.execute("""
        INSERT INTO chat_participants(thread_id,user_id,side,org_member_id,label,branch_id,is_primary_contact)
        SELECT %s,m.user_id,'brand',m.id,o.name || ', contact ' || u.full_name,%s,
               NOT EXISTS (SELECT 1 FROM chat_participants p WHERE p.thread_id=%s AND p.side='brand'
                           AND p.is_primary_contact AND p.removed_at IS NULL)
        FROM org_members m JOIN users u ON u.id=m.user_id JOIN organizations o ON o.id=m.org_id
        WHERE m.id=%s AND m.status='active' AND u.status='active' AND u.deleted_at IS NULL
        ON CONFLICT DO NOTHING
        """, (thread, branch_id, thread, contact_member_id))
    event(conn, thread, "conversation.updated")
    return thread
