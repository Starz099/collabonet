"""Company centre: notifications, audit filters and export, settings, dashboard, setup checklist, ownership."""
import psycopg
from psycopg.rows import dict_row

from db.seed import sid
from modules.company.notifications import dispatch
from tests.test_demo_workspace import demo, sql, step_up  # noqa: F401 - demo fixture and helpers

ORG = f"/organizations/{sid('org')}"


def execute(demo, query, *params):
    with psycopg.connect(demo.url) as conn:
        return conn.execute(query, params).fetchall() if query.lstrip().upper().startswith("SELECT") else conn.execute(query, params)


def drain(demo):
    # Reads no longer dispatch: the 5-minute job does. Tests run it by hand.
    with psycopg.connect(demo.url, row_factory=dict_row) as conn:
        return dispatch(conn)


# ------------------------------------------------------------------------------------ notifications
def test_notifications_route_by_ownership_and_permission(demo):
    # The seed ran with the triggers installed: Cara's acceptance of Riya's invite is waiting in the outbox.
    assert sql(demo, "SELECT count(*) FROM notification_outbox WHERE processed_at IS NULL")[0][0] > 0
    assert demo("GET", ORG + "/notifications", "riya")["unread_count"] == 0  # a read does not dispatch
    drain(demo)
    riya = demo("GET", ORG + "/notifications", "riya")
    assert riya["unread_count"] >= 1
    kinds = {n["type"] for n in riya["notifications"]}
    assert "invite.responded" in kinds
    mine = next(n for n in riya["notifications"] if n["type"] == "invite.responded")
    assert mine["routed_reason"] == "relationship_owner" and mine["title"].startswith("Invite ")
    # The invite belongs to Riya: Aman (another branch, same role) is not told.
    aman = demo("GET", ORG + "/notifications", "aman")
    theirs = {n["entity_id"] for n in aman["notifications"] if n["type"] == "invite.responded"}
    assert not theirs & {n["entity_id"] for n in riya["notifications"] if n["type"] == "invite.responded"}
    # Nothing leaks across people or companies.
    demo("GET", ORG + "/notifications", "cara", 404)
    demo("GET", ORG + "/notifications", None, 401)

    # Read, unread, read-all.
    first = demo("POST", f"{ORG}/notifications/{mine['id']}/read", "riya")
    assert first["notification"]["read_at"] and first["unread_count"] == riya["unread_count"] - 1
    again = demo("POST", f"{ORG}/notifications/{mine['id']}/read", "riya", json={"read": False})
    assert again["notification"]["read_at"] is None and again["unread_count"] == riya["unread_count"]
    demo("POST", f"{ORG}/notifications/{mine['id']}/read", "aman", 404)  # someone else's
    assert demo("POST", ORG + "/notifications/read-all", "riya")["unread_count"] == 0
    assert demo("GET", ORG + "/notifications/unread-count", "riya")["unread_count"] == 0
    assert demo("GET", ORG + "/notifications", "riya", params={"unread": True})["notifications"] == []


def test_new_events_notify_the_right_people_and_rules_can_switch_types_off(demo):
    org = sid("org")
    drain(demo)  # the seed events
    # An approval request names the key that decides it: holders of that key are told, the requester is not.
    pending = sql(demo, "SELECT subject_id FROM approval_requests WHERE required_permission='org.approvals.brief_publish.decide'")
    assert pending
    subject = str(pending[0][0])

    def told(who):
        drain(demo)
        return [n for n in demo("GET", ORG + "/notifications", who)["notifications"]
                if n["type"] == "approval.needed" and n["entity_id"] == subject]

    assert told("bela") and told("bela")[0]["deep_link"] == "/brand/approvals"
    assert not told("riya")  # the requester
    assert not told("aman")  # a Marketing Employee holds no decide key
    # The company switches a type off; later events of that type are dropped, required ones cannot be.
    demo("PUT", ORG + "/settings/notifications", "riya", 404, json={"rules": {"application.received": False}})
    demo("PUT", ORG + "/settings/notifications", "olivia", 422, json={"rules": {"ownership.transferred": False}})
    demo("PUT", ORG + "/settings/notifications", "olivia", 422, json={"rules": {"nope": False}})
    rules = demo("PUT", ORG + "/settings/notifications", "olivia", json={"rules": {"application.received": False}})
    assert next(r for r in rules["notifications"]["rules"] if r["type"] == "application.received")["enabled"] is False
    before = demo("GET", ORG + "/notifications", "riya")["notifications"]
    execute(demo, """
        INSERT INTO applications(org_id,brief_id,creator_id,submitted_by_user_id,pitch,status)
        SELECT %s,%s,c.id,c.owner_user_id,'Hello','applied' FROM creators c
        WHERE NOT EXISTS (SELECT 1 FROM invitations i WHERE i.brief_id=%s AND i.creator_id=c.id)
          AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.brief_id=%s AND a.creator_id=c.id) LIMIT 1
        """, org, sid("brief:summer"), sid("brief:summer"), sid("brief:summer"))
    assert sql(demo, "SELECT count(*) FROM notification_outbox WHERE type='application.received' AND processed_at IS NULL")[0][0] == 1
    drain(demo)
    after = demo("GET", ORG + "/notifications", "riya")["notifications"]
    assert len(after) == len(before)  # switched off


# ------------------------------------------------------------------------------------ audit
def test_audit_filters_are_permission_scoped_and_export_is_gated_limited_and_logged(demo):
    # Marketing Employee holds no audit key at all; Branch Manager holds own, activity and payments for the branch.
    demo("GET", ORG + "/audit-log", "riya", 404)
    demo("GET", ORG + "/audit-log/filters", "riya", 404)
    demo("GET", ORG + "/audit-log", "cara", 404)
    demo("POST", ORG + "/audit-log/export", "riya", 404, json={})
    viewer = demo("GET", ORG + "/audit-log/filters", "viewer")
    assert [c["key"] for c in viewer["categories"]] == ["activity", "money", "security"] and viewer["can_export"] is False
    demo("POST", ORG + "/audit-log/export", "viewer", 404, json={})
    branch = demo("GET", ORG + "/audit-log/filters", "branch-manager")
    assert [c["key"] for c in branch["categories"]] == ["activity", "money"]  # no security key
    me = demo("GET", "/users/me", "branch-manager")["id"]  # no security key: only their own actions show as security
    assert {e["actor_user_id"] for e in demo("GET", ORG + "/audit-log", "branch-manager", params={"category": "security"})["entries"]} <= {me}
    # The owner sees every category and can filter.
    everything = demo("GET", ORG + "/audit-log", "olivia", params={"limit": 200})["entries"]
    assert {e["category"] for e in everything} >= {"activity"}
    filters = demo("GET", ORG + "/audit-log/filters", "olivia")
    assert [c["key"] for c in filters["categories"]] == ["activity", "money", "security"]
    assert filters["can_export"] is True and filters["actions"]
    action = filters["actions"][0]
    only = demo("GET", ORG + "/audit-log", "olivia", params={"action": action})["entries"]
    assert only and {e["action"] for e in only} == {action}
    assert demo("GET", ORG + "/audit-log", "olivia", params={"category": "nope"})["entries"] == []
    assert demo("GET", ORG + "/audit-log", "olivia", params={"date_from": "2999-01-01"})["entries"] == []
    page = demo("GET", ORG + "/audit-log", "olivia", params={"limit": 1})
    assert len(page["entries"]) == 1 and page["next_offset"] == 1

    # Export: needs the key, a fresh verification, and respects the daily limit; each export is logged.
    body = {"category": "activity"}
    demo("POST", ORG + "/audit-log/export", "olivia", 403, json=body)
    proof = step_up(demo, "olivia", "export_data", "organization", sid("org"))
    exported = demo("POST", ORG + "/audit-log/export", "olivia", json={**body, "step_up_event_id": proof})
    assert exported["content"].startswith("occurred_at,category,action") and exported["row_count"] > 0
    demo("POST", ORG + "/audit-log/export", "olivia", 403, json={**body, "step_up_event_id": proof})  # single use
    logged = demo("GET", ORG + "/audit-log", "olivia", params={"action": "audit.exported"})["entries"]
    assert logged and logged[0]["category"] == "security" and logged[0]["metadata"]["rows"] == exported["row_count"]
    demo("PATCH", ORG + "/settings", "olivia", json={"values": {"audit_export_daily_limit": 1},
                                                     "step_up_event_id": step_up(demo, "olivia", "security_change", "organization", sid("org"))})
    demo("POST", ORG + "/audit-log/export", "olivia", 429,
         json={**body, "step_up_event_id": step_up(demo, "olivia", "export_data", "organization", sid("org"))})


# ------------------------------------------------------------------------------------ settings
def test_settings_follow_permissions_definitions_and_step_up(demo):
    demo("GET", ORG + "/settings", "viewer", 404)  # the Viewer role has no settings key
    settings = demo("GET", ORG + "/settings", "olivia")
    groups = {g["key"]: {s["key"]: s for s in g["settings"]} for g in settings["groups"]}
    assert set(groups) == {"general", "retention"}
    assert groups["general"]["timezone"]["options"] and groups["general"]["timezone"]["value"] == "UTC"
    assert all(s["editable"] for g in groups.values() for s in g.values())
    assert settings["notifications"]["editable"] is True
    # Nothing about claim minutes, cooldown or inactivity here: another owner builds those.
    assert not {"claim_lock_minutes", "decline_cooldown_days", "owner_inactive_days"} & {k for g in groups.values() for k in g}

    demo("GET", ORG + "/settings", "cara", 404)
    demo("PATCH", ORG + "/settings", "riya", 404, json={"values": {"locale": "en-US"}})
    demo("PATCH", ORG + "/settings", "olivia", 422, json={"values": {}})
    demo("PATCH", ORG + "/settings", "olivia", 422, json={"values": {"made_up": 1}})
    demo("PATCH", ORG + "/settings", "olivia", 422, json={"values": {"locale": "xx"}})
    demo("PATCH", ORG + "/settings", "olivia", 422, json={"values": {"timezone": "Not/AZone"}})
    changed = demo("PATCH", ORG + "/settings", "olivia", json={"values": {"locale": "en-US", "timezone": "Asia/Kolkata"}})
    general = {s["key"]: s["value"] for g in changed["groups"] if g["key"] == "general" for s in g["settings"]}
    assert general["locale"] == "en-US" and general["timezone"] == "Asia/Kolkata"

    # Retention is risk 3: needs a fresh verification, and the limits come from the definition.
    demo("PATCH", ORG + "/settings", "olivia", 403, json={"values": {"audit_retention_months": 48}})
    proof = lambda: step_up(demo, "olivia", "security_change", "organization", sid("org"))
    demo("PATCH", ORG + "/settings", "olivia", 422, json={"values": {"audit_retention_months": 1}, "step_up_event_id": proof()})
    saved = demo("PATCH", ORG + "/settings", "olivia", json={"values": {"audit_retention_months": 48}, "step_up_event_id": proof()})
    assert {s["key"]: s["value"] for g in saved["groups"] for s in g["settings"]}["audit_retention_months"] == 48
    audit = demo("GET", ORG + "/audit-log", "olivia", params={"action": "settings.updated"})["entries"]
    assert audit and "audit_retention_months" in audit[0]["metadata"]

    # Bela (Brand Manager) holds all four settings keys.
    bela = demo("GET", ORG + "/settings", "bela")
    assert all(s["editable"] for g in bela["groups"] for s in g["settings"]) and bela["notifications"]["editable"]


# ------------------------------------------------------------------------------------ dashboard
def test_dashboard_widgets_and_setup_checklist_follow_permissions_and_real_data(demo):
    owner = demo("GET", ORG + "/dashboard", "olivia")
    assert [w["key"] for w in owner["widgets"]] == ["tasks", "pipeline", "money", "team"]
    assert owner["currency"] == "INR"
    metrics = {m["key"]: m for w in owner["widgets"] for m in w["metrics"]}
    assert metrics["active_members"]["value"] >= 5 and metrics["active_members"]["scope"] == "organization"
    assert metrics["live_deals"]["value"] >= 1
    riya = demo("GET", ORG + "/dashboard", "riya")
    riya_widgets = {w["key"] for w in riya["widgets"]}
    assert "tasks" in riya_widgets and "pipeline" in riya_widgets
    assert "money" not in riya_widgets  # Marketing Employee has no money view
    assert {m["scope"] for w in riya["widgets"] if w["key"] == "pipeline" for m in w["metrics"]} <= {"own", "branch"}
    demo("GET", ORG + "/dashboard", "cara", 404)

    # Checklist: computed from real rows, shown only for steps the viewer can act on.
    checklist = demo("GET", ORG + "/setup-checklist", "olivia")
    done = {i["key"]: i["done"] for i in checklist["items"]}
    assert done["first_role"] is True and done["first_staff"] is not None and done["portfolio"] in (True, False)
    assert checklist["total"] == len(done) and checklist["done_count"] == sum(done.values())
    assert "two_factor" in done  # owner-only step
    assert "two_factor" not in {i["key"] for i in demo("GET", ORG + "/setup-checklist", "riya")["items"]}
    assert done["branches"] is True  # the seed has a second branch
    # One location: the step is open until the company says so in Settings.
    execute(demo, "UPDATE org_branches SET status='archived', archived_at=now() WHERE org_id=%s AND id<>%s", sid("org"), sid("branch:mum"))
    assert {i["key"]: i["done"] for i in demo("GET", ORG + "/setup-checklist", "olivia")["items"]}["branches"] is False
    demo("PATCH", ORG + "/settings", "olivia", json={"values": {"single_location": True}})
    assert {i["key"]: i["done"] for i in demo("GET", ORG + "/setup-checklist", "olivia")["items"]}["branches"] is True
    # The profile step reads real columns: blank the description and it reopens.
    execute(demo, "UPDATE organizations SET description=NULL WHERE id=%s", sid("org"))
    assert {i["key"]: i["done"] for i in demo("GET", ORG + "/setup-checklist", "olivia")["items"]}["portfolio"] is False


# ------------------------------------------------------------------------------------ ownership
def test_transfer_ownership_and_close_company_are_owner_only_with_step_up(demo):
    panel = demo("GET", ORG + "/owner", "olivia")
    assert panel["company_name"] and {c["name"] for c in panel["candidates"]} >= {"Riya Mumbai"}
    assert {b["key"] for b in panel["blockers"]} == {"live_deals", "held_funds", "open_disputes", "pending_releases"}
    for who in ("bela", "riya", "fiona", "cara"):
        demo("GET", ORG + "/owner", who, 404)
    riya = str(sid("member:riya"))
    body = {"new_owner_member_id": riya, "confirm_name": panel["company_name"]}
    demo("POST", ORG + "/owner/transfer", "bela", 404, json=body)
    demo("POST", ORG + "/owner/transfer", "olivia", 403, json=body)  # no proof
    proof = lambda: step_up(demo, "olivia", "owner_change", "organization", sid("org"))
    demo("POST", ORG + "/owner/transfer", "olivia", 422, json={**body, "confirm_name": "wrong", "step_up_event_id": proof()})
    demo("POST", ORG + "/owner/transfer", "olivia", 422,
         json={**body, "new_owner_member_id": str(sid("member:olivia")), "step_up_event_id": proof()})
    done = demo("POST", ORG + "/owner/transfer", "olivia", json={**body, "step_up_event_id": proof()})
    assert done["owner_name"] == "Riya Mumbai"
    assert sql(demo, "SELECT owner_user_id FROM organizations WHERE id=%s", sid("org"))[0][0] == sid("user:riya")
    demo("GET", ORG + "/owner", "olivia", 404)  # no longer the owner
    assert demo("GET", ORG + "/owner", "riya")["company_name"]
    assert demo("GET", ORG + "/audit-log", "riya", params={"action": "org.ownership_transferred"})["entries"]
    drain(demo)
    told = demo("GET", ORG + "/notifications", "olivia")["notifications"]
    assert any(n["type"] == "ownership.transferred" for n in told)

    # Closing: blocked while deals are live; names the blockers.
    close = {"confirm_name": panel["company_name"], "reason": "Test"}
    riya_proof = lambda: step_up(demo, "riya", "owner_change", "organization", sid("org"))
    blocked = demo("POST", ORG + "/owner/close", "riya", 409, json={**close, "step_up_event_id": riya_proof()})
    assert blocked["detail"]["code"] == "close_blocked" and blocked["detail"]["blockers"]
    execute(demo, "UPDATE deals SET status='cancelled', cancelled_at=now() WHERE org_id=%s AND status NOT IN ('draft','completed','cancelled')", sid("org"))
    # Wrong name is refused; with nothing live left, the owner closes the company and access ends.
    demo("POST", ORG + "/owner/close", "riya", 422, json={**close, "confirm_name": "nope", "step_up_event_id": riya_proof()})
    demo("POST", ORG + "/owner/close", "riya", 403, json=close)
    assert {b["key"] for b in demo("GET", ORG + "/owner", "riya")["blockers"] if b["count"]} == {"held_funds", "open_disputes"}  # seeded releases are all paid
    execute(demo, "DELETE FROM company_close_blockers")  # the checks are configuration: with none left, nothing blocks
    demo("POST", ORG + "/owner/close", "riya", json={**close, "step_up_event_id": riya_proof()})
    assert sql(demo, "SELECT status::text, closed_at IS NOT NULL FROM organizations WHERE id=%s", sid("org"))[0] == ("closed", True)
    demo("GET", ORG + "/dashboard", "riya", 404)

def test_creator_bell_shows_only_the_callers_own_rows(demo):
    base = f"/creators/{sid('creator:cara')}/notifications"
    execute(demo, "INSERT INTO notifications(recipient_user_id,context_party,creator_id,type,title) "
                  "VALUES (%s,'creator',%s,'test.ping','Ping')", sid("user:cara"), sid("creator:cara"))
    mine = demo("GET", base, "cara")
    row = next(n for n in mine["notifications"] if n["title"] == "Ping")
    assert mine["unread_count"] >= 1
    demo("GET", base, "riya", 404)  # a brand employee is not this creator
    demo("GET", base, None, 401)
    demo("POST", f"{base}/{row['id']}/read", "riya", 404)
    assert demo("POST", f"{base}/{row['id']}/read", "cara")["unread_count"] == mine["unread_count"] - 1
    assert demo("POST", base + "/read-all", "cara")["unread_count"] == 0
    assert demo("GET", base + "/unread-count", "cara")["unread_count"] == 0
