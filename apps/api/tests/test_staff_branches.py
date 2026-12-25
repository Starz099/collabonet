"""Phase 5: branches, budgets, staff accounts, member administration, offboarding and the reassignment queue.

Runs against the full demo seed. Every request goes through demo sign-in and the normal permission checks.
"""
from datetime import UTC, datetime, timedelta

from db.seed import sid
from tests.test_demo_workspace import ORG, demo, sql, step_up  # noqa: F401 - demo fixture and helpers

MUMBAI, DELHI = str(sid("branch:mum")), str(sid("branch:del"))
PROOF = "A fresh verification for this action is required"
MARKETING, FINANCE = str(sid("role:lumen:marketing-employee")), str(sid("role:lumen:finance"))
KIRAN = sid("member:kiran.lumen")


def member(key):
    return sid(f"member:{key}")


def org_proof(demo, who):
    return step_up(demo, who, "role_change", "organization", sid("org"))


def member_proof(demo, who, member_id):
    return step_up(demo, who, "role_change", "org_member", member_id)


def create_staff(demo, who, expected=201, *, proof=True, **body):
    body = {"full_name": "Nina Kapoor", "username": "nina.lumen", "contact_email": "nina.kapoor@example.com",
            "job_title": "Campaign Executive", "branch_id": MUMBAI,
            "roles": [{"role_id": MARKETING, "branch_id": MUMBAI}], **body}
    if proof:
        body["step_up_event_id"] = org_proof(demo, who)
    return demo("POST", ORG + "/staff", who, expected, json=body)


def act(demo, who, member_id, action, expected=200, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = member_proof(demo, who, member_id)
    return demo("POST", ORG + f"/members/{member_id}/{action}", who, expected, json=body)


# ---------------------------------------------------------------- staff accounts
def test_admin_adds_an_employee_who_can_sign_in_with_their_role_and_branch(demo):
    suggestion = demo("GET", ORG + "/staff/username-suggestion", "olivia", params={"full_name": "Nina Kapoor"})
    assert suggestion == {"username": "nina.lumen", "available": True}
    taken = demo("GET", ORG + "/staff/username-suggestion", "olivia", params={"full_name": "Kiran Rao"})
    assert taken["username"] == "kiran.lumen2"
    demo("GET", ORG + "/staff/username-suggestion", "riya", 404, params={"full_name": "Nina"})

    made = create_staff(demo, "olivia", username=suggestion["username"])
    assert (made["name"], made["username"], made["account_kind"], made["email"], made["status"]) == (
        "Nina Kapoor", "nina.lumen", "company_staff", None, "active")
    assert (made["home_branch"], made["job_title"], made["contact_email"]) == (
        "Mumbai", "Campaign Executive", "nina.kapoor@example.com")
    assert [(r["role"], r["branch"]) for r in made["roles"]] == [("Marketing Employee", "Mumbai")]
    assert made["authority"]["approval_limit"] == "0.00" or float(made["authority"]["approval_limit"]) == 0
    assert sql(demo, "SELECT email,neon_auth_subject,managed_by_org_id,onboarding_completed_at IS NOT NULL FROM users "
                     "WHERE username='nina.lumen'") == [(None, "demo:nina.lumen", sid("org"), True)]
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='member.staff_created' AND entity_id=%s",
               made["member_id"]) == [(1,)]

    personas = {p["key"]: p for p in demo("GET", "/demo/personas", None)["personas"]}
    nina = personas["nina.lumen"]
    assert (nina["full_name"], nina["email"], nina["username"], nina["account_kind"]) == (
        "Nina Kapoor", None, "nina.lumen", "company_staff")
    assert nina["workspaces"][0]["role"] == "Marketing Employee" and nina["workspaces"][0]["branch"] == "Mumbai"
    assert demo.http.post("/api/v1/demo/session", json={"key": "nina.lumen"}).status_code == 200
    me = demo("GET", ORG + "/membership", "nina.lumen")
    assert (me["name"], me["role"], me["branch"], me["home_branch"]) == (
        "Nina Kapoor", "Marketing Employee", "Mumbai", "Mumbai")
    assert demo("GET", "/account", "nina.lumen")["state"] == "ready"

    # Username taken (case-insensitive), invalid input, no proof, no access.
    assert create_staff(demo, "olivia", 409, username="Nina.Lumen")["detail"] == "This username is taken. Try another one."
    create_staff(demo, "olivia", 422, username="x")
    create_staff(demo, "olivia", 422, username="ok.name", contact_email="not-an-email")
    assert create_staff(demo, "olivia", 403, proof=False, username="other.lumen")["detail"] == PROOF
    create_staff(demo, "riya", 404, username="other.lumen")
    # A Branch Manager adds staff to their own branch only, and only with roles inside their own access.
    create_staff(demo, "branch-manager", 404, username="far.lumen", branch_id=DELHI,
                 roles=[{"role_id": MARKETING, "branch_id": DELHI}])
    assert create_staff(demo, "branch-manager", 409, username="money.lumen", roles=[{"role_id": FINANCE}])["detail"] == (
        "You can grant only permissions you hold, at the same or a narrower scope.")
    mine = create_staff(demo, "branch-manager", username="mumbai.lumen")
    assert mine["roles"][0]["role"] == "Marketing Employee"
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    create_staff(demo, "olivia", 422, username="late.lumen",
                 roles=[{"role_id": MARKETING, "branch_id": MUMBAI, "valid_until": past}])


def test_staff_edit_and_home_branch_change(demo):
    made = create_staff(demo, "olivia")
    nina = made["member_id"]
    edited = demo("PATCH", ORG + f"/staff/{nina}", "branch-manager",
                  json={"job_title": "Senior Executive", "full_name": "Nina K."})
    assert (edited["job_title"], edited["name"]) == ("Senior Executive", "Nina K.")
    demo("PATCH", ORG + f"/staff/{nina}", "riya", 404, json={"job_title": "x"})
    # Branch Manager of Mumbai cannot move someone to Delhi; Bela can.
    demo("PATCH", ORG + f"/staff/{nina}", "branch-manager", 404, json={"home_branch_id": DELHI})
    moved = demo("PATCH", ORG + f"/staff/{nina}", "olivia", json={"home_branch_id": DELHI})
    assert moved["home_branch"] == "Delhi"
    # A self-serve member's name is their own.
    assert demo("PATCH", ORG + f"/staff/{member('riya')}", "bela", 409, json={"full_name": "R"})["detail"] == (
        "Only company staff accounts can have their name or contact email changed here.")
    assert demo("GET", ORG + f"/staff/{nina}", "olivia")["contact_email"] == "nina.kapoor@example.com"
    demo("PATCH", ORG + f"/staff/{nina}", "olivia", 422, json={})


# ---------------------------------------------------------------- suspend, reactivate
def test_suspend_and_reactivate(demo):
    nina = create_staff(demo, "olivia")["member_id"]
    demo("GET", ORG + "/membership", "nina.lumen")
    session = sql(demo, "INSERT INTO user_sessions(user_id,expires_at) SELECT id,now()+interval '1 day' FROM users "
                        "WHERE username='nina.lumen' RETURNING id")[0][0]
    assert act(demo, "olivia", member("olivia"), "suspend", 409)["detail"] == "You cannot suspend yourself."
    assert act(demo, "bela", member("olivia"), "suspend", 409)["detail"] == "The owner cannot be suspended."
    assert act(demo, "olivia", nina, "suspend", 403, proof=False)["detail"] == PROOF
    act(demo, "riya", nina, "suspend", 404)

    result = act(demo, "branch-manager", nina, "suspend", reason="Leave of absence")
    assert result["status"] == "suspended" and result["sessions_revoked"] == 1
    assert sql(demo, "SELECT revoked_reason FROM user_sessions WHERE id=%s", session) == [("suspended",)]
    assert demo.http.post("/api/v1/demo/session", json={"key": "nina.lumen"}).status_code == 404
    demo("GET", ORG + "/membership", "nina.lumen", 403)
    assert act(demo, "olivia", nina, "suspend", 409)["detail"] == "Only an active member can be suspended."

    assert act(demo, "olivia", member("riya"), "reactivate", 409)["detail"] == "Only a suspended member can be reactivated."
    back = act(demo, "branch-manager", nina, "reactivate")
    assert back["status"] == "active" and back["account_status"] == "active"
    assert demo.http.post("/api/v1/demo/session", json={"key": "nina.lumen"}).status_code == 200

    # The subset rule: a role that can suspend but holds little else cannot suspend a Brand Manager.
    role = demo("POST", ORG + "/roles", "olivia", 201, json={
        "name": "Suspender", "permissions": [{"key": "org.team.members.suspend", "scope": "organization"}],
        "step_up_event_id": org_proof(demo, "olivia")})
    demo("PUT", ORG + f"/members/{member('viewer')}/roles", "olivia", json={
        "roles": [{"role_id": role["id"]}], "step_up_event_id": member_proof(demo, "olivia", member("viewer"))})
    assert act(demo, "viewer", member("bela"), "suspend", 409)["detail"] == (
        "You cannot change someone who holds permissions you do not hold.")


# ---------------------------------------------------------------- authority
def test_authority_flags_and_limits(demo):
    riya = member("riya")

    def put(who, member_id, expected=200, *, proof=True, **body):
        if proof:
            body["step_up_event_id"] = member_proof(demo, who, member_id)
        return demo("PUT", ORG + f"/members/{member_id}/authority", who, expected, json=body)

    # Meera (Branch Manager) is not a signatory, so she cannot make anyone else one; the owner can.
    assert put("branch-manager", riya, 409, is_authorized_signatory=True)["detail"] == (
        "You can turn on only flags you hold yourself.")
    put("olivia", riya, is_authorized_signatory=True)
    result = put("branch-manager", riya, approval_limit=20000, release_limit=4000)
    authority = result["authority"]
    assert authority["is_authorized_signatory"] is True and float(authority["approval_limit"]) == 20000
    assert float(authority["release_limit"]) == 4000 and float(authority["signing_limit"]) == 0
    # Meera's own approval limit is 30000: nobody sets a limit above their own, and NULL (unlimited) is above it.
    assert put("branch-manager", riya, 409, approval_limit=40000)["detail"] == "You cannot set a limit above your own."
    assert put("branch-manager", riya, 409, approval_limit=None)["detail"] == "You cannot set a limit above your own."
    put("olivia", riya, signing_limit=None)
    assert put("bela", member("bela"), 409, approval_limit=1)["detail"] == "You cannot change your own authority."
    assert put("bela", member("olivia"), 409, approval_limit=1)["detail"] == "The owner's authority cannot be changed."
    assert put("branch-manager", riya, 403, proof=False, is_funder=False)["detail"] == PROOF
    put("riya", member("aman"), 404, is_funder=True)
    put("branch-manager", member("aman"), 404, approval_limit=1)
    put("branch-manager", riya, 422, is_funder=None)
    put("branch-manager", riya, 422)
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='member.authority_changed' AND entity_id=%s",
               riya) == [(3,)]


# ---------------------------------------------------------------- overrides
def test_per_person_overrides(demo):
    riya = member("riya")
    path = ORG + f"/members/{riya}/overrides"
    until = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    body = {"key": "org.branches.budgets.view", "effect": "allow", "branch_id": MUMBAI, "valid_until": until,
            "reason": "Budget planning", "step_up_event_id": member_proof(demo, "olivia", riya)}
    made = demo("POST", path, "olivia", 201, json=body)
    assert (made["key"], made["effect"], made["scope"], made["branch"], made["active"]) == (
        "org.branches.budgets.view", "allow", "branch", "Mumbai", True)
    assert [b["branch"] for b in demo("GET", ORG + "/budgets", "riya")["budgets"]] == ["Mumbai"]
    assert made["id"] in {o["id"] for o in demo("GET", path, "olivia")["overrides"]}
    assert demo("GET", path, "riya")["overrides"]  # a member sees their own
    demo("GET", path, "aman", 404)

    # The subset rule: a Branch Manager cannot allow what they do not hold. A deny needs no such check.
    denied = demo("POST", path, "branch-manager", 409, json={
        "key": "org.agencies.requests.decide", "effect": "allow", "branch_id": MUMBAI,
        "step_up_event_id": member_proof(demo, "branch-manager", riya)})
    assert denied["detail"].startswith("You do not hold org.agencies.requests.decide")
    deny = demo("POST", path, "branch-manager", 201, json={
        "key": "org.inbox.threads.view", "effect": "deny",
        "step_up_event_id": member_proof(demo, "branch-manager", riya)})
    demo("POST", path, "olivia", 422, json={"key": "org.nothing.here", "effect": "allow",
                                            "step_up_event_id": member_proof(demo, "olivia", riya)})
    demo("POST", path, "olivia", 403, json={"key": "org.inbox.threads.view", "effect": "deny"})
    demo("POST", ORG + f"/members/{member('olivia')}/overrides", "bela", 409, json={
        "key": "org.inbox.threads.view", "effect": "deny",
        "step_up_event_id": member_proof(demo, "bela", member("olivia"))})

    effective = demo("GET", ORG + f"/members/{riya}/effective", "olivia")
    assert not any(p["key"] == "org.inbox.threads.view" for p in effective["permissions"])
    demo("DELETE", path + f"/{deny['id']}", "branch-manager", 403)
    # Lifting a company-wide deny gives access back everywhere: Meera holds the key only in Mumbai.
    demo("DELETE", path + f"/{deny['id']}", "branch-manager", 409,
         params={"step_up_event_id": member_proof(demo, "branch-manager", riya)})
    revoked = demo("DELETE", path + f"/{deny['id']}", "olivia",
                   params={"step_up_event_id": member_proof(demo, "olivia", riya)})
    assert revoked["revoked_at"] is not None and revoked["active"] is False
    assert deny["id"] not in {o["id"] for o in demo("GET", path, "olivia")["overrides"]}
    assert deny["id"] in {o["id"] for o in demo("GET", path, "olivia", params={"include_revoked": True})["overrides"]}


# ---------------------------------------------------------------- branches
def test_branch_create_edit_and_archive(demo):
    listed = {b["name"]: b for b in demo("GET", ORG + "/branches", "olivia")["branches"]}
    assert {"Mumbai", "Delhi", "New York", "Africa"} <= set(listed)
    mumbai = listed["Mumbai"]
    assert set(mumbai) >= {"id", "name", "city", "country", "timezone", "status", "member_count"}
    assert mumbai["status"] == "active" and mumbai["member_count"] >= 2

    body = {"name": "Bengaluru", "city": "Bengaluru", "country": "in", "timezone": "Asia/Kolkata"}
    made = demo("POST", ORG + "/branches", "olivia", 201, json=body)
    assert (made["name"], made["country"], made["status"], made["member_count"]) == ("Bengaluru", "IN", "active", 0)
    assert demo("POST", ORG + "/branches", "bela", 409, json={**body, "name": "bengaluru"})["detail"] == (
        "A branch with this name already exists.")
    demo("POST", ORG + "/branches", "olivia", 422, json={**body, "name": "Pune", "timezone": "Mars/Base"})
    demo("POST", ORG + "/branches", "olivia", 422, json={**body, "name": "Pune", "country": "IND"})
    demo("POST", ORG + "/branches", "riya", 404, json={**body, "name": "Pune"})
    demo("POST", ORG + "/branches", "branch-manager", 404, json={**body, "name": "Pune"})

    assert demo("PATCH", ORG + f"/branches/{MUMBAI}", "branch-manager", json={"city": "Bombay"})["city"] == "Bombay"
    demo("PATCH", ORG + f"/branches/{DELHI}", "branch-manager", 404, json={"city": "x"})

    # Archive Mumbai: home members, open briefs and events move to Delhi; live deals keep their branch.
    archive = ORG + f"/branches/{MUMBAI}/archive"
    assert demo("POST", archive, "bela", 403, json={"move_to_branch_id": DELHI})["detail"] == PROOF
    demo("POST", archive, "branch-manager", 404, json={"move_to_branch_id": DELHI,
                                                       "step_up_event_id": org_proof(demo, "branch-manager")})
    demo("POST", archive, "bela", 422, json={"move_to_branch_id": MUMBAI, "step_up_event_id": org_proof(demo, "bela")})
    homes = sql(demo, "SELECT count(*) FROM org_members WHERE home_branch_id=%s", sid("branch:mum"))[0][0]
    result = demo("POST", archive, "bela", json={"move_to_branch_id": DELHI, "step_up_event_id": org_proof(demo, "bela")})
    assert result["branch"]["status"] == "archived" and result["branch"]["archived_at"] is not None
    assert result["moved"]["members"] == homes and result["moved"]["briefs"] >= 1
    assert result["moved"]["budgets_archived"] == 1
    assert sql(demo, "SELECT branch_id FROM briefs WHERE id=%s", sid("brief:summer")) == [(sid("branch:del"),)]
    assert sql(demo, "SELECT branch_id FROM deals WHERE id=%s", sid("deal:summer")) == [(sid("branch:mum"),)]
    assert demo("GET", f"/deals/{sid('deal:summer')}/workspace", "olivia")["id"] == str(sid("deal:summer"))
    names = {b["name"] for b in demo("GET", ORG + "/branches", "olivia")["branches"]}
    assert "Mumbai" not in names
    archived = {b["name"]: b for b in demo("GET", ORG + "/branches", "olivia",
                                           params={"include_archived": True})["branches"]}
    assert archived["Mumbai"]["status"] == "archived"
    assert demo("POST", archive, "bela", 409, json={"move_to_branch_id": DELHI,
                                                    "step_up_event_id": org_proof(demo, "bela")})["detail"] == (
        "This branch is already archived.")

    # The last active branch of a company cannot be archived.
    main = sql(demo, "SELECT id FROM org_branches WHERE org_id=%s", sid("org:talent-desk"))[0][0]
    proof = step_up(demo, "max", "role_change", "organization", sid("org:talent-desk"))
    assert demo("POST", f"/organizations/{sid('org:talent-desk')}/branches/{main}/archive", "max", 409,
                json={"move_to_branch_id": str(main), "step_up_event_id": proof})["detail"] == (
        "The last active branch cannot be archived.")


# ---------------------------------------------------------------- budgets
def test_budgets_follow_branch_visibility_and_spend_limits(demo):
    everything = demo("GET", ORG + "/budgets", "olivia")
    assert {b["branch"] for b in everything["budgets"]} == {"Mumbai", "Delhi", "New York", "Africa", None}
    assert everything["base_currency"] == "INR" and everything["my_spend_limit"] is None
    assert {b["branch"] for b in demo("GET", ORG + "/budgets", "branch-manager")["budgets"]} == {"Mumbai"}
    # Kiran's seeded two-week override shows her the Delhi budget only.
    assert {b["branch"] for b in demo("GET", ORG + "/budgets", "kiran.lumen")["budgets"]} == {"Delhi"}
    demo("GET", ORG + "/budgets", "riya", 404)

    start = datetime.now(UTC).date().replace(month=1, day=1)
    body = {"branch_id": DELHI, "period_start": str(start), "period_end": str(start.replace(month=3, day=31)),
            "amount": "75000.00"}
    assert demo("POST", ORG + "/budgets", "bela", 403, json=body)["detail"] == PROOF
    made = demo("POST", ORG + "/budgets", "bela", 201, json={**body, "step_up_event_id": org_proof(demo, "bela")})
    assert (made["branch"], made["currency"], float(made["amount"]), made["assigned_by_name"]) == (
        "Delhi", "INR", 75000, "Bela Brandmanager")
    # Fiona can set budgets but her spend limit is 0.
    limited = demo("POST", ORG + "/budgets", "fiona", 409, json={**body, "step_up_event_id": org_proof(demo, "fiona")})
    assert limited["detail"].startswith("This budget is above your spend limit")
    demo("POST", ORG + "/budgets", "bela", 422, json={**body, "period_end": "2000-01-01",
                                                      "step_up_event_id": org_proof(demo, "bela")})
    demo("POST", ORG + "/budgets", "riya", 404, json={**body, "step_up_event_id": org_proof(demo, "riya")})

    edited = demo("PATCH", ORG + f"/budgets/{made['id']}", "bela",
                  json={"amount": "90000", "step_up_event_id": org_proof(demo, "bela")})
    assert float(edited["amount"]) == 90000
    demo("PATCH", ORG + f"/budgets/{made['id']}", "fiona", 409,
         json={"amount": "1", "step_up_event_id": org_proof(demo, "fiona")})
    archived = demo("POST", ORG + f"/budgets/{made['id']}/archive", "olivia",
                    json={"step_up_event_id": org_proof(demo, "olivia")})
    assert archived["archived_at"] is not None
    assert made["id"] not in {b["id"] for b in demo("GET", ORG + "/budgets", "olivia")["budgets"]}
    assert made["id"] in {b["id"] for b in demo("GET", ORG + "/budgets", "olivia",
                                                params={"include_archived": True})["budgets"]}


# ---------------------------------------------------------------- offboarding
def test_offboarding_a_staff_account_ends_creator_access_and_releases_soft_claims(demo):
    nina = create_staff(demo, "olivia")["member_id"]
    nina_user = sql(demo, "SELECT id FROM users WHERE username='nina.lumen'")[0][0]
    cara, cara_user = sid("creator:cara"), sid("user:cara")
    sql(demo, """
        INSERT INTO creator_managers(creator_id,manager_user_id,invited_email,status,role_id,invited_by_user_id,
                                     accepted_at,verified_at)
        VALUES (%s,%s,'nina.kapoor@example.com','active',%s,%s,now(),now()) RETURNING id
        """, cara, nina_user, sid("creator-role:cara:scheduler"), cara_user)
    granted = sql(demo, "SELECT granted FROM fn_claim_creator(%s,%s,%s,%s)",
                  sid("org"), sid("creator:maya"), nina, sid("branch:mum"))[0][0]
    assert granted is True

    result = act(demo, "olivia", nina, "offboard", reason="Contract ended")
    steps = result["steps"]
    assert result["member"]["status"] == "removed"
    assert (steps["claims_released"], steps["claims_queued"], steps["roles_revoked"]) == (1, 0, 1)
    assert (steps["creator_access_revoked"], steps["creators_notified"], steps["sign_in_blocked"]) == (1, 1, True)
    assert sql(demo, "SELECT status::text,revoked_reason FROM creator_managers WHERE manager_user_id=%s", nina_user) == [
        ("revoked", "Offboarded by Lumen Beverages")]
    assert sql(demo, "SELECT type,creator_id FROM notifications WHERE recipient_user_id=%s AND type='manager.revoked'",
               cara_user) == [("manager.revoked", cara)]
    assert demo.http.post("/api/v1/demo/session", json={"key": "nina.lumen"}).status_code == 404
    assert sql(demo, "SELECT release_reason::text FROM outreach_claims WHERE creator_id=%s AND owner_member_id=%s",
               sid("creator:maya"), nina) == [("owner_removed",)]


def test_offboarding_with_a_backup_moves_live_deals(demo):
    riya, aman = member("riya"), member("aman")
    deals = sql(demo, "SELECT id FROM deals WHERE owner_member_id=%s AND status NOT IN ('completed','cancelled')", riya)
    assert act(demo, "olivia", riya, "offboard", 422, backup_member_id=str(riya))["detail"] == (
        "The backup must be another active member of this company.")
    result = act(demo, "olivia", riya, "offboard", backup_member_id=str(aman))
    # Relationships move to the backup together with their deals, so owner and deal owner never split.
    assert result["backup_used"] is True and result["steps"]["claims_reassigned"] >= 1
    assert result["steps"]["deals_queued"] == 0 and result["steps"]["claims_queued"] == 0
    assert sql(demo, "SELECT count(*) FROM deals WHERE id=ANY(%s) AND owner_member_id=%s",
               [d[0] for d in deals], aman) == [(len(deals),)]
    assert sql(demo, "SELECT count(*) FROM outreach_claims WHERE owner_member_id=%s AND released_at IS NULL",
               riya) == [(0,)]
    assert sql(demo, "SELECT owner_member_id FROM deals WHERE id=%s", sid("deal:summer")) == [(aman,)]
    assert sql(demo, """
        SELECT org_member_id FROM deal_participants WHERE deal_id=%s AND participant_role='owner' AND removed_at IS NULL
        """, sid("deal:summer")) == [(aman,)]
    # A backup who cannot own deals leaves them in the queue instead.
    queued = act(demo, "olivia", member("branch-manager"), "offboard", backup_member_id=str(member("fiona")))
    assert queued["backup_used"] is False
    # The old path is an alias.
    demo("POST", ORG + f"/team/members/{member('viewer')}/offboard", "olivia",
         json={"step_up_event_id": member_proof(demo, "olivia", member("viewer"))})


# ---------------------------------------------------------------- reassignment queue
def test_reassignment_queue_lists_assigns_and_dismisses(demo):
    riya, meera = member("riya"), member("branch-manager")
    items = demo("GET", ORG + "/reassignments", "olivia")["reassignments"]
    vikram = next(q for q in items if q["creator_id"] == str(sid("creator:vikram")))
    assert (vikram["subject_type"], vikram["creator_name"], vikram["from_name"], vikram["branch"], vikram["reason"],
            vikram["status"], vikram["claim_state"]) == (
        "outreach_claim", "Vikram Sen", "Neha Joshi", "Mumbai", "offboarding", "queued", "engaged")
    assert any(q["id"] == vikram["id"] for q in demo("GET", ORG + "/reassignments", "branch-manager")["reassignments"])
    for who in ("viewer", "riya", "kiran.lumen"):
        demo("GET", ORG + "/reassignments", who, 404)

    path = ORG + f"/reassignments/{vikram['id']}/assign"
    proof = step_up(demo, "olivia", "owner_change", "creator", sid("creator:vikram"))
    assert demo("POST", path, "olivia", 403, json={"to_member_id": str(riya)})["detail"] == PROOF
    assert demo("POST", path, "olivia", 409, json={"to_member_id": str(member("fiona")), "step_up_event_id": proof})[
        "detail"] == "This person cannot own creator relationships."
    done = demo("POST", path, "olivia", json={"to_member_id": str(riya), "step_up_event_id": proof})
    assert done["item"]["status"] == "assigned" and done["item"]["assigned_to_name"] == "Riya Mumbai"
    assert done["claim"]["owner_name"] == "Riya Mumbai"
    proof = step_up(demo, "olivia", "owner_change", "creator", sid("creator:vikram"))
    assert demo("POST", path, "olivia", 409, json={"to_member_id": str(riya), "step_up_event_id": proof})["detail"] == (
        "This item is no longer waiting for a new owner.")

    # Offboarding Riya queues her deal; a Branch Manager assigns it in their branch, then dismisses a claim.
    act(demo, "olivia", riya, "offboard")
    queue = {(q["subject_type"], q["creator_name"]): q for q in
             demo("GET", ORG + "/reassignments", "branch-manager")["reassignments"]}
    deal_item = queue[("deal", "Cara Sharma")]
    assert deal_item["deal_title"] and deal_item["deal_id"] == str(sid("deal:summer"))
    moved = demo("POST", ORG + f"/reassignments/{deal_item['id']}/assign", "branch-manager", json={
        "to_member_id": str(meera), "step_up_event_id": step_up(demo, "branch-manager", "owner_change", "creator",
                                                                sid("creator:cara"))})
    assert moved["deal"]["owner_name"] == "Meera Iyer" and moved["item"]["status"] == "assigned"
    esha = queue[("outreach_claim", "Esha Rao")]
    dismissed = demo("POST", ORG + f"/reassignments/{esha['id']}/dismiss", "branch-manager", json={"reason": "Ended"})
    assert dismissed["status"] == "dismissed"
    assert all(q["id"] != esha["id"] for q in demo("GET", ORG + "/reassignments", "olivia")["reassignments"])
    assert any(q["id"] == esha["id"] for q in demo("GET", ORG + "/reassignments", "olivia",
                                                   params={"status": "dismissed"})["reassignments"])


# ---------------------------------------------------------------- scheduled job
def test_expire_access_job(demo, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "cron-secret-for-tests")
    job = "/internal/jobs/expire-access"
    assert demo.http.post(job).status_code == 401
    assert demo.http.post(job, headers={"X-Cron-Secret": "wrong"}).status_code == 401
    # Kiran's seeded role ends in five days; move its end into the past.
    sql(demo, "UPDATE org_member_roles SET valid_until=now()-interval '1 minute' WHERE member_id=%s "
              "AND revoked_at IS NULL RETURNING id", KIRAN)
    response = demo.http.post(job, headers={"X-Cron-Secret": "cron-secret-for-tests"})
    assert response.status_code == 200
    ended = response.json()["ended"]
    assert set(ended) == {"org_role_assignment", "org_override", "access_request", "creator_override",
                          "creator_manager"}
    assert ended["org_role_assignment"] >= 1
    assert sql(demo, "SELECT count(*) FROM org_member_roles WHERE member_id=%s AND revoked_at IS NULL", KIRAN) == [(0,)]
    again = demo.http.post(job, headers={"X-Cron-Secret": "cron-secret-for-tests"}).json()["ended"]
    assert again["org_role_assignment"] == 0
