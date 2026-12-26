"""Demo agency story, loaded with the extras by db.seed (python -m db.seed).

Talent Desk (an agency company, verified, owner Max) has three things going on with creators who switched on
"open to agencies":

* Nisha is represented: Pranav manages her through the agency, in a role she built from the Negotiator template.
* Dev has a request waiting, proposing Pranav, sent two days ago. Switch to Dev to accept or decline it.
* Maya declined Talent Desk five days ago, so the 30 day cooldown is running.

Cara is open to agencies too. Sign in as Max, open Find creators, and propose Max to Cara to walk the whole flow.
The day counts come from the agency_rules table, not from this file.
"""
from datetime import timedelta

from psycopg.types.json import Jsonb

from .seed import sid

KEYS: tuple[str, ...] = ()  # every person here is an existing demo persona
OPEN = ("cara", "dev", "maya", "nisha", "esha")
AGENCY = sid("org:talent-desk")


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM agency_representations WHERE id = %s)",
                        (sid("representation:talent:nisha"),)).fetchone()[0]


def seed(conn, now) -> None:
    from .seed_roles import create_creator_role

    conn.execute("UPDATE creators SET open_to_agencies = true WHERE id = ANY(%s)", ([sid(f"creator:{k}") for k in OPEN],))
    max_user, pranav = sid("user:max"), sid("member:talent:negotiator")
    expiry = conn.execute("SELECT value FROM agency_rules WHERE key = 'request_expiry_days'").fetchone()[0]

    # Nisha: active, Pranav manages her as the agency's staffer.
    nisha = sid("creator:nisha")
    role = create_creator_role(conn, nisha, "Negotiator", role_id=sid("creator-role:nisha:negotiator"))
    manager = sid("manager:nisha:pranav")
    conn.execute("""
        INSERT INTO creator_managers(id, creator_id, manager_user_id, invited_email, status, role_id, ask_me_first,
            invited_by_user_id, invited_at, accepted_at, verified_at, via_org_id)
        VALUES (%s,%s,%s,%s,'active',%s,false,%s,%s,%s,%s,%s)
        """, (manager, nisha, sid("user:negotiator"), "negotiator@talent.example", role, sid("user:nisha"),
              now - timedelta(days=12), now - timedelta(days=11), now - timedelta(days=11), AGENCY))
    conn.execute("""
        INSERT INTO agency_representations(id, agency_org_id, creator_id, proposed_member_id, staffer_member_id,
            manager_id, status, message, suggested_role_key, requested_by_user_id, expires_at, decided_at, created_at)
        VALUES (%s,%s,%s,%s,%s,%s,'active','We place beauty and style creators with launch campaigns.','negotiator',
                %s,%s,%s,%s)
        """, (sid("representation:talent:nisha"), AGENCY, nisha, pranav, pranav, manager, max_user,
              now - timedelta(days=12) + timedelta(days=expiry), now - timedelta(days=11), now - timedelta(days=12)))

    # Dev: a request is waiting for an answer.
    conn.execute("""
        INSERT INTO agency_representations(id, agency_org_id, creator_id, proposed_member_id, status, message,
            suggested_role_key, requested_by_user_id, expires_at, created_at)
        VALUES (%s,%s,%s,%s,'pending','We work with travel creators across India and would like Pranav to manage you.',
                'negotiator',%s,%s,%s)
        """, (sid("representation:talent:dev"), AGENCY, sid("creator:dev"), pranav, max_user,
              now - timedelta(days=2) + timedelta(days=expiry), now - timedelta(days=2)))

    # Maya: declined, still inside the cooldown.
    conn.execute("""
        INSERT INTO agency_representations(id, agency_org_id, creator_id, proposed_member_id, status, message,
            requested_by_user_id, expires_at, decided_at, created_at)
        VALUES (%s,%s,%s,%s,'declined','We would like to represent you for food launches.',%s,%s,%s,%s)
        """, (sid("representation:talent:maya"), AGENCY, sid("creator:maya"), pranav, max_user,
              now - timedelta(days=9) + timedelta(days=expiry), now - timedelta(days=5), now - timedelta(days=9)))

    conn.execute("""
        INSERT INTO audit_log(occurred_at, actor_user_id, actor_capacity, on_behalf_of_party, on_behalf_of_org_id,
                              action, entity_type, entity_id, metadata)
        VALUES (%s,%s,'brand_member','brand',%s,'representation.requested','agency_representation',%s,%s)
        """, (now - timedelta(days=12), max_user, AGENCY, sid("representation:talent:nisha"),
              Jsonb({"creator_id": str(nisha)})))

