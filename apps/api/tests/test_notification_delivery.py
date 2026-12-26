"""Outbox delivery: retries with backoff, a dead state, SKIP LOCKED, no double delivery, creator-side routing."""
import pathlib
import re

import psycopg
import pytest
from psycopg.rows import dict_row

from db.seed import sid
from modules.company import notifications
from modules.company.notifications import dispatch
from modules.notify import notify
from tests.test_demo_workspace import demo, sql  # noqa: F401 - demo fixture and helpers

ORG = f"/organizations/{sid('org')}"


def run(demo, fn):
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        return fn(conn)


def drain(demo):
    return run(demo, dispatch)


def add_event(demo, kind="contract.signed"):
    """One outbox row for the seeded deal owner; returns its id."""
    return sql(demo, """
        INSERT INTO notification_outbox(type, org_id, entity_type, entity_id, deal_id, owner_member_ids, payload)
        SELECT %s, d.org_id, 'deal', d.id, d.id, ARRAY[d.owner_member_id], '{"subject":"Retry test"}'
        FROM deals d WHERE d.org_id=%s AND d.owner_member_id IS NOT NULL LIMIT 1 RETURNING id
        """, kind, sid("org"))[0][0]


def row(demo, event_id):
    return run(demo, lambda c: c.execute("SELECT * FROM notification_outbox WHERE id=%s", (event_id,)).fetchone())


def make_due(demo, event_id):
    sql(demo, "UPDATE notification_outbox SET next_attempt_at=now() WHERE id=%s RETURNING id", event_id)


def test_failed_delivery_is_retried_with_backoff_then_dead(demo, monkeypatch):
    drain(demo)
    sql(demo, "UPDATE job_settings SET value=3 WHERE key='notification_max_attempts' RETURNING key")  # stored in the DB
    event_id = add_event(demo)

    def boom(conn, event):
        raise RuntimeError("secret detail that must not be stored")

    real = notifications.deliver
    monkeypatch.setattr(notifications, "deliver", boom)
    assert drain(demo)["failed"] == 1
    first = row(demo, event_id)
    assert first["attempts"] == 1 and first["last_error"] == "RuntimeError"
    assert first["processed_at"] is None and first["dead_at"] is None
    assert sql(demo, "SELECT next_attempt_at > now() + interval '30 seconds' FROM notification_outbox WHERE id=%s", event_id)[0][0]
    assert drain(demo)["failed"] == 0  # not due yet: left alone
    assert row(demo, event_id)["attempts"] == 1
    # The wait doubles with each attempt (base 60s, so 120s after the second failure).
    make_due(demo, event_id)
    drain(demo)
    assert sql(demo, """SELECT next_attempt_at > now() + interval '90 seconds' FROM notification_outbox WHERE id=%s""",
               event_id)[0][0]
    make_due(demo, event_id)
    result = drain(demo)
    dead = row(demo, event_id)
    assert result["dead"] == 1 and dead["attempts"] == 3 and dead["dead_at"] and dead["processed_at"] is None
    assert "secret" not in dead["last_error"]
    # A dead row is not picked again, even when its time comes.
    monkeypatch.setattr(notifications, "deliver", real)
    make_due(demo, event_id)
    assert drain(demo)["processed"] == 0 and row(demo, event_id)["processed_at"] is None


def test_a_row_that_recovers_is_delivered_once(demo, monkeypatch):
    drain(demo)
    event_id = add_event(demo)
    real = notifications.deliver
    calls = []

    def flaky(conn, event):
        calls.append(event["id"])
        if len(calls) == 1:
            raise TimeoutError("down")
        return real(conn, event)

    monkeypatch.setattr(notifications, "deliver", flaky)
    assert drain(demo)["failed"] == 1
    make_due(demo, event_id)
    assert drain(demo)["notified"] >= 1
    done = row(demo, event_id)
    assert done["processed_at"] and done["attempts"] == 1
    # Running the same delivery again (a duplicate dispatch) tells nobody twice.
    event = run(demo, lambda c: c.execute("""
        SELECT o.*, t.title, t.body, t.link_template, t.routed_reason, t.permission_key AS type_permission,
               t.holders_mode, t.grant_flag, t.grant_limit, t.can_disable, t.default_enabled, t.side, NULL AS rule_enabled
        FROM notification_outbox o JOIN notification_types t ON t.type=o.type WHERE o.id=%s""", (event_id,)).fetchone())

    def again(conn):
        real(conn, event)
        conn.commit()

    run(demo, again)
    counts = sql(demo, "SELECT recipient_user_id, count(*) FROM notifications WHERE dedupe_key LIKE %s GROUP BY 1",
                 f"outbox:{event_id}%")
    assert counts and all(n == 1 for _, n in counts)


def test_dispatch_skips_rows_locked_by_another_worker(demo):
    drain(demo)
    event_id = add_event(demo)
    with psycopg.connect(demo.url, row_factory=dict_row) as holder:
        holder.execute("SELECT id FROM notification_outbox WHERE id=%s FOR UPDATE", (event_id,))
        assert drain(demo) == {"processed": 0, "notified": 0, "failed": 0, "dead": 0}  # returns at once, no wait
        holder.rollback()
    assert drain(demo)["processed"] == 1


def test_notify_dedupe_key_is_unique_per_recipient(demo):
    user = sid("user:riya")

    def twice(conn):
        for _ in range(2):
            notify(conn, [user, user, sid("user:aman")], "test.type", "Hello", org_id=sid("org"), dedupe_key="k1")
        conn.commit()

    run(demo, twice)
    assert sql(demo, "SELECT count(*) FROM notifications WHERE dedupe_key='k1'")[0][0] == 2  # one each
    run(demo, lambda c: (notify(c, [user], "test.type", "Plain", org_id=sid("org")), notify(
        c, [user], "test.type", "Plain", org_id=sid("org")), c.commit()))
    assert sql(demo, "SELECT count(*) FROM notifications WHERE title='Plain'")[0][0] == 2  # no key: unchanged behaviour


def test_no_direct_notify_repeats_a_type_that_a_trigger_already_sends(demo):
    """Each type in notification_types is written by an outbox trigger. A direct notify() of the same type
    would deliver the same event twice (the disputes.py bug), so none may exist."""
    triggered = {r[0] for r in sql(demo, "SELECT type FROM notification_types")}
    root = pathlib.Path(__file__).resolve().parent.parent / "modules"
    found = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for call in re.finditer(r"\bnotify\((?:[^()]|\([^()]*\))*?[\"']([a-z_]+\.[a-z_]+)[\"']", text):
            if call.group(1) in triggered:
                found.append(f"{path.name}: {call.group(1)}")
    assert not found, found


# ------------------------------------------------------------------------------------ creator side
def review(demo, decision):
    """Insert a review of the latest submission of a deliverable; the trigger queues the creator-side event."""
    return sql(demo, """
        INSERT INTO deliverable_reviews(submission_id, reviewer_member_id, decision, comments)
        SELECT s.id, d.owner_member_id, %s, 'Looks good' FROM deliverable_submissions s
        JOIN deliverables x ON x.id=s.deliverable_id JOIN deals d ON d.id=x.deal_id
        WHERE d.owner_member_id IS NOT NULL LIMIT 1 RETURNING submission_id
        """, decision)


@pytest.mark.parametrize("decision", ["approved", "changes_requested"])
def test_review_decisions_reach_the_creator_owner_and_permitted_managers_only(demo, decision):
    drain(demo)
    assert review(demo, decision)
    event = sql(demo, "SELECT id, creator_id, deal_id FROM notification_outbox WHERE type=%s AND processed_at IS NULL",
                "deliverable." + decision)
    assert len(event) == 1
    event_id, creator_id, _deal = event[0]
    owner = sql(demo, "SELECT owner_user_id FROM creators WHERE id=%s", creator_id)[0][0]
    # Two managers: one whose role holds the deliverables key (the default), one with it taken away.
    managers = sql(demo, """SELECT manager_user_id FROM creator_managers WHERE creator_id=%s AND status='active'
                            AND revoked_at IS NULL AND manager_user_id IS NOT NULL""", creator_id)
    assert drain(demo)["processed"] >= 1
    told = {r[0] for r in sql(demo, "SELECT recipient_user_id FROM notifications WHERE dedupe_key LIKE %s",
                              f"outbox:{event_id}%")}
    assert owner in told
    allowed = {u for (u,) in managers if run(demo, lambda c, u=u: notifications.creator_grant(
        c, u, creator_id, "creator.deliverables.list.view"))}
    assert told == {owner} | allowed
    rows = sql(demo, "SELECT context_party::text, org_id, creator_id, type, routed_reason, deep_link FROM notifications "
                     "WHERE dedupe_key LIKE %s", f"outbox:{event_id}%")
    assert {(p, o, t, r) for p, o, _c, t, r, _l in rows} == {("creator", None, "deliverable." + decision, "creator_owner")}
    assert all(c == creator_id and link.startswith("/creator/deals/") for _p, _o, c, _t, _r, link in rows)
    # Creator-side types never show in the company's notification settings.
    settings = demo("GET", ORG + "/settings", "olivia")
    assert not any(r["type"].startswith("deliverable.a") for r in settings["notifications"]["rules"])


def test_a_manager_without_the_deliverables_key_is_not_told(demo):
    drain(demo)
    creator_id = sql(demo, """SELECT d.creator_id FROM deliverable_submissions s JOIN deliverables x ON x.id=s.deliverable_id
                              JOIN deals d ON d.id=x.deal_id WHERE d.owner_member_id IS NOT NULL LIMIT 1""")[0][0]
    manager = sql(demo, """SELECT manager_user_id FROM creator_managers WHERE creator_id=%s AND status='active'
                           AND revoked_at IS NULL AND manager_user_id IS NOT NULL LIMIT 1""", creator_id)
    assert manager, "the seed has a manager for this creator"
    manager = manager[0][0]
    assert run(demo, lambda c: notifications.creator_grant(c, manager, creator_id, "creator.deliverables.list.view"))    # Deny the key for this manager with an override, as the creator can in their team screen.
    sql(demo, """
        INSERT INTO creator_manager_overrides(creator_id, manager_id, permission_id, effect)
        SELECT cm.creator_id, cm.id, p.id, 'deny' FROM creator_managers cm
        JOIN permissions p ON p.key='creator.deliverables.list.view'
        WHERE cm.creator_id=%s AND cm.manager_user_id=%s RETURNING id
        """, creator_id, manager)
    assert review(demo, "approved")
    drain(demo)
    told = {r[0] for r in sql(demo, "SELECT recipient_user_id FROM notifications WHERE type='deliverable.approved'")}
    assert manager not in told
    assert sql(demo, "SELECT owner_user_id FROM creators WHERE id=%s", creator_id)[0][0] in told
