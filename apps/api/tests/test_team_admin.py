"""Team administration and the role builder against the full demo seed.

Roles are custom and permission-based. The owner is a field, role assignments carry branch/end dates,
and every grant or role change is subject to the subset rule.
"""
from datetime import datetime, timedelta, timezone

from db.seed import sid
from db.seed_team import SOCIAL_LEAD
from tests.test_demo_workspace import ORG, demo, sql, step_up  # noqa: F401 - demo fixture and helpers

MUMBAI, DELHI = str(sid("branch:mum")), str(sid("branch:del"))
VIKRAM = sid("creator:vikram")
PROOF = "A fresh verification for this action is required"
ROLE_IDS = {
    "Brand Manager": sid("role:lumen:brand-manager"),
    "Branch Manager": sid("role:lumen:branch-manager"),
    "Marketing Employee": sid("role:lumen:marketing-employee"),
    "Finance": sid("role:lumen:finance"),
    "Viewer": sid("role:lumen:viewer"),
    "Social Lead": sid("role:social-lead"),
}
QUEUE_KEYS = {"id", "subject_type", "subject_id", "creator_id", "creator_name", "from_member_id", "from_name",
              "branch_id", "branch", "reason", "created_at"}


def member(key):
    return sid(f"member:{key}")


def invite(demo, who, expected=201, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "organization", sid("org"))
    return demo("POST", ORG + "/team/invites", who, expected, json=body)


def set_roles(demo, who, member_id, roles, expected=200, *, proof=True):
    body = {"roles": [{"role_id": str(r["role_id"]), "branch_id": r.get("branch_id"),
                       "valid_until": r.get("valid_until")} for r in roles]}
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "org_member", member_id)
    return demo("PUT", ORG + f"/members/{member_id}/roles", who, expected, json=body)


def set_role(demo, who, member_id, role_id, branch_id=None, expected=200, *, proof=True):
    return set_roles(demo, who, member_id, [{"role_id": role_id, "branch_id": branch_id}], expected, proof=proof)


def create_role(demo, who, expected=201, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "organization", sid("org"))
    return demo("POST", ORG + "/roles", who, expected, json=body)


def offboard(demo, who, member_id, expected=200, *, proof=True, **body):
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "role_change", "org_member", member_id)
    return demo("POST", ORG + f"/team/members/{member_id}/offboard", who, expected, json=body)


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
def test_team_reads_show_custom_roles_invites_and_queue(demo):
    team = demo("GET", ORG + "/team", "olivia")
    members = {m["name"]: m for m in team["members"]}
    neha = members["Neha Joshi"]
    assert (neha["status"], neha["role"], neha["branch"]) == ("suspended", "Marketing Employee", "Mumbai")
    kiran = next(i for i in team["invites"] if i["email"] == "kiran@lumen.example")
    assert (kiran["role"], kiran["branch"], kiran["status"], kiran["invited_by_name"]) == (
        "Marketing Employee", "Delhi", "pending", "Bela Brandmanager")
    social = next(r for r in team["custom_roles"] if r["name"] == "Social Lead")
    assert social["permissions"] and "rank" not in social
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

    # Assigning a custom role does not add Viewer underneath it.
    set_role(demo, "olivia", member("viewer"), ROLE_IDS["Social Lead"])
    me = demo("GET", ORG + "/membership", "viewer")
    assert me["role"] == "Social Lead"
    assert live_roles(demo, member("viewer")) == [("Social Lead", None)]
    sana = next(m for m in demo("GET", ORG + "/team", "olivia")["members"] if m["name"] == "Sana Khan")
    assert sana["custom_roles"] == [{"id": str(ROLE_IDS["Social Lead"]), "name": "Social Lead"}]

    # A role with team view but no member management sees the team, not the invites.
    reader = create_role(demo, "olivia", name="Team Reader",
                         permissions=[{"key": "org.team.members.view", "scope": "organization"}])
    set_role(demo, "olivia", member("viewer"), reader["id"])
    view = demo("GET", ORG + "/team", "viewer")
    assert view["invites"] == [] and "Olivia Owner" in {m["name"] for m in view["members"]}
    assert {r["name"] for r in view["custom_roles"]} >= {"Social Lead", "Team Reader"}
    demo("GET", ORG + "/team", "riya", 404)


# ---------------------------------------------------------------- role builder
def test_role_crud_preview_templates_history_and_archive(demo):
    templates = demo("GET", "/role-templates?kind=brand", "olivia")["templates"]
    assert {t["key"] for t in templates} >= {"administrator", "brand-manager", "chat-only", "finance", "legal"}
    assert all(t["key"] != "password-admin" for t in templates)
    assert all(t["permissions"] for t in templates)

    body = {"name": "Mumbai Chat Only", "description": "Text only", "branch_id": MUMBAI,
            "permissions": [{"key": "org.inbox.messages.send_text", "scope": "own"}]}
    preview = demo("POST", ORG + "/roles/preview", "olivia", json={"permissions": body["permissions"]})
    assert preview["can_save"] and preview["summary"].startswith("Can ")
    assert {p["key"] for p in preview["permissions"]} >= {
        "org.inbox.messages.send_text", "org.inbox.messages.read", "org.inbox.threads.view"}
    role = create_role(demo, "olivia", **body)
    assert role["name"] == "Mumbai Chat Only" and role["member_count"] == 0
    assert {p["key"] for p in role["permissions"]} >= {"org.inbox.messages.read", "org.inbox.threads.view"}
    assert all(p["scope"] in ("own", "branch") for p in role["permissions"])

    detail = demo("GET", ORG + f"/roles/{role['id']}", "olivia")
    assert detail["history"][0]["action"] == "role.created"
    renamed = demo("PATCH", ORG + f"/roles/{role['id']}", "olivia", json={
        "name": "Mumbai Text Only",
        "permissions": [{"key": "org.inbox.threads.view", "scope": "own"},
                        {"key": "org.inbox.messages.read", "scope": "own"}],
        "step_up_event_id": step_up(demo, "olivia", "role_change", "organization", sid("org"))})
    assert renamed["name"] == "Mumbai Text Only"
    assert renamed["history"][0]["action"] == "role.updated"

    # Archive revokes assignments and removes the role from the active list.
    set_role(demo, "olivia", member("riya"), role["id"], MUMBAI)
    assert role["id"] in {r["id"] for r in demo("GET", ORG + "/roles", "olivia")["roles"]}
    archived = demo("DELETE", ORG + f"/roles/{role['id']}",
                    "olivia", params={"step_up_event_id": step_up(demo, "olivia", "role_change", "organization", sid("org"))})
    assert archived["archived"] is True
    assert role["id"] not in {r["id"] for r in demo("GET", ORG + "/roles", "olivia")["roles"]}
    assert live_roles(demo, member("riya")) == []


def test_role_creation_enforces_the_subset_rule(demo):
    body = {"name": "Nope", "permissions": [{"key": "org.owner.company.close", "scope": "organization"}]}
    # Owner-only permissions are never grantable, even by the owner.
    create_role(demo, "olivia", 409, **body)
    create_role(demo, "riya", 404, name="X", permissions=[{"key": "org.inbox.messages.send_text", "scope": "own"}])
    # A caller can only grant what they hold.
    body = {"name": "Finance Copy", "permissions": [{"key": "org.payments.release.execute", "scope": "organization"}]}
    create_role(demo, "bela", 409, **body)
    # Duplicate names are case-insensitive.
    body = {"name": "social lead", "permissions": [{"key": "org.inbox.threads.view", "scope": "own"}]}
    assert create_role(demo, "olivia", 409, **body)["detail"] == "A role with this name already exists."


def test_assignment_supports_several_roles_branch_and_end_date(demo):
    future = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    result = set_roles(demo, "olivia", member("aman"), [
        {"role_id": ROLE_IDS["Marketing Employee"], "branch_id": DELHI},
        {"role_id": ROLE_IDS["Viewer"], "branch_id": DELHI, "valid_until": future},
    ])
    assert {r["role"] for r in result["assignments"]} == {"Marketing Employee", "Viewer"}
    assert live_roles(demo, member("aman")) == [
        ("Marketing Employee", sid("branch:del")), ("Viewer", sid("branch:del"))]
    effective = demo("GET", ORG + f"/members/{member('aman')}/effective", "olivia")
    assert effective["member_id"] == str(member("aman")) and len(effective["roles"]) == 2
    assert any(p["key"] == "org.inbox.threads.view" for p in effective["permissions"])

    # Self-service role changes are refused, and an end date in the past is invalid.
    assert set_role(demo, "olivia", member("olivia"), ROLE_IDS["Viewer"], expected=409)["detail"] == (
        "Ask another administrator to change your own roles.")
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    set_roles(demo, "olivia", member("aman"), [
        {"role_id": ROLE_IDS["Viewer"], "valid_until": past}], 422)

    # A role with a permission the assigner lacks cannot be assigned.
    owner_only = create_role(demo, "olivia", name="Agency Relations",
                             permissions=[{"key": "org.agencies.requests.decide", "scope": "organization"}])
    assert set_role(demo, "bela", member("viewer"), owner_only["id"], expected=409)


def test_who_has_permission_and_effective_view(demo):
    result = demo("GET", ORG + "/permissions/org.inbox.messages.send_document/holders", "olivia")
    assert result["key"] == "org.inbox.messages.send_document"
    assert any(r["name"] == "Brand Manager" for r in result["roles"])
    assert any(m["name"] == "Olivia Owner" for m in result["members"])
    # The owner has every permission without a role; a member with no role has none.
    olivia = demo("GET", ORG + f"/members/{member('olivia')}/effective", "olivia")
    assert olivia["owner"] is True and len(olivia["permissions"]) > 100
    demo("GET", ORG + f"/members/{member('bela')}/effective", "riya", 404)


# ---------------------------------------------------------------- invites
def test_member_invites_use_custom_roles_and_subset_rule(demo):
    body = {"email": "new.person@lumen.example", "role_id": str(ROLE_IDS["Marketing Employee"]), "branch_id": MUMBAI}
    invite(demo, "riya", 404, **body)
    assert invite(demo, "olivia", 403, proof=False, **body)["detail"] == PROOF
    # A Branch Manager cannot invite into another branch.
    invite(demo, "branch-manager", 404, email="far@lumen.example",
           role_id=str(ROLE_IDS["Marketing Employee"]), branch_id=DELHI)
    invite(demo, "olivia", 404, email="mk@lumen.example", role_id=str(ROLE_IDS["Marketing Employee"]),
           branch_id=str(sid("branch:nowhere")))
    assert invite(demo, "olivia", 409, email="Riya@Lumen.example",
                  role_id=str(ROLE_IDS["Viewer"]))["detail"] == "This person is already a member."
    made = invite(demo, "branch-manager", **body)
    assert (made["email"], made["role"], made["branch"], made["status"], made["invited_by_name"]) == (
        "new.person@lumen.example", "Marketing Employee", "Mumbai", "pending", "Meera Iyer")
    assert not any("token" in key for key in made)
    stored = sql(demo, "SELECT length(token_hash),expires_at-created_at,status::text FROM org_member_invites WHERE id=%s",
                 made["id"])
    assert stored == [(32, timedelta(days=7), "pending")]
    assert made["id"] in {i["id"] for i in demo("GET", ORG + "/team", "branch-manager")["invites"]}
    demo("POST", ORG + "/team/invites", "olivia", 422, json={**body, "email": "not-an-email"})


# ---------------------------------------------------------------- offboarding
def test_offboarding_suspends_queues_work_and_ends_access(demo):
    riya, aman = member("riya"), member("aman")
    assert offboard(demo, "olivia", member("olivia"), 409)["detail"] == "You cannot offboard yourself."
    assert offboard(demo, "bela", member("olivia"), 409)["detail"] == (
        "Owners cannot be offboarded here. Transfer ownership or close the company first.")
    assert offboard(demo, "olivia", member("neha"), 409)["detail"] == "This member is already offboarded."
    offboard(demo, "riya", aman, 404)
    offboard(demo, "branch-manager", aman, 404)
    offboard(demo, "branch-manager", member("viewer"), 404)
    assert offboard(demo, "branch-manager", riya, 403, proof=False)["detail"] == PROOF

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
    assert (result["member"]["status"], result["member"]["role"], result["member"]["name"]) == (
        "suspended", "Marketing Employee", "Riya Mumbai")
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