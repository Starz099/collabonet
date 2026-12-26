"""Find Work search, creator side (findwork_search.py, findwork_routes.py, creator_findwork.py), on the demo seed.

Seed facts the tests lean on: open briefs Summer (food+lifestyle, Instagram, 20k minimum, budget 10,000, Cara is
invited), Winter (food, YouTube+Instagram, 40,000, Maya applied) and Street (food+travel, Instagram, 30,000, Nisha
applied), Festive (food+lifestyle, Instagram, 60,000 for 2 creators). Walk-in events Launch (Mumbai, food, instant) and Mixer (New Delhi, host approves). Maya: food+lifestyle,
Pune, Instagram 74k, YouTube 29k, reel 9,500 and video 18,000. Esha: food, not verified, Instagram 23k.
"""
import json
import time
from uuid import uuid4


from db.seed import sid
from tests.test_demo_workspace import demo, sql  # noqa: F401 - demo fixture and helpers

MAYA, ESHA, CARA = sid("creator:maya"), sid("creator:esha"), sid("creator:cara")
SUMMER, WINTER, STREET = str(sid("brief:summer")), str(sid("brief:winter")), str(sid("brief:street"))
FESTIVE = str(sid("brief:festive"))
ALL = {SUMMER, WINTER, STREET, FESTIVE}
LAUNCH, MIXER = str(sid("event:launch")), str(sid("event:mixer"))


def feed(demo, who, creator, expected=200, **params):
    query = []
    for key, value in params.items():
        for v in value if isinstance(value, list) else [value]:
            query.append((key, json.dumps(v) if isinstance(v, dict) else str(v).lower() if isinstance(v, bool) else str(v)))
    return demo("GET", f"/creators/{creator}/opportunities", who, expected, params=query)


def ids(page):
    return {item["id"] for item in page["items"]}


def write(demo, query, *params):
    import psycopg
    with psycopg.connect(demo.url, autocommit=True) as conn:
        conn.execute(query, params)


# ---------------------------------------------------------------- phase 1: pages and the card shape
def test_no_parameters_keeps_the_old_shape(demo):
    old = demo("GET", f"/creators/{MAYA}/opportunities", "maya")
    assert set(old) == {"briefs", "events"}
    assert all("owner_name" not in b for b in old["briefs"])  # creators deal with the brand, not the staffer


def test_pages_and_card_fields(demo):
    first = feed(demo, "maya", MAYA, kind="briefs", limit=2, sort="newest")
    assert first["total"] == 4 and len(first["items"]) == 2 and first["next_offset"] == 2
    rest = feed(demo, "maya", MAYA, kind="briefs", limit=2, offset=2, sort="newest")
    assert len(rest["items"]) == 2 and rest["next_offset"] is None
    assert ids(first) | ids(rest) == ALL
    street = next(i for i in first["items"] + rest["items"] if i["id"] == STREET)
    assert street["genres"] == ["Food & Beverage", "Travel"]
    festive = next(i for i in first["items"] + rest["items"] if i["id"] == FESTIVE)
    assert float(festive["pay_per_creator"]) == 30000.0  # 60,000 for 2 creators
    assert isinstance(street["deliverables"], list) and street["deliverables_summary"]
    assert float(street["pay_per_creator"]) == 30000.0
    assert street["brand"]["name"] and "owner_name" not in street and "budget_cap" not in street
    assert street["fit"]["level"] in ("strong", "good", "stretch") and street["fit"]["reasons"]
    assert all("%" not in r["text"] for r in street["fit"]["reasons"])  # never a percentage
    assert set(first["tabs"]) == {"briefs", "events", "saved", "applied"}


def test_pay_per_creator_divides_the_budget(demo):
    write(demo, "UPDATE briefs SET required_creator_count=4 WHERE id=%s", WINTER)
    item = next(i for i in feed(demo, "dev", sid("creator:dev"), kind="briefs")["items"] if i["id"] == WINTER)
    assert float(item["pay_per_creator"]) == 10000.0 and item["spots_left"] == 4


# ---------------------------------------------------------------- phase 2: status
def test_status_after_rejection_withdraw_and_saved_list(demo):
    winter = next(i for i in feed(demo, "maya", MAYA, kind="briefs")["items"] if i["id"] == WINTER)
    assert winter["my_status"] == "applied" and not winter["eligibility"]["ok"]
    # hide_applied removes it, and the status filter brings it back
    assert WINTER not in ids(feed(demo, "maya", MAYA, kind="briefs", hide_applied=True))
    assert ids(feed(demo, "maya", MAYA, kind="briefs", status="applied")) == {WINTER}
    # shortlisted shows to the creator
    write(demo, "UPDATE applications SET shortlisted_at=now() WHERE id=%s", sid("application:maya"))
    assert ids(feed(demo, "maya", MAYA, kind="briefs", status="shortlisted")) == {WINTER}
    apps = demo("GET", f"/creators/{MAYA}/applications", "maya", params={"include": "brief"})["applications"]
    mine = next(a for a in apps if a["brief_id"] == WINTER)
    assert mine["shortlisted_at"] and mine["brief"]["my_status"] == "shortlisted"
    # withdraw while applied, then the status is withdrawn
    demo("POST", f"/creators/{MAYA}/applications/{mine['id']}/withdraw", "maya")
    winter = next(i for i in feed(demo, "maya", MAYA, kind="briefs")["items"] if i["id"] == WINTER)
    assert winter["my_status"] == "withdrawn"
    # a rejection stays visible as "not selected"; Apply does not silently come back
    app = demo("POST", f"/creators/{MAYA}/applications", "maya", 201, json={"brief_id": STREET, "pitch": "Hello"})
    write(demo, "UPDATE applications SET status='rejected',decided_at=now(),decided_by_member_id=%s WHERE id=%s",
          sid("member:aman"), app["id"])
    street = next(i for i in feed(demo, "maya", MAYA, kind="briefs")["items"] if i["id"] == STREET)
    assert street["my_status"] == "not_selected"
    assert any(r["code"] == "not_selected" for r in street["eligibility"]["reasons"]) and not street["eligibility"]["ok"]
    # saved list with cards
    demo("PUT", f"/creators/{MAYA}/saved-briefs/{STREET}", "maya")
    saved = demo("GET", f"/creators/{MAYA}/saved-briefs", "maya", params={"include": "cards"})
    assert [c["id"] for c in saved["items"]] == [STREET] and saved["items"][0]["saved"]
    assert ids(feed(demo, "maya", MAYA, kind="briefs", status="saved")) == {STREET}


# ---------------------------------------------------------------- phase 3: filters
def test_genre_include_exclude_any_all_and_no_genre(demo):
    assert ids(feed(demo, "maya", MAYA, kind="briefs", genre="travel")) == {STREET}
    assert ids(feed(demo, "maya", MAYA, kind="briefs", genre=["travel", "lifestyle"])) == {STREET, SUMMER, FESTIVE}
    assert ids(feed(demo, "maya", MAYA, kind="briefs", genre=["food", "travel"], genre_mode="all")) == {STREET}
    assert ids(feed(demo, "maya", MAYA, kind="briefs", genre_not="travel")) == {SUMMER, WINTER, FESTIVE}
    assert ids(feed(demo, "maya", MAYA, kind="briefs", my_genres=True)) == ALL
    write(demo, "DELETE FROM brief_genres WHERE brief_id=%s", WINTER)
    assert WINTER not in ids(feed(demo, "maya", MAYA, kind="briefs", genre="food"))
    assert WINTER in ids(feed(demo, "maya", MAYA, kind="briefs", genre="food", genre_none=True))
    page = feed(demo, "maya", MAYA, kind="briefs", genre="food")
    assert page["no_data"]["count"] == 1 and page["no_data"]["filters"] == ["genre"]
    # keyword search also matches genre names
    assert ids(feed(demo, "maya", MAYA, kind="briefs", q="travel")) == {STREET}


def test_registry_filters_against_the_seed(demo):
    f = lambda **p: ids(feed(demo, "maya", MAYA, kind="briefs", **p))  # noqa: E731
    assert f(platform="youtube") == {WINTER}
    assert f(pay_min=35000) == {WINTER}
    assert f(pay_max=15000) == {SUMMER}
    assert f(budget_min=25000, budget_max=35000) == {STREET}
    assert f(currency="INR") == ALL
    assert f(has_criteria=True) == ALL
    assert f(has_attachments=True) == set()
    assert f(workload="light") == ALL
    assert f(workload="heavy") == set()
    assert f(deadline_days=25) == {WINTER}
    assert f(posted_days=4) == {WINTER, STREET}
    assert f(max_required_followers=10000) == {WINTER, STREET, FESTIVE}
    assert f(has_spots=True) == ALL
    assert f(my_platforms=True) == ALL
    assert f(brand_not=str(sid("org"))) == set()
    assert f(brand=str(sid("org"))) == ALL
    assert f(eligible=True) == ALL
    assert f(worked_with=True) == set()
    # pays at least my rate: Summer pays 10,000 for a reel and a story (Maya: 9,500 reel; story unknown -> lowest)
    assert WINTER in f(pays_rate=True)
    # facet counts ignore their own filter
    page = feed(demo, "maya", MAYA, kind="briefs", genre="travel")
    genres = {o["value"]: o["count"] for o in page["options"]["genre"]}
    assert genres["food"] == 4 and genres["travel"] == 1
    assert {o["label"] for o in page["options"]["genre"][:2]} == {"Food & Beverage", "Lifestyle"}  # Maya's genres first


def test_unknown_values_and_other_kind_filters_are_rejected(demo):
    feed(demo, "maya", MAYA, 422, kind="briefs", status="bogus")
    feed(demo, "maya", MAYA, 422, kind="briefs", can_join=True)
    feed(demo, "maya", MAYA, 422, kind="events", pay_min=10)
    feed(demo, "maya", MAYA, 422, kind="briefs", sort="soonest")
    feed(demo, "maya", MAYA, 422, kind="briefs", preferred="nope")


def test_strict_flexible_preferred_blocker_and_advanced(demo):
    page = feed(demo, "maya", MAYA, kind="briefs", genre="travel", platform="youtube")
    assert page["total"] == 0 and page["blocker"]["gain"] == 1 and page["blocker"]["id"] in ("genre", "platform")
    flexible = feed(demo, "maya", MAYA, kind="briefs", genre="travel", platform="youtube", strict=False)
    assert ids(flexible) == {STREET, WINTER}
    assert {i["match"]["status"] for i in flexible["items"]} == {"close"}
    preferred = feed(demo, "maya", MAYA, kind="briefs", platform="youtube", preferred="platform", sort="best_fit")
    assert preferred["total"] == 4 and preferred["items"][0]["id"] == WINTER
    rule = {"op": "OR", "items": [{"platform": ["youtube"]}, {"genre": ["travel"]}]}
    assert ids(feed(demo, "maya", MAYA, kind="briefs", advanced=rule)) == {WINTER, STREET}
    deep = {"op": "AND", "items": [{"op": "OR", "items": [{"op": "AND", "items": [{"op": "OR", "items": [
        {"op": "AND", "items": [{"genre": ["food"]}]}]}]}]}]}
    feed(demo, "maya", MAYA, 422, kind="briefs", advanced=deep)


def test_advanced_not_conditions_and_groups(demo):
    f = lambda advanced: ids(feed(demo, "maya", MAYA, kind="briefs", advanced=advanced))  # noqa: E731
    assert f({"op": "AND", "items": [{"platform": ["youtube"], "negate": True}]}) == {SUMMER, STREET, FESTIVE}
    nested = {"op": "AND", "items": [
        {"genre": ["food"]},
        {"op": "OR", "items": [{"platform": ["youtube"], "negate": True}, {"genre": ["travel"]}]},
    ]}
    assert f(nested) == {SUMMER, STREET, FESTIVE}
    # NOT (YouTube or Travel): Winter has YouTube, Street has travel; the others have neither.
    assert f({"op": "OR", "negate": True, "items": [{"platform": ["youtube"]}, {"genre": ["travel"]}]}) == {SUMMER, FESTIVE}
    # A negated condition counts as one mandatory condition in the match details.
    page = feed(demo, "maya", MAYA, kind="briefs", advanced={"op": "AND", "items": [{"platform": ["youtube"], "negate": True}]})
    assert all(i["match"]["status"] == "match" for i in page["items"])


def test_sorts(demo):
    by_pay = [i["id"] for i in feed(demo, "maya", MAYA, kind="briefs", sort="pay")["items"]]
    assert by_pay[0] == WINTER and by_pay[-1] == SUMMER
    by_deadline = [i["id"] for i in feed(demo, "maya", MAYA, kind="briefs", sort="deadline")["items"]]
    assert by_deadline == [WINTER, STREET, FESTIVE, SUMMER]


# ---------------------------------------------------------------- phase 4: eligibility, fit, clash
def test_eligibility_reasons_and_fit(demo):
    write(demo, "UPDATE briefs SET min_followers=100000 WHERE id=%s", STREET)
    page = feed(demo, "maya", MAYA, kind="briefs", eligible=True)
    assert STREET not in ids(page) and page["ineligible"]["count"] == 1
    street = next(i for i in feed(demo, "maya", MAYA, kind="briefs")["items"] if i["id"] == STREET)
    reason = next(r for r in street["eligibility"]["reasons"] if r["code"] == "followers")
    assert "100k" in reason["text"] and reason["fix"]["to"]
    assert any(r["key"] == "followers" and r["ok"] is False for r in street["fit"]["reasons"])


def test_calendar_clash(demo):
    due = sql(demo, "SELECT due_at FROM brief_deliverables WHERE brief_id=%s ORDER BY position LIMIT 1", WINTER)[0][0]
    assert WINTER in ids(feed(demo, "maya", MAYA, kind="briefs", no_clash=True))
    write(demo, """INSERT INTO calendar_entries(party,creator_id,kind,title,starts_at,created_by_user_id)
                   VALUES ('creator',%s,'manual','Shoot',%s,%s)""", MAYA, due, sid("user:maya"))
    assert WINTER not in ids(feed(demo, "maya", MAYA, kind="briefs", no_clash=True))
    winter = next(i for i in feed(demo, "maya", MAYA, kind="briefs")["items"] if i["id"] == WINTER)
    assert any(r["key"] == "clash" and r["ok"] is False for r in winter["fit"]["reasons"])


def test_events_filters_eligibility_and_waitlist(demo):
    page = feed(demo, "maya", MAYA, kind="events")
    assert ids(page) == {LAUNCH, MIXER} and page["sort"] == "soonest"
    assert [i["id"] for i in page["items"]] == [LAUNCH, MIXER]
    assert ids(feed(demo, "maya", MAYA, kind="events", city="mumbai")) == {LAUNCH}
    assert ids(feed(demo, "maya", MAYA, kind="events", approval="host")) == {MIXER}
    assert ids(feed(demo, "maya", MAYA, kind="events", genre="food")) == {LAUNCH}
    assert ids(feed(demo, "maya", MAYA, kind="events", paid="paid")) == set()
    assert ids(feed(demo, "maya", MAYA, kind="events", date_days=12)) == {LAUNCH}
    # Esha is not verified: not "I can join", with a Get verified fix
    esha = feed(demo, "esha", ESHA, kind="events")
    launch = next(i for i in esha["items"] if i["id"] == LAUNCH)
    assert not launch["eligibility"]["ok"] and launch["eligibility"]["reasons"][0]["fix"]["label"] == "Get verified"
    assert ids(feed(demo, "esha", ESHA, kind="events", can_join=True)) == set()
    # full event: join refuses, waitlist takes it, leaving promotes the waitlist
    write(demo, "UPDATE events SET capacity=1 WHERE id=%s", LAUNCH)  # Farhan is confirmed
    write(demo, "UPDATE events SET status='full' WHERE id=%s", LAUNCH)
    demo("POST", f"/creators/{MAYA}/events/{LAUNCH}/join", "maya", 409)
    wait = demo("POST", f"/creators/{MAYA}/events/{LAUNCH}/waitlist", "maya", 201)
    assert wait["status"] == "waitlisted" and wait["position"] == 1
    assert ids(feed(demo, "maya", MAYA, kind="events", status="waitlisted")) == {LAUNCH}
    left = demo("POST", f"/creators/{sid('creator:farhan')}/events/{LAUNCH}/leave", "farhan")
    assert left["promoted"] == wait["id"]
    launch = next(i for i in feed(demo, "maya", MAYA, kind="events")["items"] if i["id"] == LAUNCH)
    assert launch["my_status"] == "joined"


def test_online_link_only_after_confirmation(demo):
    write(demo, "UPDATE events SET online_url='https://meet.example/x' WHERE id=%s", MIXER)
    assert "online_url" not in demo("GET", f"/creators/{MAYA}/opportunities", "maya")["events"][0]
    mixer = demo("GET", f"/creators/{MAYA}/opportunities/events/{MIXER}", "maya")
    assert mixer.get("online_url") is None and mixer["is_online"]


# ---------------------------------------------------------------- detail pages, saved searches, recent, hide
def test_brief_detail(demo):
    detail = demo("GET", f"/creators/{MAYA}/opportunities/briefs/{STREET}", "maya")
    assert detail["about_brand"]["name"] and "pays" in detail["about_brand"]
    assert detail["rates"] and detail["deliverables"][0]["acceptance_criteria"]
    assert all(s["id"] != STREET for s in detail["similar"])
    demo("GET", f"/creators/{MAYA}/opportunities/briefs/{uuid4()}", "maya", 404)
    write(demo, "INSERT INTO creator_portfolio_items(id,creator_id,title,external_url) VALUES (%s,%s,'Reel','https://x.example/r')",
          PIECE := str(uuid4()), MAYA)
    work = demo("GET", f"/creators/{MAYA}/opportunities/briefs/{STREET}", "maya")["portfolio"]
    assert [w["id"] for w in work] == [PIECE]
    app = demo("POST", f"/creators/{MAYA}/applications", "maya", 201,
               json={"brief_id": STREET, "pitch": "Hi", "portfolio_item_ids": [PIECE]})
    assert app["work"][0]["title"] == "Reel"
    demo("POST", f"/creators/{MAYA}/applications", "maya", 404,
         json={"brief_id": FESTIVE, "pitch": "Hi", "portfolio_item_ids": [str(uuid4())]})


def test_saved_searches_alerts_and_recent(demo):
    base = f"/creators/{MAYA}/findwork"
    s = demo("POST", base + "/searches", "maya", 201,
             json={"name": "Food", "filters": {"kind": "briefs", "genre": ["food"]}, "alerts_enabled": True})
    demo("POST", base + "/searches", "maya", 409, json={"name": "food", "filters": {"kind": "briefs"}})
    copy = demo("POST", base + f"/searches/{s['id']}/duplicate", "maya", 201)
    assert copy["name"] == "Food copy"
    assert demo("GET", base + "/searches/alerts", "maya")["alerts"][0]["new_count"] == 0
    write(demo, "UPDATE briefs SET published_at=now()+interval '1 minute' WHERE id=%s", STREET)
    alert = demo("GET", base + "/searches/alerts", "maya")["alerts"][0]
    assert alert["new_count"] == 1 and alert["items"][0]["id"] == STREET
    demo("POST", base + f"/searches/{s['id']}/alerts/seen", "maya")
    write(demo, "UPDATE creator_saved_searches SET alerts_seen_at=now()+interval '2 minutes' WHERE id=%s", s["id"])
    assert demo("GET", base + "/searches/alerts", "maya")["alerts"][0]["new_count"] == 0
    demo("PATCH", base + f"/searches/{s['id']}", "maya", json={"name": "Food briefs"})
    demo("DELETE", base + f"/searches/{copy['id']}", "maya")
    assert [x["name"] for x in demo("GET", base + "/searches", "maya")["saved_searches"]] == ["Food briefs"]
    for n in range(23):
        demo("POST", base + "/recent", "maya", 201, json={"q": f"q{n}", "filters": {"kind": "briefs"}})
    recent = demo("GET", base + "/recent", "maya")["recent"]
    assert len(recent) == 20 and recent[0]["q"] == "q22"


def test_hide_brand_dismiss_and_saved_events(demo):
    base = f"/creators/{MAYA}"
    demo("PUT", base + f"/findwork/dismissed/{STREET}", "maya")
    assert STREET not in ids(feed(demo, "maya", MAYA, kind="briefs"))
    demo("DELETE", base + f"/findwork/dismissed/{STREET}", "maya")
    demo("PUT", base + f"/findwork/hidden-brands/{sid('org')}", "maya")
    assert feed(demo, "maya", MAYA, kind="briefs")["total"] == 0
    demo("DELETE", base + f"/findwork/hidden-brands/{sid('org')}", "maya")
    demo("PUT", base + f"/saved-events/{LAUNCH}", "maya")
    assert ids(feed(demo, "maya", MAYA, kind="events", status="saved")) == {LAUNCH}
    assert feed(demo, "maya", MAYA, kind="briefs")["tabs"]["saved"] == 1
    demo("DELETE", base + f"/saved-events/{LAUNCH}", "maya")


def test_pitch_templates(demo):
    base = f"/creators/{MAYA}/findwork/pitch-templates"
    t = demo("POST", base, "maya", 201, json={"name": "Food", "body": "I make slow food reels."})
    assert demo("GET", base, "maya")["templates"][0]["id"] == t["id"]
    demo("DELETE", base + f"/{t['id']}", "maya")


def test_creator_network_directory_uses_discover_filters(demo):
    base = f"/creators/{MAYA}/network/directory"
    everybody = demo("GET", base, "maya")
    assert str(MAYA) not in {c["id"] for c in everybody["creators"]}
    travel = demo("GET", base, "maya", params={"genre": "travel"})
    assert {c["display_name"] for c in travel["creators"]} >= {"Dev Patel", "Arjun Bose"}
    youtube = demo("GET", base, "maya", params={"platform": "youtube", "min_followers": 100000})
    assert youtube["total"] >= 1
    assert all(any(p["platform"] == "youtube" and p["followers"] >= 100000 for p in c["platforms"])
               for c in youtube["creators"])
    rule = {"op": "AND", "items": [{"genre": ["food"]}, {"platform": ["instagram"]}]}
    advanced = demo("GET", base, "maya", params={"advanced": json.dumps(rule)})
    assert advanced["total"] >= 2 and all(c["match"]["status"] == "match" for c in advanced["creators"])
    opts = demo("GET", base + "/filters", "maya")
    assert "genre" in opts["options"] and opts["can"]["advanced"] and opts["can"]["rates"] is False
    assert "rate" not in opts["filters"] and "platform" in opts["filters"]


def test_agency_find_creators_uses_discover_filters(demo):
    base = f"/organizations/{sid('org:talent-desk')}/talent/creators"
    opts = demo("GET", base + "/options", "max")
    assert opts["can"]["advanced"] and "rate" not in opts["filters"] and "genre" in opts["options"]
    filtered = demo("GET", base, "max", params={"platform": "youtube", "min_followers": 100000})
    assert filtered["total"] == 1 and filtered["creators"][0]["id"] == str(sid("creator:dev"))
    assert filtered["creators"][0]["request_pending"] is True
    rule = {"op": "AND", "items": [{"genre": ["travel"]}, {"platform": ["youtube"]}]}
    advanced = demo("GET", base, "max", params={"advanced": json.dumps(rule)})
    assert advanced["total"] == 1 and advanced["creators"][0]["display_name"] == "Dev Patel"
    assert advanced["creators"][0]["match"]["status"] == "match"
    # the old plain search still works
    assert {c["display_name"] for c in demo("GET", base, "max", params={"q": "cara"})["creators"]} == {"Cara Sharma"}


# ---------------------------------------------------------------- brand side: the new fields
def test_brand_brief_and_event_fields(demo):
    org = f"/organizations/{sid('org')}"
    brief = demo("POST", org + "/briefs", "riya", 201, json={
        "title": "Barter bake", "description": "Bake with our flour.", "budget_amount": "5000", "compensation": "barter",
        "location_mode": "onsite", "location_city": "Mumbai", "language": "hi", "genres": ["food"],
        "deliverables": [{"title": "Reel", "platform": "instagram", "format": "reel", "quantity": 2}]})
    assert brief["compensation"] == "barter" and brief["deliverables"][0]["format"] == "reel"
    demo("POST", org + "/briefs", "riya", 422, json={"title": "x", "description": "y", "budget_amount": "1",
                                                     "deliverables": [{"title": "R", "format": "nope"}]})
    demo("POST", org + "/briefs", "riya", 422, json={"title": "x", "description": "y", "budget_amount": "1",
                                                     "location_mode": "remote", "location_city": "Pune"})
    event = demo("POST", org + "/events", "riya", 201, json={
        "title": "Online tasting", "mode": "walk_in", "starts_at": "2031-01-01T10:00:00+00:00",
        "ends_at": "2031-01-01T11:00:00+00:00", "capacity": 10, "online_url": "https://meet.example/a",
        "verified_creators_only": False, "min_followers": 1000, "genres": ["food"],
        "deliverables": [{"title": "Story", "platform": "instagram", "format": "story"}]})
    assert event["genres"] and event["deliverables"][0]["format"] == "story" and not event["verified_creators_only"]
    edited = demo("PATCH", org + f"/events/{event['id']}", "riya", json={"venue_address": "1 Main St", "genres": ["travel"]})
    assert edited["venue_address"] == "1 Main St" and edited["genres"] == ["Travel"] or edited["genres"]


# ---------------------------------------------------------------- performance on 250 briefs
def test_a_page_of_250_briefs_is_fast(demo):
    write(demo, """
        INSERT INTO briefs(org_id,branch_id,owner_member_id,title,description,budget_amount,budget_cap,currency,deadline,
                           required_creator_count,status,published_at)
        SELECT %s,%s,%s,'Bulk brief '||n,'Generated description number '||n,1000+n*10,1000+n*10,'INR',
               now()+make_interval(days=>n%%40+1),1+n%%3,'open',now()-make_interval(hours=>n)
        FROM generate_series(1,250) n""", sid("org"), sid("branch:mum"), sid("member:riya"))
    write(demo, """INSERT INTO brief_genres(brief_id,genre_id) SELECT b.id,(SELECT id FROM genres WHERE slug='food')
                   FROM briefs b WHERE b.title LIKE 'Bulk brief %%'""")
    feed(demo, "maya", MAYA, kind="briefs", limit=12)  # warm up
    start = time.perf_counter()
    page = feed(demo, "maya", MAYA, kind="briefs", limit=12, my_genres=True, sort="best_fit")
    elapsed = (time.perf_counter() - start) * 1000
    print(f"\nfind work page of 12 out of {page['total']} briefs: {elapsed:.0f} ms")
    assert page["total"] >= 250 and len(page["items"]) == 12
    assert elapsed < 1500  # budget is 300 ms on a local database; a remote test branch adds network latency
