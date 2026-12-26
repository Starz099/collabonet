"""Creator profile editing, rate suggestions, the private creator-manager channel, saved briefs, leaving an event and
connection drafts, with creator sub-permissions (a manager holds only the keys in their role).

Every request uses a token from POST /api/v1/demo/session, like tests/test_creator_team.py.
"""
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from db.seed import sid
from modules.messaging import attachments
from modules.rbac import keys as k
from tests.test_demo_workspace import demo, sql  # noqa: F401 - demo fixture and helpers

CARA, FARHAN = sid("creator:cara"), sid("creator:farhan")
BASE = f"/creators/{CARA}"
MAX = sid("manager:cara:max")
THREAD = sid("thread:cara")
SUMMER, WINTER, LAUNCH = str(sid("brief:summer")), str(sid("brief:winter")), str(sid("event:launch"))
VIEW = [k.CREATOR_PROFILE_MEDIAKIT_VIEW]


def give(demo, *keys, ask_me_first=False):
    """Give Max a new role holding exactly these keys."""
    role = demo("POST", BASE + "/roles", "cara", 201, json={"name": f"Role {uuid4().hex[:8]}", "permissions": list(keys)})
    demo("PATCH", BASE + f"/managers/{MAX}", "cara", json={"role_id": role["id"], "ask_me_first": ask_me_first})


class FakeS3:
    def __init__(self):
        self.objects = {}

    def generate_presigned_url(self, op, Params, ExpiresIn):
        key = Params["Key"]
        if op == "put_object":  # the browser uploads straight to the quarantine key
            self.objects[key] = {"ContentLength": self.size, "ContentType": Params["ContentType"], "ETag": "x"}
        return f"https://storage.example/{op}/{key}?ttl={ExpiresIn}"

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return self.objects[Key]

    def copy_object(self, Bucket, Key, CopySource, CopySourceIfMatch):
        self.objects[Key] = self.objects[CopySource["Key"]]


@pytest.fixture
def s3(monkeypatch):
    fake = FakeS3()
    fake.size = 2048
    monkeypatch.setattr(attachments, "storage", lambda: (fake, "bucket"))
    return fake


# ---------------------------------------------------------------- options, platforms, languages, discoverability
def test_options_and_limits_come_from_the_database_and_are_enforced(demo):
    options = demo("GET", BASE + "/profile-options", "cara")
    assert [p["code"] for p in options["platforms"]] == [
        r[0] for r in sql(demo, "SELECT code FROM creator_platform_options WHERE is_active ORDER BY sort_order,label")]
    assert {"en", "hi"} <= {x["code"] for x in options["languages"]}
    assert options["limits"]["max_platforms"] == 12 and options["uploads"]["avatar"]["types"]
    give(demo, k.CREATOR_CALENDAR_ENTRIES_VIEW)
    demo("GET", BASE + "/profile-options", "max", 404)  # no profile key in the role

    sql_write(demo, "UPDATE creator_profile_limits SET value=2 WHERE key='max_platforms'")
    three = [{"platform": p, "handle": "cara"} for p in ("instagram", "youtube", "tiktok")]
    demo("PUT", BASE + "/platforms", "cara", 422, json={"platforms": three})
    sql_write(demo, "UPDATE creator_platform_options SET is_active=false WHERE code='tiktok'")
    demo("PUT", BASE + "/platforms", "cara", 422, json={"platforms": [{"platform": "tiktok", "handle": "cara"}]})
    assert "tiktok" not in [p["code"] for p in demo("GET", BASE + "/profile-options", "cara")["platforms"]]
    demo("PUT", BASE + "/platforms", "cara", 422, json={"platforms": [  # the same handle twice
        {"platform": "instagram", "handle": "Cara"}, {"platform": "instagram", "handle": "cara"}]})
    sql_write(demo, "UPDATE creator_profile_limits SET value=1 WHERE key='max_languages'")
    demo("PATCH", BASE + "/profile", "cara", 422, json={"languages": ["English", "Hindi"]})
    demo("PATCH", BASE + "/profile", "cara", 422, json={"languages": ["Klingon"]})


def sql_write(demo, query, *params):
    import psycopg
    with psycopg.connect(demo.url, autocommit=True) as conn:
        conn.execute(query, params)


def test_each_part_of_the_profile_needs_its_own_key(demo):
    before = {p["handle"]: p for p in demo("GET", BASE + "/platforms", "cara")["platforms"]}
    assert before
    handle, kept = next(iter(before.items()))
    row = {"platform": kept["platform"], "handle": handle}

    give(demo, *VIEW, k.CREATOR_PROFILE_MEDIAKIT_EDIT_PLATFORMS)
    saved = demo("PUT", BASE + "/platforms", "max", json={"platforms": [row, {"platform": "podcast", "handle": "@cara.talks"}]})
    by_handle = {p["handle"]: p for p in saved["platforms"]}
    assert by_handle["cara.talks"]["platform"] == "podcast"  # the @ is dropped
    assert by_handle[handle]["followers"] == kept["followers"]  # numbers stay on a handle that remains
    demo("PATCH", BASE + "/profile", "max", 404, json={"bio": "Max edits"})
    demo("PATCH", BASE + "/profile", "max", 404, json={"languages": ["Hindi"]})
    demo("PATCH", BASE + "/profile", "max", 404, json={"portfolio": []})
    demo("POST", BASE + "/media/avatar/uploads", "max", 404, json={"filename": "a.png", "mime_type": "image/png", "size_bytes": 10})

    give(demo, *VIEW, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO, k.CREATOR_PROFILE_MEDIAKIT_EDIT_PORTFOLIO)
    done = demo("PATCH", BASE + "/profile", "max", json={"bio": "Managed bio", "languages": ["Hindi", "en"]})
    assert done["bio"] == "Managed bio" and done["languages"] == ["hi", "en"]  # labels or codes in, codes stored
    demo("PATCH", BASE + "/profile", "max", json={"portfolio": []})
    demo("PUT", BASE + "/platforms", "max", 404, json={"platforms": []})
    # Discoverability is creator-only: a manager gets 403 even with every other key.
    demo("PATCH", BASE + "/profile", "max", 403, json={"is_discoverable": False})
    assert demo("PATCH", BASE + "/profile", "cara", json={"is_discoverable": False})["is_discoverable"] is False
    demo("PATCH", BASE + "/profile", "cara", json={"is_discoverable": True})
    # A manager never sees the private floor or non-public rates.
    assert "floor" not in demo("GET", BASE + "/profile", "max")
    demo("PUT", BASE + "/platforms", "cara", json={"platforms": []})
    assert demo("GET", BASE + "/platforms", "cara")["platforms"] == []


def test_profile_photo_and_cover_use_the_upload_rules(demo, s3):
    give(demo, *VIEW, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO)
    body = {"filename": "me.png", "mime_type": "image/png", "size_bytes": s3.size}
    demo("POST", BASE + "/media/avatar/uploads", "cara", 422, json={**body, "mime_type": "application/pdf"})
    demo("POST", BASE + "/media/avatar/uploads", "cara", 422, json={**body, "size_bytes": 50 * 1024 ** 2})
    prepared = demo("POST", BASE + "/media/avatar/uploads", "max", 201, json=body)
    demo("PUT", BASE + "/media/avatar", "max", 409, json={"file_id": prepared["id"]})  # not finished yet
    assert demo("POST", BASE + f"/media/avatar/uploads/{prepared['id']}/complete", "max")["status"] == "pending"
    demo("POST", BASE + f"/media/cover/uploads/{prepared['id']}/complete", "max", 404)  # wrong purpose
    media = demo("PUT", BASE + "/media/avatar", "max", json={"file_id": prepared["id"]})
    assert media["avatar"]["url"] is None and media["cover"] is None  # no link until the scanner says clean
    demo("PUT", BASE + "/media/avatar", "max", 409, json={"file_id": prepared["id"]})  # an upload is used once
    sql_write(demo, "UPDATE files SET scan_status='clean' WHERE id=%s", prepared["id"])
    assert demo("GET", BASE + "/media", "cara")["avatar"]["url"].startswith("https://storage.example/get_object/")
    assert demo("DELETE", BASE + "/media/avatar", "max")["avatar"] is None
    # Only the uploader can use a prepared file.
    other = demo("POST", BASE + "/media/cover/uploads", "cara", 201, json=body)
    demo("POST", BASE + f"/media/cover/uploads/{other['id']}/complete", "max", 404)
    give(demo, *VIEW)
    demo("PUT", BASE + "/media/cover", "max", 404, json={"file_id": other["id"]})


# ---------------------------------------------------------------- rate suggestions
def test_a_manager_suggests_a_rate_and_the_creator_decides(demo):
    give(demo, *VIEW, k.CREATOR_PROFILE_RATES_SUGGEST)
    line = {"platform": "instagram", "deliverable_type": "Reel", "amount": "12500.00", "currency": "INR"}
    demo("POST", BASE + "/rate-suggestions", "cara", 403, json=line)  # the creator edits rates directly
    demo("POST", BASE + "/rate-suggestions", "max", 422, json={**line, "platform": "nowhere"})
    first = demo("POST", BASE + "/rate-suggestions", "max", 201, json={**line, "note": "Market moved"})
    assert first["status"] == "pending" and first["manager_name"] and first["platform"] == "instagram"
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='rate_suggestion.created' AND recipient_user_id=%s",
               sid("user:cara")) == [(1,)]
    # A newer suggestion for the same rate line replaces the open one.
    second = demo("POST", BASE + "/rate-suggestions", "max", 201, json={**line, "amount": "13000"})
    statuses = {s["id"]: s["status"] for s in demo("GET", BASE + "/rate-suggestions", "max")["suggestions"]}
    assert statuses == {first["id"]: "withdrawn", second["id"]: "pending"}
    assert {s["id"] for s in demo("GET", BASE + "/rate-suggestions", "cara")["suggestions"]} == set(statuses)
    # The manager cannot answer or edit rates.
    demo("POST", BASE + f"/rate-suggestions/{second['id']}/decision", "max", 403, json={"decision": "accepted"})
    demo("PATCH", BASE + "/rates", "max", 403, json={"rates": []})
    demo("POST", BASE + f"/rate-suggestions/{first['id']}/decision", "cara", 409, json={"decision": "accepted"})

    done = demo("POST", BASE + f"/rate-suggestions/{second['id']}/decision", "cara", json={"decision": "accepted"})
    assert done["status"] == "accepted"
    assert sql(demo, """SELECT amount FROM creator_rates WHERE creator_id=%s AND platform='instagram'
        AND lower(deliverable_type)='reel' AND currency='INR'""", CARA) == [(13000,)]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='rate_suggestion.accepted' AND recipient_user_id=%s",
               sid("user:max")) == [(1,)]
    demo("POST", BASE + f"/rate-suggestions/{second['id']}/decision", "cara", 409, json={"decision": "rejected"})

    third = demo("POST", BASE + "/rate-suggestions", "max", 201, json={**line, "amount": "99999", "deliverable_type": "Story"})
    assert demo("POST", BASE + f"/rate-suggestions/{third['id']}/decision", "cara",
                json={"decision": "rejected", "note": "Too high"})["decision_note"] == "Too high"
    assert sql(demo, "SELECT count(*) FROM creator_rates WHERE creator_id=%s AND lower(deliverable_type)='story' AND amount=99999",
               CARA) == [(0,)]
    withdrawn = demo("POST", BASE + "/rate-suggestions", "max", 201, json={**line, "deliverable_type": "Short"})
    assert demo("POST", BASE + f"/rate-suggestions/{withdrawn['id']}/withdraw", "max")["status"] == "withdrawn"
    give(demo, *VIEW)
    demo("POST", BASE + "/rate-suggestions", "max", 404, json=line)
    demo("GET", BASE + "/rate-suggestions", "max", 404)
    assert "min_rate_floor" not in str(demo("GET", BASE + "/rate-suggestions", "cara"))


# ---------------------------------------------------------------- private creator-manager channel
def test_the_creator_manager_channel_is_never_visible_to_the_brand(demo):
    notes = f"/conversations/{THREAD}/notes"
    give(demo, k.CREATOR_INBOX_THREADS_VIEW, k.CREATOR_INBOX_SIDE_CHANNEL_READ, k.CREATOR_INBOX_SIDE_CHANNEL_WRITE)
    demo("POST", notes, "cara", json={"body": "Floor is 9k, do not go below"})
    demo("POST", notes, "max", json={"body": "Brand pushing for 8k"})
    assert {n["body"] for n in demo("GET", notes, "cara")} == {"Floor is 9k, do not go below", "Brand pushing for 8k"}
    assert {n["body"] for n in demo("GET", notes, "max")} == {n["body"] for n in demo("GET", notes, "cara")}
    assert demo("GET", notes, "riya") == []  # the brand contact sees only brand-internal notes
    demo("POST", notes, "riya", json={"body": "Brand internal"})
    assert all("Brand internal" != n["body"] for n in demo("GET", notes, "cara"))
    assert all("Brand internal" != n["body"] for n in demo("GET", notes, "max"))
    # Messages never carry notes.
    messages = str(demo("GET", f"/conversations/{THREAD}/messages", "riya"))
    assert "Floor is 9k" not in messages and "Brand pushing" not in messages
    give(demo, k.CREATOR_INBOX_THREADS_VIEW, k.CREATOR_INBOX_SIDE_CHANNEL_READ)
    assert len(demo("GET", notes, "max")) == 2
    demo("POST", notes, "max", 404, json={"body": "read only"})
    give(demo, k.CREATOR_INBOX_THREADS_VIEW)
    demo("GET", notes, "max", 404)


# ---------------------------------------------------------------- saved briefs and leaving an event
def test_saving_briefs_needs_its_key_and_is_not_held_by_ask_me_first(demo):
    give(demo, k.CREATOR_FINDWORK_BRIEFS_VIEW, ask_me_first=True)
    demo("PUT", BASE + f"/saved-briefs/{SUMMER}", "max", 404)
    give(demo, k.CREATOR_FINDWORK_BRIEFS_VIEW, k.CREATOR_FINDWORK_BRIEFS_SAVE, ask_me_first=True)
    saved = demo("PUT", BASE + f"/saved-briefs/{SUMMER}", "max")  # R1, not binding: not queued
    assert saved["brief_id"] == SUMMER and saved["organization_name"]
    demo("PUT", BASE + f"/saved-briefs/{SUMMER}", "max")  # saving twice changes nothing
    assert sql(demo, "SELECT saved_via_manager_id FROM creator_saved_briefs WHERE creator_id=%s", CARA) == [(MAX,)]
    assert [b["brief_id"] for b in demo("GET", BASE + "/saved-briefs", "cara")["briefs"]] == [SUMMER]
    sql_write(demo, "UPDATE creator_profile_limits SET value=1 WHERE key='max_saved_briefs'")
    demo("PUT", BASE + f"/saved-briefs/{WINTER}", "cara", 409)
    demo("PUT", BASE + f"/saved-briefs/{uuid4()}", "cara", 404)
    demo("DELETE", BASE + f"/saved-briefs/{SUMMER}", "cara")
    assert demo("GET", BASE + "/saved-briefs", "cara")["briefs"] == []
    sql_write(demo, "UPDATE briefs SET status='closed',closed_at=now() WHERE id=%s", WINTER)
    demo("PUT", BASE + f"/saved-briefs/{WINTER}", "cara", 409)  # only an open brief can be saved
    # Each creator keeps their own list.
    assert demo("GET", f"/creators/{FARHAN}/saved-briefs", "farhan")["briefs"] == []
    demo("GET", f"/creators/{FARHAN}/saved-briefs", "cara", 404)


def test_leaving_an_event_is_binding_and_waits_for_the_creator_under_ask_me_first(demo):
    demo("POST", BASE + f"/events/{LAUNCH}/leave", "cara", 404)  # nothing to leave
    joined = demo("POST", BASE + f"/events/{LAUNCH}/join", "cara", 201)
    assert joined["status"] in ("confirmed", "pending_approval")
    give(demo, k.CREATOR_FINDWORK_EVENTS_VIEW, k.CREATOR_FINDWORK_EVENTS_JOIN)
    demo("POST", BASE + f"/events/{LAUNCH}/leave", "max", 404)  # no leave key
    give(demo, k.CREATOR_FINDWORK_EVENTS_VIEW, k.CREATOR_FINDWORK_EVENTS_JOIN, k.CREATOR_FINDWORK_EVENTS_LEAVE,
         ask_me_first=True)
    queued = demo("POST", BASE + f"/events/{LAUNCH}/leave", "max", 202)
    assert queued["queued"] is True
    assert sql(demo, "SELECT status::text FROM event_registrations WHERE id=%s", joined["id"]) == [(joined["status"],)]
    demo("POST", BASE + f"/manager-actions/{queued['action_id']}/approve", "cara")
    assert sql(demo, "SELECT status::text FROM event_registrations WHERE id=%s", joined["id"]) == [("cancelled",)]
    owner = sql(demo, "SELECT user_id FROM org_members WHERE id=(SELECT owner_member_id FROM events WHERE id=%s)", LAUNCH)[0][0]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='registration.cancelled' AND recipient_user_id=%s",
               owner) == [(1,)]
    demo("POST", BASE + f"/events/{LAUNCH}/leave", "cara", 404)  # already left
    # Without Ask me first the manager leaves directly, and the creator can rejoin.
    give(demo, k.CREATOR_FINDWORK_EVENTS_VIEW, k.CREATOR_FINDWORK_EVENTS_JOIN, k.CREATOR_FINDWORK_EVENTS_LEAVE)
    rejoined = demo("POST", BASE + f"/events/{LAUNCH}/join", "max", 201)
    assert demo("POST", BASE + f"/events/{LAUNCH}/leave", "max")["status"] == "cancelled"
    assert sql(demo, "SELECT status::text FROM event_registrations WHERE id=%s", rejoined["id"]) == [("cancelled",)]
    # An event that has started cannot be left.
    again = demo("POST", BASE + f"/events/{LAUNCH}/join", "cara", 201)
    sql_write(demo, "UPDATE events SET starts_at=now()-interval '1 hour' WHERE id=%s", LAUNCH)
    demo("POST", BASE + f"/events/{LAUNCH}/leave", "cara", 409)
    assert sql(demo, "SELECT status::text FROM event_registrations WHERE id=%s", again["id"]) != [("cancelled",)]


# ---------------------------------------------------------------- connections: manager drafts, creator sends
def test_a_manager_drafts_a_connection_request_and_only_the_creator_sends_it(demo):
    give(demo, k.CREATOR_NETWORK_DIRECTORY_VIEW)
    draft = {"to_creator_id": str(FARHAN), "title": "Winter collab", "message": "Shoot together in Goa?"}
    demo("POST", BASE + "/collab-drafts", "max", 404, json=draft)  # no draft key
    give(demo, k.CREATOR_NETWORK_DIRECTORY_VIEW, k.CREATOR_NETWORK_REQUESTS_DRAFT)
    demo("POST", BASE + "/collab-drafts", "max", 422, json={**draft, "to_creator_id": str(CARA)})
    made = demo("POST", BASE + "/collab-drafts", "max", 201, json=draft)
    assert made["status"] == "draft" and made["drafted_by_manager_id"] == str(MAX) and made["to_name"]
    assert sql(demo, "SELECT count(*) FROM notifications WHERE type='collab_draft.created' AND recipient_user_id=%s",
               sid("user:cara")) == [(1,)]
    assert sql(demo, "SELECT count(*) FROM collab_requests WHERE from_creator_id=%s", CARA) == [(0,)]  # nothing sent
    demo("POST", BASE + "/collab-requests", "max", 403, json={"to_creator_id": str(FARHAN), "title": "Direct"})
    demo("POST", BASE + f"/collab-drafts/{made['id']}/send", "max", 403)
    edited = demo("PATCH", BASE + f"/collab-drafts/{made['id']}", "max", json={"title": "Winter collab, Goa"})
    assert edited["title"] == "Winter collab, Goa" and edited["message"] == draft["message"]
    assert [d["id"] for d in demo("GET", BASE + "/collab-drafts", "cara")["drafts"]] == [made["id"]]

    sent = demo("POST", BASE + f"/collab-drafts/{made['id']}/send", "cara", 201)
    assert sent["status"] == "requested" and sent["title"] == "Winter collab, Goa"
    assert sql(demo, "SELECT drafted_by_manager_id,sent_by_user_id FROM collab_requests WHERE id=%s", sent["id"]) == [
        (MAX, sid("user:cara"))]
    assert sql(demo, "SELECT status,collab_request_id FROM creator_collab_drafts WHERE id=%s", made["id"]) == [
        ("sent", sent["id"] if not isinstance(sent["id"], str) else __import__("uuid").UUID(sent["id"]))]
    demo("POST", BASE + f"/collab-drafts/{made['id']}/send", "cara", 404)  # already sent
    assert demo("GET", BASE + "/collab-drafts", "cara")["drafts"] == []

    # A manager sees and discards only their own drafts; the creator can discard any.
    mine = demo("POST", BASE + "/collab-drafts", "max", 201, json=draft)
    sql_write(demo, "UPDATE creator_collab_drafts SET drafted_by_manager_id=NULL WHERE id=%s", mine["id"])
    assert demo("GET", BASE + "/collab-drafts", "max")["drafts"] == []
    demo("DELETE", BASE + f"/collab-drafts/{mine['id']}", "max", 404)
    assert demo("DELETE", BASE + f"/collab-drafts/{mine['id']}", "cara")["status"] == "discarded"
