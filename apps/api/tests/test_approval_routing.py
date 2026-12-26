"""The stored approval policy decides whether a publish needs approval."""
import pytest

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401
from tests.test_workspace import ORG, execute, request

BRIEF = sid("brief:monsoon")  # budget 50000 is above the drafter's cap of 30000


@pytest.mark.parametrize("threshold,status", [(None, "pending_approval"), (60000, "open"), (40000, "pending_approval")])
def test_brief_publish_follows_the_policy_threshold(auth, threshold, status):
    if threshold is not None:
        execute(auth, """INSERT INTO org_approval_policies(org_id,approval_type,enabled,threshold_amount)
                         VALUES (%s,'brief_publish',true,%s)""", (sid("org"), threshold))
    brief = request(auth, "POST", ORG + f"/briefs/{BRIEF}/publish", "aman")
    assert brief["status"] == status, brief
    pending = execute(auth, "SELECT count(*) FROM approval_requests WHERE subject_id=%s AND status='pending'", (BRIEF,))
    assert pending[0][0] == (0 if status == "open" else 1)
