"""The scheduled outreach job: expire claims, warn and release idle owners, escalate unanswered handoffs.

Safe to run repeatedly. Every period comes from the company's org_settings row.
"""
from modules.notify import holders, member_users, notify
from modules.rbac import keys as k

# Idle claims that may be warned or released: past the soft lock, no invite waiting on the creator, no open deal.
_IDLE = """
    FROM outreach_claims c JOIN org_settings s ON s.org_id=c.org_id JOIN creators cr ON cr.id=c.creator_id
    WHERE c.released_at IS NULL AND c.state<>'claimed'
      AND NOT EXISTS (SELECT 1 FROM invitations i WHERE i.claim_id=c.id AND i.status='invited')
      AND NOT EXISTS (SELECT 1 FROM deals d WHERE d.org_id=c.org_id AND d.creator_id=c.creator_id
                        AND d.status NOT IN ('completed','cancelled'))
"""
_CLAIM = "SELECT c.id,c.org_id,c.creator_id,c.owner_member_id,c.state::text AS state,cr.display_name"


def _tell_owner(conn, claim, kind, title, body):
    notify(conn, member_users(conn, [claim["owner_member_id"]]), kind, title, body=body, org_id=claim["org_id"],
           entity_type="outreach_claim", entity_id=claim["id"], reason="relationship_owner")


def expire(conn):
    conn.execute("UPDATE invitations SET status='expired',updated_at=now() WHERE status='invited' AND expires_at<=now()")
    return conn.execute("""
        UPDATE outreach_claims SET released_at=now(),release_reason='lock_expired'
        WHERE released_at IS NULL AND state='claimed' AND claim_expires_at<=now()
        """).rowcount


def release_idle(conn):
    """Releases only owners who were warned the full warning period ago, so a late job never skips the warning."""
    released = 0
    for claim in conn.execute(_CLAIM + _IDLE + """
            AND c.last_owner_activity_at<=now()-make_interval(days => s.owner_inactive_days)
            AND c.inactivity_warning_sent_at<=now()-make_interval(
                    days => s.owner_inactive_days-s.owner_inactive_warning_days)
            FOR UPDATE OF c SKIP LOCKED
            """).fetchall():
        if not conn.execute("SELECT fn_release_claim_if_idle(%s,'owner_inactive',true) AS done",
                            (claim["id"],)).fetchone()["done"]:
            continue
        released += 1
        if claim["state"] == "engaged":
            # The previous owner stays the preferred contact for a while (a hint, not a lock).
            conn.execute("""
                UPDATE brand_creator_relationships r SET last_owner_member_id=%s,preferred_contact_member_id=%s,
                    preferred_contact_until=now()+make_interval(days => s.preferred_contact_days),updated_at=now()
                FROM org_settings s WHERE s.org_id=r.org_id AND r.org_id=%s AND r.creator_id=%s
                """, (claim["owner_member_id"], claim["owner_member_id"], claim["org_id"], claim["creator_id"]))
        _tell_owner(conn, claim, "outreach.released", f"{claim['display_name']} was released",
                    "No activity for too long. Anyone in the company can claim this creator now.")
    return released


def warn_idle(conn):
    claims = conn.execute(_CLAIM + ",s.owner_inactive_days-s.owner_inactive_warning_days AS days_left" + _IDLE + """
        AND c.inactivity_warning_sent_at IS NULL
        AND c.last_owner_activity_at<=now()-make_interval(days => s.owner_inactive_warning_days)
        FOR UPDATE OF c SKIP LOCKED
        """).fetchall()
    for claim in claims:
        conn.execute("UPDATE outreach_claims SET inactivity_warning_sent_at=now() WHERE id=%s", (claim["id"],))
        _tell_owner(conn, claim, "outreach.inactive_warning", f"Follow up with {claim['display_name']}",
                    f"The relationship is released in {claim['days_left']} day(s) unless you act.")
    return len(claims)


def escalate(conn):
    due = conn.execute("""
        UPDATE outreach_handoff_requests r SET status='escalated',current_level='branch_manager'
        FROM outreach_claims c
        WHERE c.id=r.claim_id AND c.released_at IS NULL AND r.status='pending' AND r.kind<>'notify_when_free'
          AND r.due_at<=now()
        RETURNING r.id,r.org_id,r.requested_by_member_id,c.branch_id,c.owner_member_id
        """).fetchall()
    for request in due:
        excluded = set(member_users(conn, [request["requested_by_member_id"], request["owner_member_id"]]))
        deciders = [u for u in holders(conn, request["org_id"], k.ORG_OUTREACH_HANDOFF_ESCALATE_DECIDE,
                                       branch=request["branch_id"]) if u not in excluded]
        notify(conn, deciders, "handoff.escalated", "A handoff request needs a decision",
               body="The relationship owner did not reply in time.", org_id=request["org_id"],
               entity_type="handoff_request", entity_id=request["id"], reason="escalation")
    return len(due)


def notify_free(conn):
    free = conn.execute("""
        UPDATE outreach_handoff_requests r SET status='fulfilled'
        FROM outreach_claims c, creators cr
        WHERE c.id=r.claim_id AND cr.id=r.creator_id AND r.kind='notify_when_free' AND r.status='pending'
          AND c.released_at IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM outreach_claims live WHERE live.org_id=r.org_id
                            AND live.creator_id=r.creator_id AND live.released_at IS NULL)
        RETURNING r.id,r.org_id,r.requested_by_member_id,cr.display_name
        """).fetchall()
    for request in free:
        notify(conn, member_users(conn, [request["requested_by_member_id"]]), "outreach.available",
               f"{request['display_name']} is available", org_id=request["org_id"],
               entity_type="handoff_request", entity_id=request["id"], reason="requester")
    return len(free)


def run(conn):
    # Release before warn: one run never warns and releases the same claim.
    return {"expired_claims": expire(conn), "released_idle": release_idle(conn), "warned": warn_idle(conn),
            "escalated": escalate(conn), "available_notices": notify_free(conn)}
