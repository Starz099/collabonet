"""Demo creator administration data, loaded with the extras by db.seed (python -m db.seed).

Cara has a pending manager invite, Pranav (Negotiator) sees payment amounts, and Tanvi (Scheduler)
asked for the contract terms of the Summer deal. Cara's payout account is left as it is.
"""
import hashlib
import secrets
from datetime import timedelta

from psycopg.types.json import Jsonb

from .seed import insert, lookup, sid

KEYS: tuple[str, ...] = ()  # demo sign-in keys of the users this module creates
REQUEST = sid("access:cara:scheduler:contract")


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM access_requests WHERE id = %s)", (REQUEST,)).fetchone()[0]


def seed(conn, now) -> None:
    cara, cara_user = sid("creator:cara"), sid("user:cara")
    invite = sid("manager:cara:invite:ops")
    negotiator, scheduler = sid("manager:cara:negotiator"), sid("manager:cara:scheduler")

    # An invited manager has no user until they accept and are verified. Only the token's hash is stored.
    conn.execute(
        """INSERT INTO creator_managers(id,creator_id,invited_email,invite_token_hash,status,role_id,
                                        invited_by_user_id,invite_expires_at)
           VALUES (%s,%s,'ops@talent.example',%s,'invited',%s,%s,now()+interval '7 days')
           ON CONFLICT DO NOTHING""",
        (invite, cara, hashlib.sha256(secrets.token_bytes(32)).digest(),
         sid("creator-role:cara:operator"), cara_user),
    )
    # The "Payment amounts" toggle is an allow override on top of the Negotiator preset.
    conn.execute(
        """INSERT INTO creator_manager_overrides(id,creator_id,manager_id,permission_id,effect,created_at)
           SELECT %s,%s,%s,p.id,'allow',%s FROM permissions p WHERE p.key='creator.payments.view_amounts'
             AND NOT EXISTS (SELECT 1 FROM creator_manager_overrides x WHERE x.manager_id=%s AND x.permission_id=p.id
                             AND x.effect='allow' AND x.deal_id IS NULL AND x.item_key IS NULL
                             AND x.cap_amount IS NULL AND x.valid_until IS NULL)""",
        (sid("override:cara:negotiator:amounts"), cara, negotiator, now - timedelta(days=2), negotiator),
    )
    insert(conn, "access_requests", id=REQUEST, party="creator", creator_id=cara,
           requested_by_user_id=sid("user:scheduler"),
           permission_id=lookup(conn, "SELECT id FROM permissions WHERE key = %s", "creator.contracts.terms.view"),
           resource_type="deal", resource_id=sid("deal:summer"), reason="To check the usage rights before the shoot",
           created_at=now - timedelta(days=1))

    for actor, manager, action, entity_type, entity_id, metadata, at in (
            (cara_user, None, "manager.updated", "creator_manager", negotiator, {"sees_amounts": "True"},
             now - timedelta(days=2)),
            (sid("user:scheduler"), scheduler, "access.requested", "access_request", REQUEST,
             {"permission_key": "creator.contracts.terms.view", "deal_id": str(sid("deal:summer"))}, now - timedelta(days=1)),
            (cara_user, None, "manager.invited", "creator_manager", invite,
             {"role_id": str(sid("creator-role:cara:operator")), "role": "Operator"}, now)):
        conn.execute(
            """INSERT INTO audit_log(occurred_at,actor_user_id,actor_capacity,on_behalf_of_party,on_behalf_of_creator_id,
                                     creator_manager_id,action,entity_type,entity_id,metadata)
               VALUES (%s,%s,%s,'creator',%s,%s,%s,%s,%s,%s)""",
            (at, actor, "manager_on_behalf" if manager else "self", cara, manager, action, entity_type, entity_id,
             Jsonb(metadata)),
        )
