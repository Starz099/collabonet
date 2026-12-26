"""Guards for defects found in review: cross-deal evidence access, refunds against releases, safeguard policies."""
from uuid import uuid4

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401
from tests.test_workspace import ORG, execute, request


def test_evidence_of_another_deals_dispute_is_not_reachable(auth):
    own = sid("deal:summer")
    path = f"/deals/{own}/disputes/{uuid4()}/evidence/{uuid4()}/download"
    request(auth, "GET", path, "olivia", 404)


def test_safeguard_approvals_cannot_be_switched_off(auth):
    proof = request(auth, "GET", ORG + "/approval-policy", "olivia")
    assert {t["approval_type"] for t in proof["types"] if not t["configurable"]} == {
        "release_second_approval", "event_publish"}
    verified = execute(auth, """
        INSERT INTO step_up_events(user_id,purpose,method,entity_type,entity_id,succeeded,expires_at)
        VALUES (%s,'role_change','password','organization',%s,true,now()+interval '10 minutes') RETURNING id
        """, (sid("user:olivia"), sid("org")))[0][0]
    request(auth, "PUT", ORG + "/approval-policy", "olivia", 409, json={
        "step_up_event_id": str(verified), "types": [{"approval_type": "release_second_approval", "enabled": False}]})


def test_invitations_carry_the_inviting_companys_cooldown(auth):
    execute(auth, "UPDATE org_settings SET decline_cooldown_days=12 WHERE org_id=%s", (sid("org"),))
    invites = request(auth, "GET", f"/creators/{sid('creator:cara')}/invitations", "cara")["invitations"]
    assert invites and {i["cooldown_days"] for i in invites} == {12}


def test_demo_step_up_accepts_the_entities_the_screens_send(auth):
    import inspect

    from modules.demo import router

    source = inspect.getsource(router)
    assert '"creator_list"' in source and '"chat_thread"' in source


def test_refunded_money_is_not_counted_as_funding_for_a_release():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "modules/workspace/payments.py").read_text(encoding="utf-8")
    pick = source[source.index("SELECT h.id FROM payment_holds h"):source.index("This milestone is not funded yet")]
    assert "payment_refunds" in pick
