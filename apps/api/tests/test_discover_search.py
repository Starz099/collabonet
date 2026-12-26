"""Discover search on the server: every filter against the database, pages, sorts, permissions, relationship rules, alerts."""
import json
from decimal import Decimal

import psycopg

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401
from tests.test_collisions import share_manager
from tests.test_workspace import ORG, execute, request

CARA, DEV, ESHA, FARHAN, MAYA = (sid("creator:" + k) for k in ("cara", "dev", "esha", "farhan", "maya"))
VISIBLE = "c.status='active' AND c.is_discoverable"


def found(auth, who="riya", expected=200, **params):
    return request(auth, "GET", ORG + "/creators", who, expected, params={"limit": 100, **params})


def ids(auth, who="riya", **params):
    return {c["id"] for c in found(auth, who, **params)["creators"]}


def db(auth, where, args=()):
    return {str(r[0]) for r in execute(auth, f"SELECT c.id FROM creators c WHERE {VISIBLE} AND {where}", args)}


def as_viewer(auth, who="aman"):
    """A member who may search and open Media Kits but has no rate permission (the Viewer role)."""
    execute(auth, "UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s", (sid("member:" + who),))
    execute(auth, """
        INSERT INTO org_member_roles(org_id,member_id,role_id)
        SELECT %s,%s,id FROM org_roles WHERE org_id=%s AND name='Viewer'
        """, (sid("org"), sid("member:" + who), sid("org")))


def band(amount):
    return Decimal(10) ** max(1, len(str(int(amount))) - 1) * (int(amount) // 10 ** max(1, len(str(int(amount))) - 1))


def test_profile_filters_match_the_database(auth):
    execute(auth, "UPDATE creators SET created_at=now()-interval '200 days' WHERE id=%s", (DEV,))
    execute(auth, "UPDATE creators SET languages='{}' WHERE id=%s", (ESHA,))
    everyone = ids(auth)
    assert everyone == db(auth, "true") and len(everyone) >= 7
    genre = "EXISTS (SELECT 1 FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id WHERE cg.creator_id=c.id AND g.slug=ANY(%s))"
    assert ids(auth, genre="food") == db(auth, genre, (["food"],))
    assert ids(auth, genre="Food & Beverage") == ids(auth, genre="food")
    assert ids(auth, genre=["food", "travel"]) == db(auth, genre, (["food", "travel"],))
    plat = "EXISTS (SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id AND p.platform=ANY(%s::social_platform[]))"
    assert ids(auth, platform="youtube") == db(auth, plat, (["youtube"],))
    assert ids(auth, platform=["instagram", "youtube"]) == db(auth, plat, (["instagram", "youtube"],))
    assert ids(auth, city="mumbai") == db(auth, "lower(c.city)='mumbai'")
    assert ids(auth, city=["Mumbai", "Pune"]) == db(auth, "c.city IN ('Mumbai','Pune')")
    both = "EXISTS (SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id AND p.platform='instagram' AND p.follower_count>=%s)"
    assert ids(auth, platform="instagram", min_followers=60000) == db(auth, both, (60000,))
    band_sql = ("EXISTS (SELECT 1 FROM creator_platforms p JOIN discover_filter_options o ON o.filter_id='segment' AND o.value=%s "
                "AND p.follower_count>=o.min_value AND (o.max_value IS NULL OR p.follower_count<=o.max_value) WHERE p.creator_id=c.id)")
    assert ids(auth, segment="micro") == db(auth, band_sql, ("micro",)) and ids(auth, segment="micro")
    language = "EXISTS (SELECT 1 FROM unnest(c.languages) l WHERE l='hi')"
    assert ids(auth, language="hi") == ids(auth, language="Hindi") == db(auth, language)
    assert str(ESHA) not in ids(auth, language="hi")  # no language data: not a match
    assert ids(auth, verification="verified") == db(auth, "c.verification_status='verified'")
    assert ids(auth, verification="not_verified") == db(auth, "c.verification_status<>'verified'")
    assert ids(auth, verified_only="true") == ids(auth, verification="verified")
    managed = ("EXISTS (SELECT 1 FROM creator_managers cm WHERE cm.creator_id=c.id AND cm.status='active' "
               "AND cm.revoked_at IS NULL)")
    assert ids(auth, representation="managed") == db(auth, managed) == {str(CARA)}
    assert ids(auth, representation="independent") == db(auth, f"NOT {managed}")
    assert ids(auth, joined_within_days=30) == db(auth, "c.created_at>=now()-interval '30 days'")
    assert str(DEV) not in ids(auth, joined_within_days=30) and str(DEV) in ids(auth, joined_within_days=365)
    execute(auth, "UPDATE creator_platforms SET last_synced_at=NULL,is_verified=false WHERE creator_id=%s", (ESHA,))
    assert str(ESHA) in ids(auth, account="manual") and str(ESHA) not in ids(auth, account="verified")
    assert str(CARA) in ids(auth, account="verified") and str(CARA) not in ids(auth, account="manual")
    assert ids(auth, audience_geo="in") == {str(CARA)} and ids(auth, audience_geo="AE") == set()  # AE holds 7%, below the limit
    assert ids(auth, audience_age="25-34") == {str(CARA)} and ids(auth, audience_age="18-24") == set()
    execute(auth, "UPDATE module_limits SET int_value=5 WHERE key='audience_geo_min_share'")  # the limit is data
    assert ids(auth, audience_geo="AE") == {str(CARA)}


def test_performance_filters_average_the_selected_platforms(auth):
    avg = ("(SELECT avg(p.engagement_rate) FROM creator_platforms p WHERE p.creator_id=c.id{}) {}")
    assert ids(auth, min_er=5) == db(auth, avg.format("", ">=5"))
    assert ids(auth, min_er=4, max_er=5.5) == db(auth, avg.format("", "BETWEEN 4 AND 5.5"))
    only = " AND p.platform='youtube'"
    assert ids(auth, platform="youtube", min_er=4.5) == db(auth, avg.format(only, ">=4.5"))
    views = "(SELECT avg(p.avg_views) FROM creator_platforms p WHERE p.creator_id=c.id) {}"
    assert ids(auth, min_views=20000) == db(auth, views.format(">=20000")) and ids(auth, max_views=10000) == db(auth, views.format("<=10000"))
    assert ids(auth, min_completed=1) == db(auth, "EXISTS (SELECT 1 FROM v_creator_rating_summary r WHERE r.creator_id=c.id AND r.review_count>=1)")
    assert ids(auth, max_completed=0) == db(auth, "NOT EXISTS (SELECT 1 FROM v_creator_rating_summary r WHERE r.creator_id=c.id)")


def test_text_search_covers_name_city_headline_and_genre(auth):
    assert ids(auth, q="cara") == {str(CARA)} and ids(auth, q="MUMBAI cara") == {str(CARA)}
    assert str(CARA) in ids(auth, q="food") and str(DEV) not in ids(auth, q="food")
    assert str(DEV) in ids(auth, q="travel films")
    assert ids(auth, q="'; DROP TABLE creators; --") == set() and ids(auth, city="x' OR '1'='1") == set()
    assert execute(auth, "SELECT count(*) FROM creators")[0][0] >= 7
    long = " ".join(["word"] * 9)
    found(auth, q=long, expected=422)


def test_rates_filter_and_sort_see_bands_of_public_rates_only(auth):
    execute(auth, "UPDATE creator_rates SET is_public=false WHERE creator_id=%s", (DEV,))
    rows = execute(auth, """
        SELECT creator_id,min(amount) FROM creator_rates WHERE is_public AND currency='INR' GROUP BY creator_id""")
    lowest = {str(c): band(a) for c, a in rows}
    got = ids(auth, "olivia", rate_max=5000)
    assert got == {c for c, b in lowest.items() if b <= 5000} and got
    assert str(DEV) not in ids(auth, "olivia", rate_max=10 ** 7) and str(DEV) not in ids(auth, "olivia", format="video")
    # Bands: 7500 and 8000 both fall in the 1000-9999 band, so a threshold inside the band cannot separate them.
    assert ids(auth, "olivia", rate_max=1000) == {c for c, b in lowest.items() if b <= 1000}
    reels = {str(r[0]) for r in execute(auth, "SELECT creator_id FROM creator_rates WHERE is_public AND lower(deliverable_type)='reel'")}
    assert ids(auth, "olivia", format="Reel") == reels
    assert ids(auth, "olivia", rate_max=100000, rate_format="reel") == reels
    ordered = [c["id"] for c in found(auth, "olivia", sort="rate")["creators"] if c["id"] in lowest]
    assert [lowest[i] for i in ordered] == sorted(lowest[i] for i in ordered)


def test_a_member_without_rate_permission_cannot_filter_or_sort_by_rates(auth):
    as_viewer(auth)
    assert found(auth, "aman")["total"] >= 7
    for params in ({"rate_max": 5000}, {"rate_max": 5000, "rate_format": "reel"}, {"format": "reel"}, {"sort": "rate"},
                   {"advanced": json.dumps({"op": "AND", "items": [{"rate_max": 5000}]})}):
        found(auth, "aman", 404, **params)
    options = request(auth, "GET", ORG + "/discover/filters", "aman")
    assert options["can"]["rates"] is False and "format" not in options["options"]
    assert {s["key"]: s["allowed"] for s in options["sorts"]}["rate"] is False
    assert "rate" in {s["key"] for s in request(auth, "GET", ORG + "/discover/filters", "olivia")["sorts"] if s["allowed"]}
    # A saved search cannot smuggle the filter in either, and cards carry no amounts.
    request(auth, "POST", ORG + "/saved-searches", "aman", 404, json={"name": "Cheap", "filters": {"rate_max": 5000}})
    assert not any("rates" in c or "floor" in c for c in found(auth, "aman")["creators"])


def test_advanced_filters_need_the_advanced_permission(auth):
    as_viewer(auth)
    allowed = found(auth, "aman", genre="food", city="Mumbai", platform="instagram", min_followers=1)
    assert allowed["total"] == len(allowed["creators"])
    execute(auth, """
        DELETE FROM org_role_permissions WHERE permission_id=(SELECT id FROM permissions WHERE key='org.discover.search.advanced')
        AND role_id=(SELECT id FROM org_roles WHERE org_id=%s AND name='Viewer')""", (sid("org"),))
    execute(auth, "UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s AND revoked_at IS NULL", (sid("member:aman"),))
    execute(auth, "INSERT INTO org_member_roles(org_id,member_id,role_id) SELECT %s,%s,id FROM org_roles WHERE org_id=%s AND name='Viewer'",
            (sid("org"), sid("member:aman"), sid("org")))
    for params in ({"min_er": 1}, {"verification": "verified"}, {"language": "hi"}, {"max_followers": 10 ** 6},
                   {"relationship": "available", "exclude": "busy"}, {"ownership": "mine"}, {"listed": "any"},
                   {"advanced": json.dumps({"op": "OR", "items": [{"genre": ["food"]}]})}):
        found(auth, "aman", 404, **params)
    found(auth, "aman", relationship="available")
    found(auth, "fiona", 404)
    request(auth, "GET", ORG + "/discover/filters", "fiona", 404)


def test_pages_have_a_total_a_stable_order_and_a_server_cap(auth):
    everyone = found(auth)
    total = everyone["total"]
    assert total == len(everyone["creators"]) and everyone["next_offset"] is None and everyone["max_results"] == 120
    seen, offset = [], 0
    while offset is not None:
        page = found(auth, limit=3, offset=offset)
        assert page["total"] == total and len(page["creators"]) <= 3
        seen += [c["id"] for c in page["creators"]]
        offset = page["next_offset"]
    assert seen == [c["id"] for c in everyone["creators"]] and len(set(seen)) == total
    assert [c["id"] for c in found(auth, sort="name")["creators"]] == [str(r[0]) for r in execute(auth, f"""
        SELECT c.id FROM creators c WHERE {VISIBLE} ORDER BY c.display_name,c.id""")]
    execute(auth, "UPDATE module_limits SET int_value=4 WHERE key='search_max_results'")
    capped = found(auth, limit=3, offset=3)
    assert len(capped["creators"]) == 1 and capped["next_offset"] is None and capped["total"] == total
    assert found(auth, limit=3, offset=4)["creators"] == []
    found(auth, expected=422, limit=0)
    found(auth, expected=422, limit=101)
    found(auth, expected=422, offset=-1)


def test_sorting_options(auth):
    options = request(auth, "GET", ORG + "/discover/filters", "olivia")
    keys = [s["key"] for s in options["sorts"]]
    assert keys == [r[0] for r in execute(auth, "SELECT key FROM discover_sorts ORDER BY position")]
    for key in keys:
        got = found(auth, "olivia", sort=key)
        assert got["sort"] == key and got["total"] == found(auth, "olivia")["total"]
    top = lambda key: found(auth, sort=key)["creators"][0]["id"]
    assert top("joined") == str(execute(auth, f"SELECT c.id FROM creators c WHERE {VISIBLE} ORDER BY created_at DESC,display_name,id")[0][0])
    assert top("size") == str(DEV)  # 410k followers on YouTube
    assert top("er") == str(execute(auth, f"""
        SELECT c.id FROM creators c WHERE {VISIBLE} ORDER BY (SELECT avg(engagement_rate) FROM creator_platforms p WHERE p.creator_id=c.id)
        DESC NULLS LAST,display_name,id""")[0][0])
    found(auth, expected=422, sort="nope")


def test_strict_flexible_preferred_and_advanced_rules(auth):
    food, mumbai = db(auth, "EXISTS (SELECT 1 FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id WHERE cg.creator_id=c.id AND g.slug='food')"), \
        db(auth, "c.city='Mumbai'")
    assert ids(auth, genre="food", city="Mumbai") == food & mumbai
    flexible = found(auth, genre="food", city="Mumbai", strict="false")
    by_status = {}
    for c in flexible["creators"]:
        by_status.setdefault(c["match"]["status"], set()).add(c["id"])
    assert by_status["match"] == food & mumbai and by_status["close"] == (food | mumbai) - (food & mumbai)
    assert {c["id"] for c in flexible["creators"]} == food | mumbai
    close = next(c for c in flexible["creators"] if c["match"]["status"] == "close")
    assert len(close["match"]["missing"]) == 1 and close["match"]["met"] == 1
    # Preferred filters rank but never remove.
    ranked = found(auth, genre="food", city="Mumbai", preferred=["genre", "city"])
    assert ranked["total"] == found(auth)["total"]
    assert [c["id"] for c in ranked["creators"]][0] == str(CARA) and ranked["creators"][0]["match"]["met"] == 2
    only_city = found(auth, genre="food", city="Mumbai", preferred="genre")
    assert {c["id"] for c in only_city["creators"]} == mumbai
    # Data not shared: strict hides the creator and reports it; flexible keeps it.
    execute(auth, "UPDATE creator_platforms SET engagement_rate=NULL WHERE creator_id=%s", (ESHA,))
    strict = found(auth, min_er=1, genre="food")
    assert str(ESHA) not in {c["id"] for c in strict["creators"]} and strict["no_data"] == {"count": 1, "filters": ["er"]}
    assert str(ESHA) in {c["id"] for c in found(auth, min_er=1, genre="food", strict="false")["creators"]}
    # With nothing left, the server names the filter that removed the most creators.
    none = found(auth, genre="food", city="Kolkata")
    assert none["total"] == 0 and none["blocker"]["id"] in ("genre", "city") and none["blocker"]["gain"] > 0
    rule = {"op": "OR", "items": [{"city": ["Mumbai"]}, {"op": "AND", "items": [{"genre": ["travel"], "platform": ["youtube"]}]}]}
    travel = db(auth, "EXISTS (SELECT 1 FROM creator_genres cg JOIN genres g ON g.id=cg.genre_id WHERE cg.creator_id=c.id AND g.slug='travel') "
                      "AND EXISTS (SELECT 1 FROM creator_platforms p WHERE p.creator_id=c.id AND p.platform='youtube')")
    assert ids(auth, advanced=json.dumps(rule)) == mumbai | travel
    assert ids(auth, advanced=json.dumps(rule), city="Mumbai") == mumbai
    found(auth, expected=422, advanced="{not json")
    found(auth, expected=422, advanced=json.dumps({"op": "XOR", "items": [{"city": ["a"]}]}))
    found(auth, expected=422, advanced=json.dumps({"op": "AND", "items": []}))


def chips(auth, who):
    """The status chip each creator has for this member, from the outreach status endpoint."""
    out = {}
    for creator in found(auth, who)["creators"]:
        out[creator["id"]] = request(auth, "GET", ORG + f"/outreach/{creator['id']}", who)["chip"]
    return out


def test_relationship_filters_follow_the_chip_and_manager_rules_in_the_own_company_only(auth):
    brief = execute(auth, "SELECT id FROM briefs WHERE org_id=%s LIMIT 1", (sid("org"),))[0][0]
    execute(auth, "INSERT INTO outreach_cooldowns(org_id,creator_id,brief_id,until) VALUES (%s,%s,%s,now()+interval '10 days')",
            (sid("org"), DEV, brief))
    execute(auth, "INSERT INTO brand_creator_relationships(org_id,creator_id,first_engaged_at,last_owner_member_id) VALUES (%s,%s,now(),%s)",
            (sid("org"), FARHAN, sid("member:riya")))
    request(auth, "POST", ORG + f"/outreach/{ESHA}/claim", "aman", json={})
    share_manager(auth, MAYA)  # Riya holds Cara, whom the same manager represents
    # A rival company's claims and history never show up here.
    with psycopg.connect(auth[2]) as conn:  # the owner must already be a member when the company is created
        owner = conn.execute("INSERT INTO users(email,full_name,neon_auth_subject,status) VALUES ('rival@example.com','Rhea','demo:rival','active') RETURNING id").fetchone()[0]
        rival = conn.execute("INSERT INTO organizations(name,slug,created_by_user_id,owner_user_id) VALUES ('Rival Foods','rival-foods',%s,%s) RETURNING id", (owner, owner)).fetchone()[0]
        member = conn.execute("INSERT INTO org_members(org_id,user_id,status,joined_at) VALUES (%s,%s,'active',now()) RETURNING id", (rival, owner)).fetchone()[0]
        conn.execute("SELECT * FROM fn_claim_creator(%s,%s,%s,NULL,NULL,NULL)", (rival, sid("creator:nisha"), member))
        conn.execute("INSERT INTO brand_creator_relationships(org_id,creator_id,first_engaged_at) VALUES (%s,%s,now())", (rival, sid("creator:arjun")))
    states = ("available", "being_contacted", "engaged", "worked_with_before", "cooling_down", "manager_in_contact")
    seen = set()
    for who in ("riya", "aman"):
        expected = chips(auth, who)
        seen |= set(expected.values())
        for state in states:
            assert ids(auth, who, relationship=state) == {c for c, chip in expected.items() if chip == state}, (who, state)
        assert ids(auth, who, relationship=["engaged", "being_contacted"]) == {c for c, v in expected.items() if v in ("engaged", "being_contacted")}
        for creator in found(auth, who)["creators"]:
            assert creator["outreach_status"] == expected[creator["id"]]
    assert seen == set(states)
    assert chips(auth, "aman")[str(MAYA)] == "manager_in_contact" and chips(auth, "riya")[str(MAYA)] != "manager_in_contact"
    assert chips(auth, "riya")[str(sid("creator:nisha"))] == "available" and chips(auth, "riya")[str(sid("creator:arjun"))] == "available"
    request(auth, "PATCH", ORG + "/outreach-rules", "olivia", json={"manager_contact_lock": "off"})
    assert ids(auth, "aman", relationship="manager_in_contact") == set()
    request(auth, "PATCH", ORG + "/outreach-rules", "olivia", json={"manager_contact_lock": "strict"})
    mine = ids(auth, "aman", ownership="mine")
    assert mine == {str(ESHA)} and ids(auth, "aman", ownership="branch") == {str(ESHA)}
    assert ids(auth, "riya", ownership="other") >= {str(ESHA)} and str(ESHA) not in ids(auth, "riya", ownership="mine")
    # Tabs, hiding unavailable creators and exclusions reuse the same states.
    expected = chips(auth, "aman")
    free = {c for c, v in expected.items() if v in ("available", "worked_with_before")}
    assert ids(auth, "aman", tab="available") == free
    assert ids(auth, "aman", hide_unavailable="true") == {c for c, v in expected.items() if v in ("available", "worked_with_before", "cooling_down")}
    assert ids(auth, "aman", exclude="busy") == {c for c, v in expected.items() if v not in ("engaged", "being_contacted", "manager_in_contact")}
    assert ids(auth, "aman", exclude="cooling") == {c for c, v in expected.items() if v != "cooling_down"}
    page = found(auth, "aman", tab="available")
    assert page["groups"]["available"] == page["total"] and page["tabs"]["available"] == page["total"]
    assert page["tabs"]["recommended"] == found(auth, "aman")["total"]
    groups = found(auth, "aman")["groups"]
    assert groups["available"] + groups["busy"] + groups["other"] == found(auth, "aman")["total"] and groups["busy"] >= 3


def test_lists_deals_and_handoffs_stay_inside_the_company(auth):
    made = request(auth, "POST", ORG + "/shortlists", "riya", 201, json={"name": "Picks", "creator_ids": [str(CARA)]})
    assert ids(auth, "riya", listed="any") == {str(CARA)} == ids(auth, "riya", listed="mine") == ids(auth, "riya", relationship="saved")
    assert ids(auth, "riya", tab="saved") == {str(CARA)} and ids(auth, "riya", exclude="in_list") == ids(auth) - {str(CARA)}
    assert ids(auth, "aman", listed="any") == set()  # private to Riya
    request(auth, "PATCH", ORG + f"/shortlists/{made['id']}", "riya", json={"visibility": "organization"})
    assert ids(auth, "aman", listed="any") == {str(CARA)} and ids(auth, "aman", listed="mine") == set()
    deals = lambda status: {str(r[0]) for r in execute(auth, "SELECT creator_id FROM deals WHERE org_id=%s AND status" + status, (sid("org"),))}
    assert ids(auth, "riya", deals="in_progress") == deals(" NOT IN ('completed','cancelled')")
    assert ids(auth, "riya", deals="previous_campaign") == deals("='completed'")
    assert ids(auth, "riya", handoff="awaiting") == set()
    claim = execute(auth, "SELECT id,creator_id FROM outreach_claims WHERE org_id=%s AND released_at IS NULL AND owner_member_id=%s LIMIT 1",
                    (sid("org"), sid("member:riya")))[0]
    execute(auth, """INSERT INTO outreach_handoff_requests(org_id,creator_id,claim_id,requested_by_member_id,kind)
        VALUES (%s,%s,%s,%s,'handoff')""", (sid("org"), claim[1], claim[0], sid("member:aman")))
    assert ids(auth, "riya", handoff="awaiting") == {str(claim[1])}
    found(auth, expected=422, relationship="nonsense")
    found(auth, expected=422, deals="x")
    found(auth, expected=422, tab="nope")
    found(auth, expected=422, exclude="nope")
    found(auth, expected=422, preferred="nope")
    found(auth, expected=422, bogus="1")
    found(auth, expected=422, min_followers=-1)
    found(auth, expected=422, joined_within_days=0)


def test_filter_options_come_from_the_database(auth):
    body = request(auth, "GET", ORG + "/discover/filters", "olivia")
    options = body["options"]
    assert [o["value"] for o in options["genre"]] == [r[0] for r in execute(auth, "SELECT slug::text FROM genres ORDER BY name,id")]
    assert {o["value"] for o in options["platform"]} >= {"instagram", "youtube"} and {"en", "hi"} <= {o["value"] for o in options["language"]}
    assert {o["value"] for o in options["city"]} == {r[0] for r in execute(auth, f"SELECT c.city FROM creators c WHERE {VISIBLE} AND c.city IS NOT NULL")}
    assert [o["value"] for o in options["segment"]] == ["nano", "micro", "mid", "macro", "mega"] and options["segment"][-1]["max"] is None
    assert {o["value"] for o in options["relationship"]} >= {"available", "engaged", "manager_in_contact", "saved"}
    assert {"IN", "AE"} <= {o["value"] for o in options["audience_geo"]} and "25-34" in {o["value"] for o in options["audience_age"]}
    assert "reel" in {o["value"] for o in options["format"]} and body["currency"] == "INR" and body["can"]["advanced"]
    assert set(body["filters"]) >= {"genre", "followers", "er", "rate", "relationship"} and body["limits"]["search_max_results"] == 120
    # Presets are filter objects that run as they are.
    assert len(body["presets"]) >= 5
    for preset in body["presets"]:
        assert found(auth, "olivia", **preset["filters"])["total"] >= 0
    assert [o["value"] for o in options["tab"]] == ["recommended", "available", "new", "saved", "worked"]


def test_saved_searches_store_the_same_filter_object_and_alerts_evaluate_it(auth):
    filters = {"genre": ["food"], "min_er": "5", "city": ["Pune"], "verification": ["verified"]}
    saved = request(auth, "POST", ORG + "/saved-searches", "riya", 201, json={"name": "Pune foodies", "filters": filters})
    assert saved["filters"]["min_er"] == "5" and saved["filters"]["genre"] == ["food"] and "strict" not in saved["filters"]
    request(auth, "POST", ORG + "/saved-searches", "riya", 422, json={"name": "Bad", "filters": {"relationship": ["nonsense"]}})
    request(auth, "POST", ORG + "/saved-searches", "riya", 422, json={"name": "Bad2", "filters": {"colour": "red"}})
    request(auth, "PUT", ORG + f"/saved-searches/{saved['id']}/alerts", "riya", json={"enabled": True})
    alerts = lambda: request(auth, "GET", ORG + "/saved-searches/alerts", "riya")["alerts"][0]
    assert alerts()["new_count"] == 0
    # Creators who join later: Maya meets every filter, Nisha is not a food creator, Esha's engagement is too low.
    execute(auth, "UPDATE creators SET created_at=now(),city='Pune' WHERE id=ANY(%s)", ([sid("creator:maya"), sid("creator:nisha"), ESHA],))
    execute(auth, "UPDATE creators SET verification_status='verified' WHERE id=%s", (ESHA,))
    execute(auth, "UPDATE creator_platforms SET engagement_rate=6 WHERE creator_id=%s", (sid("creator:maya"),))
    execute(auth, "UPDATE creator_platforms SET engagement_rate=2 WHERE creator_id=%s", (ESHA,))
    alert = alerts()
    assert alert["new_count"] == 1 and [c["id"] for c in alert["creators"]] == [str(sid("creator:maya"))]
    assert set(alert["creators"][0]) >= {"id", "display_name", "handle", "city", "created_at"}
    page = found(auth, "riya", **filters)  # the page runs the very same object
    assert {c["id"] for c in page["creators"]} == {str(sid("creator:maya"))}
    # Preferred filters never remove, Flexible allows one miss: both come from the stored object.
    patch = lambda body: request(auth, "PATCH", ORG + f"/saved-searches/{saved['id']}", "riya", json={"filters": body})
    patch({**filters, "preferred": ["genre"]})
    assert alerts()["new_count"] == 2  # Maya and Nisha
    patch({**filters, "strict": False})
    assert alerts()["new_count"] == 3  # plus Esha, who misses only the engagement filter
    # An old-style saved search keeps working.
    execute(auth, "UPDATE saved_searches SET filters=%s WHERE id=%s", (json.dumps({"q": "", "genre": "food", "platform": None, "city": "Pune",
            "min_followers": 0, "max_followers": None, "language": "", "verified_only": True}), saved["id"]))
    assert alerts()["new_count"] == 2  # Maya and Esha
    # A filter the owner may not run is refused at save time and reports nothing afterwards.
    execute(auth, """
        DELETE FROM org_role_permissions WHERE permission_id=(SELECT id FROM permissions WHERE key='org.discover.mediakit.view_rates')
        AND role_id IN (SELECT role_id FROM org_member_roles WHERE member_id=%s)""", (sid("member:riya"),))
    request(auth, "PATCH", ORG + f"/saved-searches/{saved['id']}", "riya", 404, json={"filters": {"rate_max": 5000}})
    execute(auth, "UPDATE saved_searches SET filters=%s WHERE id=%s", (json.dumps({"rate_max": "50000"}), saved["id"]))
    restricted = alerts()
    assert restricted["new_count"] == 0 and restricted["restricted"] is True