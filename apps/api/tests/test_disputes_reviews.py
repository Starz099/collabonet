"""Disputes and two-way reviews (contract section A), run against the full demo seed with demo sign-in."""
from decimal import Decimal

import psycopg

from db.seed import sid
from modules.workspace.disputes import recommend
from tests.test_demo_workspace import ORG, demo, sql, step_up  # noqa: F401 - demo fixture and helpers

TARA, ROHAN, ISHA, ZOYA = (sid(f"deal:dispute:{key}") for key in ("tara", "rohan", "isha", "zoya"))
SUMMER = sid("deal:summer")
NOT_ELIGIBLE = "Disputes open only after the included revision rounds are used or a deadline is missed."


def execute(demo, query, *params):
    with psycopg.connect(demo.url) as conn:
        conn.execute(query, params)


def room(demo, deal, who):
    return demo("GET", f"/deals/{deal}/workspace", who)


def detail(response):
    return response["detail"]


def raise_dispute(demo, deal, who, expected=201, *, proof=True, statement="The agreed terms were not met."):
    body = {"statement": statement}
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "dispute_action", "deal", deal)
    return demo("POST", f"/deals/{deal}/disputes", who, expected, json=body)


def answer(demo, deal, dispute, who, decision, expected=201, *, proof=True):
    body = {"decision": decision}
    if proof:
        body["step_up_event_id"] = step_up(demo, who, "dispute_action", "dispute", dispute)
    return demo("POST", f"/deals/{deal}/disputes/{dispute}/responses", who, expected, json=body)


def money_rows(demo, deal):
    return {
        "ledger": [(kind, float(amount)) for kind, amount in sql(
            demo, "SELECT entry_type::text,amount FROM payment_ledger WHERE deal_id=%s ORDER BY id", deal)],
        "holds": [row[0] for row in sql(demo, "SELECT status::text FROM payment_holds WHERE deal_id=%s", deal)],
        "deal": sql(demo, "SELECT status::text,funding_status::text FROM deals WHERE id=%s", deal)[0],
        "releases": [(float(amount), status) for amount, status in sql(demo, """
            SELECT amount,status::text FROM payment_releases WHERE deal_id=%s AND release_kind='dispute_resolution'
            """, deal)],
        "refunds": [(float(amount), status) for amount, status in sql(demo, """
            SELECT amount,status::text FROM payment_refunds WHERE deal_id=%s AND reason='dispute_resolved'
            AND dispute_id IS NOT NULL""", deal)],
    }


# ---------------------------------------------------------------- read models
def test_workspace_reads_the_seeded_disputes_and_reviews(demo):
    isha = room(demo, ISHA, "riya")
    assert isha["dispute"] is None and isha["status"] == "completed"
    reviews = isha["reviews"]
    assert reviews["revealed"] is True and reviews["closes_at"]
    assert reviews["brand"]["rating"] == 5 and reviews["brand"]["by"] == "Lumen Beverages, Mumbai"
    assert reviews["creator"]["rating"] == 4 and reviews["creator"]["by"] == "Isha Nair"
    assert reviews["creator"]["body"].startswith("Clear brief") and reviews["creator"]["submitted"] is True
    assert room(demo, ISHA, "isha")["reviews"] == reviews

    zoya_brand, zoya_creator = room(demo, ZOYA, "riya")["reviews"], room(demo, ZOYA, "zoya")["reviews"]
    assert zoya_brand["revealed"] is False and zoya_brand["closes_at"]
    assert zoya_brand["brand"] is None and zoya_brand["creator"] == {"submitted": True}
    assert zoya_creator["brand"] is None and zoya_creator["creator"]["rating"] == 5
    assert zoya_creator["creator"]["by"] == "Zoya Mehta"

    tara = room(demo, TARA, "aman")
    assert tara["status"] == "disputed" and tara["funding_status"] == "frozen"
    assert [h["status"] for h in tara["holds"]] == ["frozen"]
    dispute = tara["dispute"]
    assert dispute["status"] == "evidence_open" and dispute["reason"] == "deadline_missed"
    assert dispute["raised_by_party"] == "brand" and dispute["requested_by_name"] == "Aman Delhi"
    assert dispute["deliverable_id"] == tara["deliverables"][0]["id"] and float(dispute["amount_in_dispute"]) == 24000
    assert dispute["summary"].startswith("The food walk video was due") and dispute["approval_request_id"] is None
    assert dispute["confirmed_at"] and dispute["evidence_closes_at"] and dispute["can_view_details"] is True
    assert [(e["party"], e["submitted_by_name"], e["kind"], e["via_manager"]) for e in dispute["evidence"]] == [
        ("brand", "Aman Delhi", "statement", False), ("creator", "Tara Bose", "statement", False)]
    assert set(dispute["evidence"][0]) == {"id", "party", "kind", "statement", "url", "submitted_by_name",
                                           "via_manager", "created_at"}
    assert dispute["assessment"] is None and dispute["resolution"] is None
    assert dispute["responses"] == {"brand": None, "creator": None}
    assert tara["reviews"] == {"revealed": False, "closes_at": None, "brand": None, "creator": None}
    assert room(demo, TARA, "tara")["dispute"] == dispute
    assert room(demo, TARA, "olivia")["dispute"]["id"] == dispute["id"]
    demo("GET", f"/deals/{TARA}/workspace", "riya", 404)

    rohan = room(demo, ROHAN, "riya")
    assert rohan["dispute"] is None and rohan["status"] == "active" and rohan["funding_status"] == "partially_released"
    reel = rohan["deliverables"][0]
    assert (reel["status"], reel["revisions_used"], reel["rounds_included"]) == ("changes_requested", 1, 1)

    queue = demo("GET", ORG + "/approvals", "olivia")["approvals"]
    request = next(a for a in queue if a["subject_type"] == "dispute")
    assert request["type"] == "other" and request["subject_title"] == "Old Delhi Food Walk: Tara"
    assert request["deal_id"] == str(TARA) and request["status"] == "approved" and request["can_decide"] is False
    assert request["decided_by_name"] == "Bela Brandmanager" and float(request["amount"]) == 24000
    assert demo("GET", ORG + "/approvals", "fiona")["approvals"] == []


def test_creator_raises_directly_and_managers_follow_their_toggles(demo):
    execute(demo, "UPDATE deliverables SET due_at=now()-interval '1 day' WHERE deal_id=%s AND position=2", SUMMER)
    refused = raise_dispute(demo, SUMMER, "max", 403)
    assert detail(refused) == "Only the creator raises a dispute. A manager can prepare evidence."
    assert detail(raise_dispute(demo, SUMMER, "cara", 403, proof=False)) == "A fresh verification for this action is required"
    raised = raise_dispute(demo, SUMMER, "cara", statement="The story set deadline passed and the brand went quiet.")
    assert raised["status"] == "evidence_open" and raised["raised_by_party"] == "creator"
    assert raised["reason"] == "deadline_missed" and float(raised["amount_in_dispute"]) == 4000  # 10,000 less 6,000 approved
    assert raised["summary"].startswith("The story set deadline") and len(raised["evidence"]) == 1
    assert money_rows(demo, SUMMER)["deal"] == ("disputed", "frozen")
    assert money_rows(demo, SUMMER)["holds"] == ["frozen"]

    path = f"/deals/{SUMMER}/disputes/{raised['id']}"
    by_manager = demo("POST", path + "/evidence", "max", 201, json={"statement": "Draft frames are attached in chat."})
    assert by_manager["can_view_details"] is False and by_manager["summary"] is None
    assert by_manager["evidence"] == [] and by_manager["assessment"] is None
    demo("POST", path + "/evidence", "scheduler", 404, json={"statement": "Scheduler cannot prepare evidence."})
    hidden = room(demo, SUMMER, "scheduler")["dispute"]
    assert hidden["status"] == "evidence_open" and hidden["can_view_details"] is False
    assert hidden["summary"] is None and hidden["evidence"] == []

    execute(demo, """
        INSERT INTO creator_manager_overrides(creator_id,manager_id,permission_id,effect)
        SELECT %s,%s,id,'allow' FROM permissions WHERE key='creator.disputes.view_details'
        """, sid("creator:cara"), sid("manager:cara:negotiator"))
    shown = room(demo, SUMMER, "negotiator")["dispute"]
    assert shown["can_view_details"] is True
    assert [(e["submitted_by_name"], e["via_manager"]) for e in shown["evidence"]] == [
        ("Cara Sharma", False), ("Max Manager", True)]
    assert len(room(demo, SUMMER, "riya")["dispute"]["evidence"]) == 2

    execute(demo, "UPDATE disputes SET evidence_opens_at=now()-interval '4 days',evidence_closes_at=now()-interval '1 hour' "
                  "WHERE id=%s", raised["id"])
    closed = demo("POST", path + "/evidence", "cara", 409, json={"statement": "Too late."})
    assert detail(closed) == "The evidence window is closed."
    assessed = demo("POST", path + "/close-evidence", "cara")
    assert assessed["status"] == "awaiting_responses"
    assert assessed["assessment"]["recommended_outcome"] == "creator_favor"


def test_brand_raise_needs_authority_proof_and_grounds(demo):
    for who in ("viewer", "fiona", "aman", "dev"):
        raise_dispute(demo, ROHAN, who, 404)
    assert detail(raise_dispute(demo, ROHAN, "olivia", 403, proof=False)) == "A fresh verification for this action is required"
    assert detail(raise_dispute(demo, ZOYA, "olivia", 409)) == "A dispute can be raised on an active deal."
    assert detail(raise_dispute(demo, SUMMER, "olivia", 409)) == NOT_ELIGIBLE
    used = step_up(demo, "bela", "dispute_action", "deal", SUMMER)
    demo("POST", f"/deals/{ROHAN}/disputes", "bela", 403, json={"statement": "Wrong deal", "step_up_event_id": used})

    raised = raise_dispute(demo, ROHAN, "bela", statement="The reel still misses the five second rule.")
    assert raised["status"] == "evidence_open" and raised["reason"] == "revision_rounds_exhausted"
    assert float(raised["amount_in_dispute"]) == 12000  # the 4,000 story milestone was already paid
    reel = room(demo, ROHAN, "riya")["deliverables"][0]
    assert raised["deliverable_id"] == reel["id"] and reel["status"] == "disputed"
    assert money_rows(demo, ROHAN)["deal"] == ("disputed", "frozen")
    assert money_rows(demo, ROHAN)["holds"] == ["frozen"]
    assert detail(raise_dispute(demo, ROHAN, "olivia", 409)) == "A dispute can be raised on an active deal."
    raise_dispute(demo, ROHAN, "rohan", 409)
    actions = [row[0] for row in sql(demo, "SELECT action FROM audit_log WHERE deal_id=%s ORDER BY id", ROHAN)]
    assert actions[-1] == "dispute.raised"


def test_marketing_request_is_confirmed_in_the_approvals_queue_then_split_by_the_panel(demo):
    requested = raise_dispute(demo, ROHAN, "riya", proof=False, statement="The reel opening ignores the brief.")
    assert requested["status"] == "pending_confirmation" and requested["approval_request_id"]
    assert requested["amount_in_dispute"] is None and requested["confirmed_at"] is None
    assert requested["summary"] == "The reel opening ignores the brief." and requested["evidence"] == []
    assert room(demo, ROHAN, "rohan")["status"] == "active"
    assert detail(raise_dispute(demo, ROHAN, "olivia", 409)) == "This deal already has an open dispute."

    def queued(who):
        return next((a for a in demo("GET", ORG + "/approvals", who)["approvals"]
                     if a["id"] == requested["approval_request_id"]), None)
    olivia = queued("olivia")
    assert olivia["type"] == "other" and olivia["subject_type"] == "dispute" and olivia["can_decide"] is True
    assert olivia["subject_title"] == "Morning Workout Hydration: Rohan" and olivia["deal_id"] == str(ROHAN)
    assert float(olivia["amount"]) == 12000 and olivia["required_permission"] == "org.disputes.dispute.raise"
    assert queued("bela")["can_decide"] is True and queued("branch-manager")["can_decide"] is False
    assert queued("fiona") is None
    demo("GET", ORG + "/approvals", "riya", 404)

    decision = ORG + f"/approvals/{requested['approval_request_id']}/decision"
    demo("POST", decision, "branch-manager", 404, json={"decision": "approved"})
    demo("POST", decision, "olivia", 403, json={"decision": "approved"})
    approved = demo("POST", decision, "olivia", json={
        "decision": "approved", "step_up_event_id": step_up(demo, "olivia", "dispute_action", "deal", ROHAN)})
    assert approved["status"] == "approved" and approved["decided_by_name"] == "Olivia Owner"
    demo("POST", decision, "bela", 409, json={"decision": "approved"})

    dispute = room(demo, ROHAN, "rohan")["dispute"]
    assert dispute["status"] == "evidence_open" and dispute["approval_request_id"] is None
    assert float(dispute["amount_in_dispute"]) == 12000 and dispute["confirmed_at"]
    assert [(e["party"], e["submitted_by_name"], e["statement"]) for e in dispute["evidence"]] == [
        ("brand", "Riya Mumbai", "The reel opening ignores the brief.")]
    assert money_rows(demo, ROHAN)["deal"] == ("disputed", "frozen")

    # No creator evidence: scores 80 to 66, a low-confidence split that goes straight to the panel.
    assessed = demo("POST", f"/deals/{ROHAN}/disputes/{dispute['id']}/close-evidence", "riya")
    assessment = assessed["assessment"]
    assert assessed["status"] == "panel_review" and assessment["recommended_outcome"] == "split"
    assert float(assessment["creator_score"]) == 80 and float(assessment["brand_score"]) == 66
    assert float(assessment["recommended_creator_share"]) == 64 and float(assessment["confidence"]) == 0.55
    assert assessment["auto_eligible"] is False
    decided = demo("POST", f"/demo/disputes/{dispute['id']}/panel-decision", "rohan")
    resolution = decided["resolution"]
    assert decided["status"] == "resolved" and resolution["decided_via"] == "panel"
    assert float(resolution["creator_amount"]) == 7680 and float(resolution["brand_refund_amount"]) == 4320
    money = money_rows(demo, ROHAN)
    assert money["deal"] == ("completed", "released") and money["holds"] == ["released"]
    assert money["releases"] == [(7680, "paid")] and money["refunds"] == [(4320, "refunded")]
    assert money["ledger"] == [("hold_authorized", 16000), ("release", 4000), ("release", 7680), ("refund", 4320)]


def test_rejected_request_cancels_and_branch_manager_requests_with_proof(demo):
    raise_dispute(demo, ROHAN, "branch-manager", 403, proof=False)
    requested = raise_dispute(demo, ROHAN, "branch-manager")
    assert requested["status"] == "pending_confirmation" and requested["requested_by_name"] == "Meera Iyer"
    decision = ORG + f"/approvals/{requested['approval_request_id']}/decision"
    assert demo("POST", decision, "bela", json={"decision": "rejected", "note": "Talk to Rohan first"})["status"] == "rejected"
    assert sql(demo, "SELECT status::text,cancelled_at IS NOT NULL FROM disputes WHERE id=%s",
               requested["id"]) == [("cancelled", True)]
    after = room(demo, ROHAN, "riya")
    assert after["dispute"] is None and after["status"] == "active"
    again = raise_dispute(demo, ROHAN, "riya", proof=False)
    assert again["status"] == "pending_confirmation" and again["id"] != requested["id"]


def test_evidence_and_the_mediator_on_the_seeded_tara_case(demo):
    dispute = room(demo, TARA, "tara")["dispute"]["id"]
    path = f"/deals/{TARA}/disputes/{dispute}"
    added = demo("POST", path + "/evidence", "aman", 201, json={"statement": "The launch post went out without it."})
    assert [e["party"] for e in added["evidence"]] == ["brand", "creator", "brand"]
    assert demo("POST", path + "/evidence", "tara", 201, json={"statement": "Footage is ready."})["evidence"][-1][
        "submitted_by_name"] == "Tara Bose"
    for who in ("riya", "viewer", "cara"):
        demo("POST", path + "/evidence", who, 404, json={"statement": "Not my deal."})
    demo("POST", f"/deals/{ROHAN}/disputes/{dispute}/evidence", "riya", 404, json={"statement": "Wrong deal."})

    assessed = demo("POST", path + "/close-evidence", "tara")
    assessment = assessed["assessment"]
    assert assessed["status"] == "awaiting_responses"
    assert (float(assessment["creator_score"]), float(assessment["brand_score"])) == (40, 76)
    assert assessment["recommended_outcome"] == "brand_favor" and float(assessment["recommended_creator_share"]) == 0
    assert float(assessment["confidence"]) == 0.85 and assessment["auto_eligible"] is True
    assert assessment["rationale"] == "No submission was made by the deadline. The held amount returns to the brand."
    inputs = sql(demo, "SELECT model,inputs,run_no FROM dispute_ai_assessments WHERE dispute_id=%s", dispute)[0]
    assert inputs[0] == "collabonet-rules-mediator-v1" and inputs[2] == 1
    assert inputs[1] == {"subs": 0, "overdue_no_sub": True, "exhausted": False, "creator_msgs": 2, "brand_msgs": 3,
                         "creator_ev": 2, "brand_ev": 2}
    assert detail(demo("POST", path + "/evidence", "tara", 409, json={"statement": "Late."})) == "The evidence window is closed."
    assert detail(demo("POST", path + "/close-evidence", "aman", 409)) == "The evidence window is closed."


def test_both_sides_accept_and_the_hold_is_refunded(demo):
    dispute = room(demo, TARA, "aman")["dispute"]["id"]
    demo("POST", f"/deals/{TARA}/disputes/{dispute}/close-evidence", "aman")
    answer(demo, TARA, dispute, "aman", "accept", 404)  # Marketing cannot decide the outcome
    assert detail(answer(demo, TARA, dispute, "bela", "accept", 403, proof=False)) == "A fresh verification for this action is required"
    first = answer(demo, TARA, dispute, "bela", "accept")
    assert first["status"] == "awaiting_responses" and first["responses"] == {"brand": "accept", "creator": None}
    assert detail(answer(demo, TARA, dispute, "olivia", "accept", 409)) == "Your side already answered."
    answer(demo, TARA, dispute, "tara", "accept", 403, proof=False)
    done = answer(demo, TARA, dispute, "tara", "accept")
    assert done["status"] == "resolved" and done["resolved_at"]
    assert done["responses"] == {"brand": "accept", "creator": "accept"}
    resolution = done["resolution"]
    assert (resolution["outcome"], resolution["decided_via"]) == ("brand_favor", "both_accepted_ai")
    assert float(resolution["creator_amount"]) == 0 and float(resolution["brand_refund_amount"]) == 24000
    money = money_rows(demo, TARA)
    assert money["deal"] == ("completed", "refunded") and money["holds"] == ["refunded"]
    assert money["releases"] == [] and money["refunds"] == [(24000, "refunded")]
    assert money["ledger"] == [("hold_authorized", 24000), ("refund", 24000)]
    assert sql(demo, "SELECT status::text FROM milestones WHERE deal_id=%s", TARA) == [("refunded",)]
    assert detail(answer(demo, TARA, dispute, "tara", "accept", 409)) == "There is no recommendation to answer."
    assert room(demo, TARA, "tara")["status"] == "completed"
    actions = [row[0] for row in sql(demo, "SELECT action FROM audit_log WHERE deal_id=%s ORDER BY id", TARA)]
    assert actions[-4:] == ["dispute.ai_assessed", "dispute.responded", "dispute.responded", "dispute.resolved"]


def test_branch_limit_reject_to_panel_and_demo_panel_decision(demo, monkeypatch):
    raised = raise_dispute(demo, ROHAN, "rohan", statement="I delivered against the agreed format.")
    dispute = raised["id"]
    assessed = demo("POST", f"/deals/{ROHAN}/disputes/{dispute}/close-evidence", "rohan")
    assert assessed["status"] == "awaiting_responses"
    assert assessed["assessment"]["recommended_outcome"] == "creator_favor"
    assert float(assessed["assessment"]["recommended_creator_share"]) == 100

    execute(demo, "UPDATE org_member_authority SET approval_limit=10000 WHERE member_id=%s", sid("member:branch-manager"))
    over = answer(demo, ROHAN, dispute, "branch-manager", "accept", 409)
    assert detail(over) == "This amount is above your approval limit. Someone with approval authority must answer."
    execute(demo, "UPDATE org_member_authority SET approval_limit=30000 WHERE member_id=%s", sid("member:branch-manager"))
    assert answer(demo, ROHAN, dispute, "branch-manager", "accept")["responses"]["brand"] == "accept"
    rejected = answer(demo, ROHAN, dispute, "rohan", "reject")
    assert rejected["status"] == "panel_review" and rejected["responses"]["creator"] == "reject"
    answer(demo, ROHAN, dispute, "olivia", "accept", 409)

    path = f"/api/v1/demo/disputes/{dispute}/panel-decision"
    token = demo.http.post("/api/v1/demo/session", json={"key": "riya"}).json()["token"]
    monkeypatch.setenv("DEMO_AUTH", "false")
    assert demo.http.post(path, headers={"Authorization": "Bearer " + token}).status_code == 404
    monkeypatch.setenv("DEMO_AUTH", "true")
    demo("POST", f"/demo/disputes/{dispute}", "riya", 404)
    demo("POST", f"/demo/disputes/{dispute}/panel-decision", "dev", 404)
    demo("POST", f"/demo/disputes/{TARA}/panel-decision", "riya", 404)
    decided = demo("POST", f"/demo/disputes/{dispute}/panel-decision", "riya")
    assert decided["status"] == "resolved" and decided["resolution"]["decided_via"] == "panel"
    assert float(decided["resolution"]["creator_amount"]) == 12000
    assert float(decided["resolution"]["brand_refund_amount"]) == 0
    money = money_rows(demo, ROHAN)
    assert money["deal"] == ("completed", "released") and money["holds"] == ["released"]
    assert money["releases"] == [(12000, "paid")] and money["refunds"] == []
    reel = sql(demo, "SELECT status::text,approved_at IS NOT NULL,approved_by_member_id FROM deliverables "
                     "WHERE deal_id=%s AND position=1", ROHAN)
    assert reel == [("approved", True, None)]
    panel = sql(demo, "SELECT u.full_name,p.vote::text,p.creator_share FROM dispute_panel_members p "
                      "JOIN users u ON u.id=p.staff_user_id WHERE p.dispute_id=%s", dispute)
    assert panel == [("Priya Panel", "creator_favor", Decimal("100.00"))]
    demo("POST", f"/demo/disputes/{dispute}/panel-decision", "riya", 409)


# ---------------------------------------------------------------- reviews
def test_reviews_stay_blind_until_both_sides_submit(demo):
    body = {"rating": 4, "body": "Fast replies and a clear brief."}
    assert detail(demo("POST", f"/deals/{ROHAN}/reviews", "riya", 409, json=body)) == "Reviews open when the deal ends."
    for who in ("aman", "viewer", "fiona", "dev"):
        demo("POST", f"/deals/{ZOYA}/reviews", who, 404, json=body)
    zoya_proof = step_up(demo, "zoya", "review_submit", "deal", ZOYA)
    duplicate = demo("POST", f"/deals/{ZOYA}/reviews", "zoya", 409, json={**body, "step_up_event_id": zoya_proof})
    assert detail(duplicate) == "Your side already submitted a review."
    demo("POST", f"/deals/{ZOYA}/reviews", "riya", 422, json={**body, "rating": 6})

    # Marketing writes the brand review only as the deal owner, not as the backup owner.
    execute(demo, "UPDATE deals SET owner_member_id=%s,backup_owner_member_id=%s WHERE id=%s",
            sid("member:branch-manager"), sid("member:riya"), ZOYA)
    demo("POST", f"/deals/{ZOYA}/reviews", "riya", 404, json=body)
    execute(demo, "UPDATE deals SET owner_member_id=%s,backup_owner_member_id=NULL WHERE id=%s", sid("member:riya"), ZOYA)
    revealed = demo("POST", f"/deals/{ZOYA}/reviews", "riya", 201, json=body)
    assert revealed["revealed"] is True
    assert revealed["brand"] == {"submitted": True, "rating": 4, "body": body["body"], "by": "Lumen Beverages, Mumbai",
                                 "submitted_at": revealed["brand"]["submitted_at"]}
    assert revealed["creator"]["by"] == "Zoya Mehta" and "Riya" not in revealed["brand"]["by"]
    assert room(demo, ZOYA, "zoya")["reviews"] == revealed
    demo("POST", f"/deals/{ZOYA}/reviews", "riya", 409, json=body)
    demo("POST", f"/deals/{ISHA}/reviews", "olivia", 409, json=body)
    author = sql(demo, "SELECT author_member_id FROM reviews WHERE cycle_id=(SELECT id FROM review_cycles WHERE deal_id=%s) "
                       "AND direction='brand_to_creator'", ZOYA)
    assert author == [(sid("member:riya"),)]
    assert sql(demo, "SELECT action FROM audit_log WHERE deal_id=%s ORDER BY id DESC LIMIT 1", ZOYA) == [("review.submitted",)]


def test_creator_review_needs_step_up_after_a_dispute_resolves(demo):
    execute(demo, "UPDATE deliverables SET due_at=now()-interval '1 day' WHERE deal_id=%s AND position=2", SUMMER)
    dispute = raise_dispute(demo, SUMMER, "cara")["id"]
    assessed = demo("POST", f"/deals/{SUMMER}/disputes/{dispute}/close-evidence", "riya")
    assert assessed["status"] == "awaiting_responses"
    answer(demo, SUMMER, dispute, "olivia", "accept")
    done = answer(demo, SUMMER, dispute, "cara", "accept")
    assert done["status"] == "resolved" and float(done["resolution"]["creator_amount"]) == 4000
    assert money_rows(demo, SUMMER)["deal"] == ("completed", "released")

    body = {"rating": 5, "body": "Clear brief and fair outcome."}
    assert detail(demo("POST", f"/deals/{SUMMER}/reviews", "max", 403, json=body)) == "Only the creator submits the review."
    demo("POST", f"/deals/{SUMMER}/reviews", "cara", 403, json=body)
    proof = step_up(demo, "cara", "review_submit", "deal", SUMMER)
    mine = demo("POST", f"/deals/{SUMMER}/reviews", "cara", 201, json={**body, "step_up_event_id": proof})
    assert mine["revealed"] is False and mine["brand"] is None and mine["creator"]["by"] == "Cara Sharma"
    assert room(demo, SUMMER, "riya")["reviews"]["creator"] == {"submitted": True}
    both = demo("POST", f"/deals/{SUMMER}/reviews", "riya", 201, json={"rating": 4, "body": "Good work."})
    assert both["revealed"] is True and both["creator"]["rating"] == 5 and both["brand"]["rating"] == 4
    assert room(demo, SUMMER, "max")["reviews"]["brand"]["by"] == "Lumen Beverages, Mumbai"


# ---------------------------------------------------------------- mediator rules
def test_mediator_rules_match_the_web_port():
    base = {"subs": 1, "overdue_no_sub": False, "exhausted": False, "creator_msgs": 2, "brand_msgs": 2,
            "creator_ev": 1, "brand_ev": 1}
    split = recommend(base, Decimal(1000))
    assert (split["creator_score"], split["brand_score"]) == (90, 62)
    assert split["recommended_outcome"] == "creator_favor" and split["auto_eligible"] is True
    close = recommend({**base, "creator_msgs": 0, "creator_ev": 0, "brand_msgs": 0}, Decimal(1000))
    assert (close["creator_score"], close["brand_score"]) == (72, 54)
    assert close["recommended_outcome"] == "creator_favor"
    even = recommend({**base, "creator_msgs": 0, "creator_ev": 0}, Decimal(1000))
    assert (even["recommended_outcome"], even["recommended_creator_share"]) == ("split", 60)
    assert even["confidence"] == Decimal("0.550") and even["auto_eligible"] is False
    big = recommend(base, Decimal(300000))
    assert big["confidence"] == Decimal("0.850") and big["auto_eligible"] is False
    floor = recommend({**base, "subs": 0, "creator_msgs": 0, "creator_ev": 0, "overdue_no_sub": True}, None)
    assert (floor["recommended_outcome"], floor["recommended_creator_share"], floor["creator_score"]) == ("brand_favor", 0, 22)
    lopsided = recommend({**base, "subs": 2, "exhausted": True, "creator_msgs": 0, "creator_ev": 0, "brand_ev": 1,
                          "brand_msgs": 5}, Decimal(1000))
    assert lopsided["recommended_outcome"] == "split" and lopsided["recommended_creator_share"] == 56
    assert (lopsided["creator_score"], lopsided["brand_score"]) == (72, 66)
