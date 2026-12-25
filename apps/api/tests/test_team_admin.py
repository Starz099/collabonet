"""Brand team administration against the full demo seed: team reads, invites, role changes, offboarding,
custom roles and forced reassignment of a creator relationship (contract section B).
"""
from datetime import timedelta

from db.seed import sid
from db.seed_team import SOCIAL_LEAD
from tests.test_demo_workspace import ORG, demo, sql, step_up  # noqa: F401 - demo fixture and helpers

MUMBAI, DELHI = str(sid("branch:mum")), str(sid("branch:del"))
VIKRAM = sid("creator:vikram")
PROOF = "A fresh verification for this action is required"
BRANCH_ONLY = "A Branch Manager manages only Marketing and Viewer members of their own branch."
INVITE_KEYS = {"id", "email", "role_key", "role", "branch_id", "branch", "status", "invited_by_name", "created_at",
               "expires_at"}
ROLE_KEYS = {"id", "name", "description", "rank", "permissions", "created_at"}
QUEUE_KEYS = {"id", "subject_type", "subject_id", "creator_id", "creator_name", "from_member_id", "from_name",
              "branch_id", "branch", "reason", "created_at"}


def member(key):
    return sid(f"member:{key}")


def invite(demo, who, expected=201, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "organization", sid("org"))
    return demo("POST", ORG + "/team/invites", who, expected, json=body)


def set_role(demo, who, member_id, expected=200, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "org_member", member_id)
    return demo("POST", ORG + f"/team/members/{member_id}/role", who, expected, json=body)


def offboard(demo, who, member_id, expected=200, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "org_member", member_id)
    return demo("POST", ORG + f"/team/members/{member_id}/offboard", who, expected, json=body)


def create_role(demo, who, expected=201, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "organization", sid("org"))
    return demo("POST", ORG + "/team/roles", who, expected, json=body)


def reassign(demo, who, creator_id, to_member_id, expected=200, *, proof=True, **body):
    body["to_member_id"] = str(to_member_id)
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "owner_change", "creator", creator_id)
    return demo("POST", ORG + f"/outreach/{creator_id}/reassign", who, expected, json=body)


def live_roles(demo, member_id):
    return sql(demo, """
        SELECT r.name,mr.branch_id FROM org_member_roles mr JOIN org_roles r ON r.id=mr.role_id
        WHERE mr.member_id=%s AND mr.revoked_at IS NULL ORDER BY r.name
        """, member_id)


# ---------------------------------------------------------------- reads
def test_team_reads_show_system_roles_invites_custom_roles_and_the_queue(demo):
    team = demo("GET", ORG + "/team", "olivia")
    members = {m["name"]: m for m in team["members"]}
    neha = members["Neha Joshi"]
    assert (neha["status"], neha["role_key"], neha["branch"], neha["custom_roles"]) == ("suspended", "marketing", "Mumbai", [])
    kiran = next(i for i in team["invites"] if i["email"] == "kiran@lumen.example")
    assert set(kiran) == INVITE_KEYS
    assert (kiran["role_key"], kiran["branch"], kiran["status"], kiran["invited_by_name"]) == (
        "marketing", "Delhi", "pending", "Bela Brandmanager")
    social = next(r for r in team["custom_roles"] if r["name"] == "Social Lead")
    assert set(social) == ROLE_KEYS and social["rank"] == 30 and social["permissions"] == sorted(SOCIAL_LEAD)
    queued = next(q for q in team["reassignments"] if q["creator_id"] == str(VIKRAM))
    assert set(queued) == QUEUE_KEYS
    assert (queued["subject_type"], queued["creator_name"], queued["from_name"], queued["branch"], queued["reason"]) == (
        "outreach_claim", "Vikram Sen", "Neha Joshi", "Mumbai", "offboarding")

    # A Branch Manager sees only their own branch's invites; the Mumbai queue entry stays visible.
    mumbai = demo("GET", ORG + "/team", "branch-manager")
    assert all(i["email"] != "kiran@lumen.example" for i in mumbai["invites"])
    assert any(q["creator_id"] == str(VIKRAM) for q in mumbai["reassignments"])

    claims = {c["creator_id"]: c for c in demo("GET", ORG + "/relationships", "riya")["claims"]}
    vikram = claims[str(VIKRAM)]
    assert (vikram["owner_name"], vikram["state"], vikram["branch"]) == ("Neha Joshi", "engaged", "Mumbai")
    assert vikram["owner_status"] == "suspended" and vikram["needs_reassignment"] is True
    cara = claims[str(sid("creator:cara"))]
    assert cara["owner_status"] == "active" and cara["needs_reassignment"] is False

    # A custom role adds to the system role; role_key keeps showing the system role.
    set_role(demo, "olivia", member("viewer"), custom_role_id=social["id"])
    me = demo("GET", ORG + "/membership", "viewer")
    assert me["role_key"] == "viewer" and me["role"] == "Viewer"
    sana = next(m for m in demo("GET", ORG + "/team", "olivia")["members"] if m["name"] == "Sana Khan")
    assert sana["role_key"] == "viewer" and sana["custom_roles"] == [{"id": social["id"], "name": "Social Lead"}]

    # Team view without member management: the team is visible, the invites are not.
    reader = create_role(demo, "olivia", name="Team Reader", permissions=["brand.team.view"])
    set_role(demo, "olivia", member("viewer"), custom_role_id=reader["id"])
    view = demo("GET", ORG + "/team", "viewer")
    assert view["invites"] == [] and "Olivia Owner" in {m["name"] for m in view["members"]}
    assert {r["name"] for r in view["custom_roles"]} >= {"Social Lead", "Team Reader"}
    demo("GET", ORG + "/team", "riya", 404)


# ---------------------------------------------------------------- invites
def test_member_invites_follow_permission_rank_scope_and_duplicate_rules(demo):
    body = {"email": "new.person@lumen.example", "role_key": "marketing", "branch_id": MUMBAI}
    invite(demo, "riya", 404, **body)
    invite(demo, "fiona", 404, **body)
    assert invite(demo, "olivia", 403, proof=False, **body)["detail"] == PROOF
    wrong = step_up(demo, "olivia", "owner_change", "organization", sid("org"))
    demo("POST", ORG + "/team/invites", "olivia", 403, json={**body, "step_up_event_id": wrong})

    assert invite(demo, "bela", 409, email="boss@lumen.example", role_key="owner")["detail"] == (
        "You cannot grant a role above your own.")
    assert invite(demo, "branch-manager", 409, email="money@lumen.example", role_key="finance",
                  branch_id=MUMBAI)["detail"] == BRANCH_ONLY
    invite(demo, "branch-manager", 404, email="far@lumen.example", role_key="marketing", branch_id=DELHI)
    invite(demo, "branch-manager", 404, email="wide@lumen.example", role_key="viewer")
    assert invite(demo, "olivia", 422, email="bm@lumen.example", role_key="brand_manager",
                  branch_id=MUMBAI)["detail"] == "This role is organization-wide."
    assert invite(demo, "olivia", 422, email="mk@lumen.example", role_key="marketing")["detail"] == (
        "Pick a branch for this role.")
    invite(demo, "olivia", 404, email="mk@lumen.example", role_key="marketing", branch_id=str(sid("branch:nowhere")))
    assert invite(demo, "olivia", 409, email="Riya@Lumen.example", role_key="viewer")["detail"] == (
        "This person is already a member.")
    assert invite(demo, "olivia", 409, email="neha@lumen.example", role_key="viewer")["detail"] == (
        "This person is already a member.")
    assert invite(demo, "bela", 409, email="KIRAN@lumen.example", role_key="marketing", branch_id=DELHI)["detail"] == (
        "An invite is already pending for this email and role.")
    demo("POST", ORG + "/team/invites", "olivia", 422, json={**body, "email": "not-an-email"})
    demo("POST", ORG + "/team/invites", "olivia", 422, json={**body, "role_key": "superuser"})

    made = invite(demo, "branch-manager", **body)
    assert set(made) == INVITE_KEYS and not any("token" in key for key in made)
    assert (made["email"], made["role_key"], made["branch"], made["status"], made["invited_by_name"]) == (
        "new.person@lumen.example", "marketing", "Mumbai", "pending", "Meera Iyer")
    stored = sql(demo, "SELECT length(token_hash),expires_at-created_at,status::text FROM org_member_invites WHERE id=%s",
                 made["id"])
    assert stored == [(32, timedelta(days=7), "pending")]
    assert made["id"] in {i["id"] for i in demo("GET", ORG + "/team", "branch-manager")["invites"]}
    assert made["id"] in {i["id"] for i in demo("GET", ORG + "/team", "olivia")["invites"]}
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='member.invited' AND entity_id=%s AND on_behalf_of_org_id=%s",
               made["id"], sid("org")) == [(1,)]
    viewer = invite(demo, "olivia", email="auditor@lumen.example", role_key="viewer")
    assert viewer["branch_id"] is None and viewer["branch"] is None

    proof = step_up(demo, "olivia", "role_change", "organization", sid("org"))
    demo("POST", ORG + "/team/invites", "olivia", 201,
         json={"email": "one@lumen.example", "role_key": "finance", "step_up_event_id": proof})
    demo("POST", ORG + "/team/invites", "olivia", 403,
         json={"email": "two@lumen.example", "role_key": "finance", "step_up_event_id": proof})


# ---------------------------------------------------------------- role changes
def test_role_changes_protect_owners_ranks_and_branches(demo):
    olivia, bela, riya, aman, fiona, sana = (member(k) for k in ("olivia", "bela", "riya", "aman", "fiona", "viewer"))
    detail = lambda *args, **body: set_role(demo, *args, **body)["detail"]  # noqa: E731
    set_role(demo, "riya", aman, 404, role_key="viewer")
    assert detail("olivia", bela, 403, proof=False, role_key="viewer") == PROOF
    assert detail("olivia", olivia, 409, role_key="viewer") == "Keep at least one other active Owner. Add a second Owner first."
    assert detail("bela", olivia, 409, role_key="viewer") == "Only an Owner changes an Owner."
    assert detail("bela", bela, 409, role_key="viewer") == "Ask another administrator to change your own role."
    assert detail("bela", fiona, 409, role_key="owner") == "You cannot grant a role above your own."
    assert detail("branch-manager", riya, 409, role_key="finance") == BRANCH_ONLY
    assert detail("branch-manager", riya, 409, custom_role_id=str(sid("role:social-lead"))) == BRANCH_ONLY
    assert detail("branch-manager", riya, 409, role_key="marketing", branch_id=DELHI) == BRANCH_ONLY
    set_role(demo, "branch-manager", aman, 404, role_key="viewer")
    set_role(demo, "olivia", member("neha"), 404, role_key="viewer")
    set_role(demo, "olivia", aman, 404, custom_role_id=str(sid("role:missing")))
    assert detail("olivia", aman, 422, role_key="brand_manager", branch_id=DELHI) == "This role is organization-wide."
    demo("POST", ORG + f"/team/members/{aman}/role", "olivia", 422,
         json={"role_key": "viewer", "custom_role_id": str(sid("role:social-lead"))})
    demo("POST", ORG + f"/team/members/{aman}/role", "olivia", 422, json={})

    changed = set_role(demo, "branch-manager", riya, role_key="viewer")
    assert (changed["role_key"], changed["branch"], changed["status"]) == ("viewer", "Mumbai", "active")
    assert live_roles(demo, riya) == [("Viewer", sid("branch:mum"))]

    promoted = set_role(demo, "olivia", bela, role_key="owner")
    assert promoted["role_key"] == "owner" and promoted["branch_id"] is None

    # Two Owners now: a custom role swaps out Finance, the member keeps Viewer underneath, and the Owners are alerted.
    brief = {"title": "Spring Mocktails", "description": "Three reels for spring.", "budget_amount": "20000",
             "branch_id": MUMBAI}
    demo("POST", ORG + "/briefs", "fiona", 404, json=brief)
    demo("GET", ORG + "/approvals", "fiona")
    social = str(sid("role:social-lead"))
    custom = set_role(demo, "olivia", fiona, custom_role_id=social)
    assert custom["role_key"] == "viewer" and custom["custom_roles"] == [{"id": social, "name": "Social Lead"}]
    assert live_roles(demo, fiona) == [("Social Lead", None), ("Viewer", None)]
    drafted = demo("POST", ORG + "/briefs", "fiona", 201, json=brief)
    assert drafted["status"] == "draft" and drafted["owner_name"] == "Fiona Finance" and drafted["branch"] == "Mumbai"
    demo("GET", ORG + "/approvals", "fiona", 404)
    assert demo("GET", ORG + "/membership", "fiona")["role_key"] == "viewer"
    rows = sql(demo, """
        SELECT count(*) FILTER (WHERE granted_by_member_id=%s AND step_up_event_id IS NOT NULL),count(*)
        FROM org_member_roles WHERE member_id=%s AND revoked_at IS NULL
        """, olivia, fiona)
    assert rows == [(2, 2)]
    assert sql(demo, "SELECT count(*) FROM risk_alerts WHERE alert_type='role_change' AND member_id=%s AND org_id=%s",
               fiona, sid("org")) == [(1,)]
    notified = sql(demo, "SELECT recipient_user_id FROM notifications WHERE type='member.role_changed' AND entity_id=%s",
                   fiona)
    assert sorted(r[0] for r in notified) == sorted([sid("user:olivia"), sid("user:bela")])
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='member.role_changed' AND entity_id=%s", fiona) == [(1,)]

    assert detail("olivia", olivia, 409, role_key="viewer") == "Ask another administrator to change your own role."
    assert set_role(demo, "bela", olivia, role_key="brand_manager")["role_key"] == "brand_manager"
    assert detail("bela", bela, 409, role_key="viewer") == "Keep at least one other active Owner. Add a second Owner first."
    assert detail("olivia", bela, 409, role_key="viewer") == "Only an Owner changes an Owner."

    # A custom role holding member management still ranks at its system role (Viewer) for these checks.
    ops = create_role(demo, "bela", name="People Ops", permissions=["brand.members.manage", "brand.team.view"])
    set_role(demo, "bela", sana, custom_role_id=ops["id"])
    assert detail("viewer", aman, 409, role_key="viewer") == "You cannot change someone above your own role."


# ---------------------------------------------------------------- offboarding
def test_offboarding_suspends_queues_work_and_ends_access(demo):
    riya, aman = member("riya"), member("aman")
    assert offboard(demo, "olivia", member("olivia"), 409)["detail"] == "You cannot offboard yourself."
    assert offboard(demo, "bela", member("olivia"), 409)["detail"] == (
        "Owners cannot be offboarded here. Change their role first.")
    assert offboard(demo, "olivia", member("neha"), 409)["detail"] == "This member is already offboarded."
    offboard(demo, "riya", aman, 404)
    offboard(demo, "branch-manager", aman, 404)
    offboard(demo, "branch-manager", member("viewer"), 404)
    assert offboard(demo, "branch-manager", riya, 403, proof=False)["detail"] == PROOF
    set_role(demo, "olivia", aman, role_key="finance", branch_id=MUMBAI)
    assert offboard(demo, "branch-manager", aman, 409)["detail"] == BRANCH_ONLY

    claims = sql(demo, """
        SELECT count(*) FROM outreach_claims WHERE owner_member_id=%s AND released_at IS NULL
          AND NOT (state='claimed' AND claim_expires_at<=now())
        """, riya)[0][0]
    deals = sql(demo, "SELECT count(*) FROM deals WHERE owner_member_id=%s AND status NOT IN ('completed','cancelled')",
                riya)[0][0]
    assert claims >= 2 and deals >= 1  # Cara and Esha, and the Summer Cooler deal
    session = sql(demo, "INSERT INTO user_sessions(user_id,expires_at) VALUES (%s,now()+interval '1 day') RETURNING id",
                  sid("user:riya"))[0][0]

    result = offboard(demo, "branch-manager", riya, reason="Moved to another company")
    assert result["queued"] == claims + deals
    assert (result["member"]["status"], result["member"]["role_key"], result["member"]["name"]) == (
        "suspended", "marketing", "Riya Mumbai")
    assert sql(demo, "SELECT revoked_reason FROM user_sessions WHERE id=%s", session) == [("offboarding",)]
    demo("GET", ORG + "/membership", "riya", 404)
    demo("GET", ORG + "/briefs", "riya", 404)
    demo("GET", f"/deals/{sid('deal:summer')}/workspace", "riya", 404)

    queue = [q for q in demo("GET", ORG + "/team", "olivia")["reassignments"] if q["from_member_id"] == str(riya)]
    assert len(queue) == claims + deals and {q["reason"] for q in queue} == {"offboarding"}
    assert {(q["subject_type"], q["creator_name"]) for q in queue} >= {
        ("outreach_claim", "Cara Sharma"), ("outreach_claim", "Esha Rao"), ("deal", "Cara Sharma")}
    assert any(q["subject_type"] == "deal" and q["subject_id"] == str(sid("deal:summer")) for q in queue)
    claim = next(c for c in demo("GET", ORG + "/relationships", "olivia")["claims"]
                 if c["creator_id"] == str(sid("creator:cara")))
    assert claim["owner_status"] == "suspended" and claim["needs_reassignment"] is True
    assert offboard(demo, "olivia", riya, 409)["detail"] == "This member is already offboarded."
    assert sql(demo, "SELECT metadata->>'queued',metadata->>'reason' FROM audit_log WHERE action='member.suspended' "
                     "AND entity_id=%s", riya) == [(str(claims + deals), "Moved to another company")]


# ---------------------------------------------------------------- custom roles
def test_custom_roles_validate_input_and_copy_guarded_grants(demo):
    body = {"name": "Deal Desk", "permissions": ["brand.contracts.sign", "brand.payments.release", "brand.deals.view",
                                                 "brand.data.export_roster", "brand.disputes.request"]}
    create_role(demo, "branch-manager", 404, **body)
    create_role(demo, "riya", 404, **body)
    assert create_role(demo, "olivia", 403, proof=False, **body)["detail"] == PROOF
    create_role(demo, "olivia", 422, **{**body, "permissions": ["brand.contracts.sign", "brand.nope"]})
    create_role(demo, "olivia", 422, **{**body, "permissions": ["creator.chat.read"]})
    create_role(demo, "olivia", 422, **{**body, "permissions": []})
    assert create_role(demo, "olivia", 409, **{**body, "name": "social LEAD"})["detail"] == (
        "A role with this name already exists.")
    assert create_role(demo, "olivia", 409, **{**body, "name": "Viewer"})["detail"] == (
        "A role with this name already exists.")

    role = create_role(demo, "bela", description="Signs and pays inside the limits.", **body)
    assert set(role) == ROLE_KEYS and role["name"] == "Deal Desk" and role["rank"] == 30
    assert role["permissions"] == sorted(body["permissions"])
    grants = {key: rest for key, *rest in sql(demo, """
        SELECT p.key,rp.scope::text,rp.condition_key,rp.requires_flag::text,rp.limit_kind::text
        FROM org_role_permissions rp JOIN permissions p ON p.id=rp.permission_id WHERE rp.role_id=%s
        """, role["id"])}
    assert grants == {
        "brand.contracts.sign": ["organization", "within_signing_limit", "authorized_signatory", "signing"],
        "brand.payments.release": ["organization", "above_limit_needs_second_approver", None, "release"],
        "brand.deals.view": ["organization", None, None, None],
        "brand.data.export_roster": ["organization", "logged_and_rate_limited", None, None],
        "brand.disputes.request": ["organization", "request_only", None, None],
    }
    assert sql(demo, "SELECT scope_rule::text,created_by_member_id,is_system FROM org_roles WHERE id=%s",
               role["id"]) == [("either", member("bela"), False)]
    assert any(r["id"] == role["id"] for r in demo("GET", ORG + "/team", "olivia")["custom_roles"])
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='role.created' AND entity_id=%s", role["id"]) == [(1,)]

    # Assigned to a branch member, both rows keep the member's branch.
    assigned = set_role(demo, "olivia", member("riya"), custom_role_id=role["id"])
    assert assigned["branch"] == "Mumbai" and assigned["custom_roles"] == [{"id": role["id"], "name": "Deal Desk"}]
    assert live_roles(demo, member("riya")) == [("Deal Desk", sid("branch:mum")), ("Viewer", sid("branch:mum"))]


# ---------------------------------------------------------------- forced reassignment
def test_forced_reassignment_of_the_seeded_vikram_claim(demo):
    riya, aman, neha, olivia = member("riya"), member("aman"), member("neha"), member("olivia")
    for who in ("branch-manager", "riya", "fiona", "viewer"):
        reassign(demo, who, VIKRAM, riya, 404)
    assert reassign(demo, "olivia", VIKRAM, riya, 403, proof=False)["detail"] == PROOF
    wrong = step_up(demo, "olivia", "owner_change", "creator", sid("creator:cara"))
    demo("POST", ORG + f"/outreach/{VIKRAM}/reassign", "olivia", 403,
         json={"to_member_id": str(riya), "step_up_event_id": wrong})
    assert reassign(demo, "olivia", VIKRAM, member("fiona"), 409)["detail"] == "This person cannot own creator relationships."
    assert reassign(demo, "olivia", VIKRAM, neha, 409)["detail"] == "This person cannot own creator relationships."
    assert reassign(demo, "olivia", VIKRAM, sid("member:nobody"), 409)["detail"] == (
        "This person cannot own creator relationships.")
    assert reassign(demo, "olivia", sid("creator:cara"), riya, 409)["detail"] == "This person already owns the relationship."
    reassign(demo, "olivia", sid("creator:nia"), riya, 404)

    claim = reassign(demo, "olivia", VIKRAM, riya, reason="Riya covers Mumbai food creators now.")
    assert (claim["owner_member_id"], claim["owner_name"], claim["branch"], claim["state"]) == (
        str(riya), "Riya Mumbai", "Mumbai", "engaged")
    assert claim["needs_reassignment"] is False and claim["owner_status"] == "active"
    assert {"claim_id", "creator_id", "delegations", "watchers", "engaged_at"} <= set(claim)
    assert sql(demo, """
        SELECT from_member_id,to_member_id,kind::text,decided_by_member_id,reason FROM outreach_claim_transfers
        WHERE claim_id=%s
        """, claim["claim_id"]) == [(neha, riya, "forced_reassignment", olivia, "Riya covers Mumbai food creators now.")]
    assert sql(demo, """
        SELECT status::text,assigned_to_member_id,assigned_by_member_id,resolved_at IS NOT NULL FROM reassignment_queue
        WHERE id=%s
        """, sid("reassignment:neha:vikram")) == [("assigned", riya, olivia, True)]
    assert sql(demo, "SELECT last_owner_member_id FROM brand_creator_relationships WHERE org_id=%s AND creator_id=%s",
               sid("org"), VIKRAM) == [(neha,)]
    assert all(q["creator_id"] != str(VIKRAM) for q in demo("GET", ORG + "/team", "olivia")["reassignments"])
    after = next(c for c in demo("GET", ORG + "/relationships", "riya")["claims"] if c["creator_id"] == str(VIKRAM))
    assert after["needs_reassignment"] is False and after["owner_name"] == "Riya Mumbai"

    moved = reassign(demo, "bela", VIKRAM, aman)
    assert (moved["owner_name"], moved["branch"]) == ("Aman Delhi", "Delhi")
    assert sql(demo, "SELECT count(*) FROM audit_log WHERE action='outreach.reassigned' AND entity_id=%s",
               claim["claim_id"]) == [(2,)]


def test_reassignment_after_offboarding_moves_the_thread_contact_and_open_deals(demo):
    riya, meera, cara = member("riya"), member("branch-manager"), sid("creator:cara")
    offboard(demo, "olivia", riya)
    open_deals = [row[0] for row in sql(demo, """
        SELECT id FROM deals WHERE org_id=%s AND creator_id=%s AND owner_member_id=%s
          AND status NOT IN ('completed','cancelled')
        """, sid("org"), cara, riya)]
    assert sid("deal:summer") in open_deals

    claim = reassign(demo, "olivia", cara, meera)
    assert (claim["owner_name"], claim["branch"], claim["needs_reassignment"]) == ("Meera Iyer", "Mumbai", False)
    contacts = sql(demo, """
        SELECT org_member_id,is_primary_contact FROM chat_participants
        WHERE thread_id=%s AND side='brand' AND removed_at IS NULL
        """, sid("thread:cara"))
    assert [m for m, primary in contacts if primary] == [meera] and (riya, False) in contacts
    assert sql(demo, "SELECT DISTINCT owner_member_id FROM deals WHERE id=ANY(%s)", open_deals) == [(meera,)]
    assert sql(demo, """
        SELECT org_member_id FROM deal_participants WHERE deal_id=%s AND participant_role='owner' AND removed_at IS NULL
        """, sid("deal:summer")) == [(meera,)]
    assert demo("GET", f"/deals/{sid('deal:summer')}/workspace", "branch-manager")["owner_name"] == "Meera Iyer"
    resolved = sql(demo, """
        SELECT status::text,assigned_to_member_id FROM reassignment_queue
        WHERE from_member_id=%s AND (subject_id=%s OR subject_id=ANY(%s))
        """, riya, claim["claim_id"], open_deals)
    assert len(resolved) == 1 + len(open_deals) and set(resolved) == {("assigned", meera)}
    waiting = demo("GET", ORG + "/team", "olivia")["reassignments"]
    assert any(q["creator_id"] == str(sid("creator:esha")) for q in waiting)
    assert all(q["creator_id"] != str(cara) for q in waiting)
