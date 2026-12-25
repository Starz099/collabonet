import uuid

import psycopg
import pytest

from db import seed


def one(conn, query, *params):
    return conn.execute(query, params).fetchone()[0]


def counts(url):
    """Row count of every public table, in one round trip."""
    with psycopg.connect(url) as c:
        rows = c.execute(
            """select table_name,
                      (xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I', table_name), false, true, '')))[1]::text::int
                 from information_schema.tables
                where table_schema = 'public' and table_type = 'BASE TABLE' order by 1"""
        ).fetchall()
        return dict(rows)


@pytest.fixture
def seeded(seeded_url):
    return seeded_url


def test_seed_is_idempotent(seeded):
    before = counts(seeded)
    assert seed.run(seeded) == "skipped"
    assert counts(seeded) == before


def test_ids_are_stable_across_databases(seeded):
    with psycopg.connect(seeded) as c:
        assert one(c, "select id from organizations where slug = %s", seed.ORG_SLUG) == seed.sid("org")
        assert one(c, "select id from creators where handle = 'cara.creates'") == seed.sid("creator:cara")
        assert one(c, "select id from creators where handle = 'niaplantbased'") == seed.sid("creator:nia")


def test_people_and_organization(seeded):
    with psycopg.connect(seeded) as c:
        assert one(c, "select count(*) from users") == 20
        assert one(c, "select count(*) from users where password_hash is not null") == 0
        assert one(c, "select count(*) from org_members where status='active'") == 10
        assert one(c, "select count(*) from org_branches") == 5
        assert one(c, "select count(*) from creators") == 9
        assert one(c, "select count(*) from creators where verification_status='verified'") == 5


def test_demo_accounts_cover_custom_roles_and_zero_role_owners(seeded):
    with psycopg.connect(seeded) as c:
        brand_roles = set(c.execute(
            """select distinct r.name
                 from org_member_roles mr
                 join org_roles r on r.id=mr.role_id
                 join org_members m on m.id=mr.member_id
                where m.org_id=%s and mr.revoked_at is null""",
            (seed.sid("org"),),
        ).fetchall())
        creator_roles = set(c.execute(
            """select distinct r.name
                 from creator_managers cm
                 join creator_roles r on r.id=cm.role_id
                where cm.creator_id=%s and cm.status='active' and cm.revoked_at is null""",
            (seed.sid("creator:cara"),),
        ).fetchall())
        assert brand_roles == {
            ("Brand Manager",), ("Branch Manager",), ("Marketing Employee",), ("Finance",), ("Viewer",),
        }
        assert creator_roles == {("Scheduler",), ("Negotiator",), ("Operator",)}
        # The owner has no role assignment at all; ownership is the field.
        assert one(c, """select count(*) from org_member_roles mr join org_members m on m.id=mr.member_id
                         join organizations o on o.id=m.org_id and o.owner_user_id=m.user_id
                         where mr.revoked_at is null""") == 0
        assert one(c, "select count(*) from org_roles where org_id is null") == 0
        assert one(
            c, "select count(*) from v_creator_manager_permissions where manager_id = %s",
            seed.sid("manager:cara:scheduler"),
        ) > 0
        assert one(
            c, "select count(*) from v_creator_manager_permissions where manager_id = %s",
            seed.sid("manager:cara:negotiator"),
        ) > 0


def test_additional_creator_profiles(seeded):
    with psycopg.connect(seeded) as c:
        assert one(c, "select count(*) from creators where handle in ('mayamakes', 'arjunframes', 'nishastyles')") == 3
        assert one(
            c, "select count(*) from creator_platforms where creator_id in "
            "(select id from creators where handle in ('mayamakes', 'arjunframes', 'nishastyles'))"
        ) == 5
        assert one(c, "select count(*) from creator_rates where creator_id = %s", seed.sid("creator:maya")) == 2


def test_roles_resolve_to_expected_permissions(seeded):
    with psycopg.connect(seeded) as c:
        q = ("select count(*) from v_org_member_permissions where member_id = %s and permission_key = %s")
        assert one(c, q, seed.sid("member:bela"), "org.contracts.signature.sign") == 1
        assert one(c, q, seed.sid("member:riya"), "org.contracts.signature.sign") == 0
        assert one(c, q, seed.sid("member:riya"), "org.payments.release.execute") >= 1
        mq = "select count(*) from v_creator_manager_permissions where manager_id = %s and permission_key = %s"
        assert one(c, mq, seed.sid("manager:cara:max"), "creator.deliverables.work.submit") == 1
        assert one(c, mq, seed.sid("manager:cara:max"), "creator.money.payout.change") == 0


def test_briefs_and_events(seeded):
    with psycopg.connect(seeded) as c:
        statuses = dict(c.execute("select title, status::text from briefs").fetchall())
        assert statuses == {"Summer Cooler Reel Campaign": "open", "Monsoon Launch (draft)": "draft"}
        assert one(c, "select count(*) from events where status='published'") == 2
        assert one(c, "select count(*) from event_registrations where status='confirmed'") == 1
        assert one(c, "select count(*) from applications where status='applied'") == 1


def test_outreach_and_chat_follow_the_acceptance_gate(seeded):
    with psycopg.connect(seeded) as c:
        assert one(c, "select state::text from outreach_claims where released_at is null") == "engaged"
        assert one(c, "select status::text from invitations") == "accepted"
        assert one(c, "select count(*) from chat_thread_origins") == 3
        assert one(c, "select count(*) from chat_messages") == 9
        assert one(c, "select count(*) from chat_participants where is_primary_contact") == 1
        assert one(c, "select chip::text from v_outreach_chip where creator_id = %s", seed.sid("creator:cara")) == "engaged"


def test_creator_friends_have_accepted_chat_threads(seeded):
    with psycopg.connect(seeded) as c:
        assert one(c, "select count(*) from creator_connections where status='accepted'") == 2
        assert one(c, "select count(*) from collab_requests where status='accepted'") == 2
        assert one(c, "select count(*) from chat_threads where thread_type='creator_creator'") == 2
        assert one(c, "select count(*) from chat_thread_origins where origin_type='collab_request'") == 2
        assert one(c, "select count(*) from chat_messages where thread_id=%s",
                   seed.sid("thread:network:nia-kabir")) == 3
        assert one(c, "select count(*) from chat_messages where thread_id=%s",
                   seed.sid("thread:network:kabir-maya")) == 3


def test_deal_is_signed_funded_and_active(seeded):
    with psycopg.connect(seeded) as c:
        status, funding, total = c.execute("select status::text, funding_status::text, total_amount from deals").fetchone()
        assert (status, funding, int(total)) == ("active", "held", 10000)
        assert one(c, "select status::text from contract_versions") == "signed"
        assert one(c, "select count(*) from contract_signatures") == 2
        assert one(c, "select count(*) from milestones") == 2 and one(c, "select count(*) from deliverables") == 2
        assert one(c, "select sum(amount) from payment_ledger where direction = 'in'") == 10000
        approved = one(c, "select count(*) from deliverables where status = 'approved'")
        assert approved == 1


def test_release_needed_a_second_approver(seeded):
    with psycopg.connect(seeded) as c:
        row = c.execute("select requires_second_approval, release_limit_snapshot, second_approver_member_id, "
                        "requested_by_member_id, status::text from payment_releases").fetchone()
        assert row[0] is True and int(row[1]) == 5000
        assert row[2] == seed.sid("member:fiona") and row[2] != row[3]
        assert row[4] == "approved"


def test_payee_is_the_creators_own_payout_account(seeded):
    with psycopg.connect(seeded) as c:
        payee, owner = c.execute(
            "select d.payee_payout_account_id, a.creator_id from deals d "
            "join creator_payout_accounts a on a.id = d.payee_payout_account_id").fetchone()
        assert payee == seed.sid("payout:cara") and owner == seed.sid("creator:cara")


def test_immutable_rows_stay_immutable_after_seed(seeded):
    with psycopg.connect(seeded, autocommit=True) as c:
        for stmt in ("update payment_ledger set amount = 1", "delete from audit_log",
                     "update contract_versions set total_amount = 1"):
            with pytest.raises(psycopg.Error):
                c.execute(stmt)


def test_production_guard(monkeypatch, db_url):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(SystemExit, match="production"):
        seed.run(db_url)
    with psycopg.connect(db_url) as c:
        assert one(c, "select count(*) from users") == 0
    assert seed.run(db_url, allow_production=True) == "seeded"


def test_requires_migrated_schema(empty_db_url):
    with pytest.raises(SystemExit, match="migrate"):
        seed.run(empty_db_url)


def test_failure_leaves_no_partial_data(monkeypatch, db_url):
    def boom(conn, now):
        raise RuntimeError("boom")

    monkeypatch.setattr(seed, "seed_deal", boom)
    with pytest.raises(RuntimeError, match="boom"):
        seed.run(db_url)
    with psycopg.connect(db_url) as c:
        assert one(c, "select count(*) from users") == 0
        assert one(c, "select count(*) from organizations") == 0
    monkeypatch.undo()
    assert seed.run(db_url) == "seeded"


def test_sid_is_deterministic_and_unique():
    assert seed.sid("a") == seed.sid("a") != seed.sid("b")
    assert isinstance(seed.sid("a"), uuid.UUID)
