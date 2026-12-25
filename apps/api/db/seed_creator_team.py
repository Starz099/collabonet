"""Demo creator team, loaded with the extras by db.seed (python -m db.seed).

Farhan built a "Deal Desk" role from the Negotiator template. Arjun works inside it and has a per-deal
override on the Delhi street food deal that ends in two weeks, plus a pending access request. Nisha has
the same role with Ask me first on and one application waiting for Farhan's approval. Esha (an existing
demo persona) has a pending invite to manage Farhan: switch to her in the demo picker to accept it.
"""
import hashlib
import secrets
from datetime import timedelta

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .seed import lookup, sid

KEYS: tuple[str, ...] = ()  # every person here is an existing demo persona
ROLE = sid("creator-role:farhan:deal-desk")
TEMPLATE = "negotiator"


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM creator_roles WHERE id = %s)", (ROLE,)).fetchone()[0]


def template_keys(conn, key):
    """Permission keys of a creator template, expanded exactly as GET /role-templates does."""
    from modules.rbac.role_router import templates_for

    factory, conn.row_factory = conn.row_factory, dict_row
    try:
        template = next(t for t in templates_for(conn, "creator") if t["key"] == key)
    finally:
        conn.row_factory = factory
    return [p["key"] for p in template["permissions"]]


def permission(conn, key):
    return lookup(conn, "SELECT id FROM permissions WHERE key = %s", key)


def seed(conn, now) -> None:
    farhan, farhan_user = sid("creator:farhan"), sid("user:farhan")
    arjun, nisha, invite = sid("manager:farhan:arjun"), sid("manager:farhan:nisha"), sid("manager:farhan:invite:esha")
    deal, brief = sid("deal:street"), sid("brief:winter")

    conn.execute("INSERT INTO creator_roles(id,creator_id,name,description,created_at) VALUES (%s,%s,%s,%s,%s)",
                 (ROLE, farhan, "Deal Desk", "Started from the Negotiator template: briefs, chat and terms.",
                  now - timedelta(days=10)))
    keys = template_keys(conn, TEMPLATE)
    conn.execute("""
        INSERT INTO creator_role_permissions(role_id,permission_id)
        SELECT %s,id FROM permissions WHERE key=ANY(%s) AND module IS NOT NULL AND is_delegable AND NOT owner_only
        """, (ROLE, keys))

    for manager, user, email, ask in ((arjun, "arjun", "arjun@creators.example", False),
                                      (nisha, "nisha", "nisha@creators.example", True)):
        conn.execute("""
            INSERT INTO creator_managers(id,creator_id,manager_user_id,invited_email,status,role_id,ask_me_first,
                invited_by_user_id,invited_at,accepted_at,verified_at)
            VALUES (%s,%s,%s,%s,'active',%s,%s,%s,%s,%s,%s)
            """, (manager, farhan, sid(f"user:{user}"), email, ROLE, ask, farhan_user, now - timedelta(days=9),
                  now - timedelta(days=8), now - timedelta(days=8)))
    # Only the token's hash is stored; the invite is addressed to Esha's sign-in email.
    conn.execute("""
        INSERT INTO creator_managers(id,creator_id,invited_email,invite_token_hash,status,role_id,invited_by_user_id,
            invite_expires_at)
        VALUES (%s,%s,'esha@creators.example',%s,'invited',%s,%s,%s)
        """, (invite, farhan, hashlib.sha256(secrets.token_bytes(32)).digest(), ROLE, farhan_user,
              now + timedelta(days=6)))

    # Arjun may see the deliverables of the street food deal for two more weeks.
    conn.execute("""
        INSERT INTO creator_manager_overrides(id,creator_id,manager_id,permission_id,effect,deal_id,valid_until,
            granted_by_user_id,created_at)
        VALUES (%s,%s,%s,%s,'allow',%s,%s,%s,%s)
        """, (sid("override:farhan:arjun:street:deliverables"), farhan, arjun,
              permission(conn, "creator.deliverables.list.view"), deal, now + timedelta(days=14), farhan_user,
              now - timedelta(days=3)))
    conn.execute("""
        INSERT INTO access_requests(id,party,creator_id,requested_by_user_id,permission_id,resource_type,resource_id,
            reason,created_at)
        VALUES (%s,'creator',%s,%s,%s,'deal',%s,%s,%s)
        """, (sid("access:farhan:arjun:street:money"), farhan, sid("user:arjun"),
              permission(conn, "creator.money.status.view"), deal, "To chase the brand about the first payment",
              now - timedelta(hours=20)))

    # Nisha applied to the winter brief while Ask me first is on: it waits for Farhan.
    summary = "Nisha Kapoor wants to: Apply with pitch and quote"
    action = sid("manager-action:farhan:nisha:winter")
    conn.execute("""
        INSERT INTO creator_manager_actions(id,creator_id,manager_id,permission_id,action,summary,payload,
            requested_by_user_id,created_at,expires_at)
        VALUES (%s,%s,%s,%s,'apply',%s,%s,%s,%s,%s)
        """, (action, farhan, nisha, permission(conn, "creator.findwork.briefs.apply"), summary,
              Jsonb({"method": "POST", "path": f"/api/v1/creators/{farhan}/applications", "query": "",
                     "body": {"brief_id": str(brief),
                              "pitch": "Street food fits winter citrus well: a tasting walk through Old Delhi."}}),
              sid("user:nisha"), now - timedelta(hours=5), now + timedelta(days=7) - timedelta(hours=5)))

    for at, actor, manager, act, entity_type, entity_id, metadata in (
            (now - timedelta(days=9), farhan_user, None, "manager.invited", "creator_manager", arjun,
             {"role": "Deal Desk", "template_key": TEMPLATE}),
            (now - timedelta(days=8), sid("user:arjun"), arjun, "manager.accepted", "creator_manager", arjun, {}),
            (now - timedelta(days=8), sid("user:nisha"), nisha, "manager.accepted", "creator_manager", nisha, {}),
            (now - timedelta(days=3), farhan_user, None, "manager.override_added", "creator_manager", arjun,
             {"key": "creator.deliverables.list.view", "deal_id": str(deal)}),
            (now - timedelta(hours=20), sid("user:arjun"), arjun, "access.requested", "access_request",
             sid("access:farhan:arjun:street:money"), {"permission_key": "creator.money.status.view"}),
            (now - timedelta(hours=5), sid("user:nisha"), nisha, "manager_action.queued", "creator_manager_action",
             action, {"key": "creator.findwork.briefs.apply"}),
            (now, farhan_user, None, "manager.invited", "creator_manager", invite,
             {"role": "Deal Desk", "email": "esha@creators.example"})):
        conn.execute("""
            INSERT INTO audit_log(occurred_at,actor_user_id,actor_capacity,on_behalf_of_party,on_behalf_of_creator_id,
                                  creator_manager_id,action,entity_type,entity_id,metadata)
            VALUES (%s,%s,%s,'creator',%s,%s,%s,%s,%s,%s)
            """, (at, actor, "manager_on_behalf" if manager else "self", farhan, manager, act, entity_type, entity_id,
                  Jsonb(metadata)))
