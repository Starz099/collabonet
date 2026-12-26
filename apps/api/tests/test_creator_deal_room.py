"""Deal room, creator side: capabilities, delegated signing cap, resolving change requests, resubmission,
Ask me first on binding actions, extension requests by a manager, earnings history and invoices."""
from datetime import timedelta

from db.seed import sid
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture
from tests.test_deal_room import SUMMER, second_item
from tests.test_workspace import confirm, execute, open_deal, request, terms

CARA, MAX = f"/creators/{sid('creator:cara')}", sid("manager:cara:max")
PROPOSE, CHANGES = "creator.contracts.version.propose", "creator.contracts.changes.request"
SIGN, SUBMIT, RESUBMIT = ("creator.contracts.signature.sign_delegated", "creator.deliverables.work.submit",
                          "creator.deliverables.work.resubmit")
EXTEND, EARNINGS, INVOICES = ("creator.deliverables.dates.request_extension", "creator.money.earnings.view",
                              "creator.money.invoices.download")


def give(auth, *keys):
    execute(auth, """
        INSERT INTO creator_role_permissions(role_id,permission_id)
        SELECT cm.role_id,p.id FROM creator_managers cm, permissions p WHERE cm.id=%s AND p.key=ANY(%s)
        ON CONFLICT DO NOTHING""", (MAX, list(keys)))


def take(auth, *keys):
    execute(auth, """
        DELETE FROM creator_role_permissions WHERE role_id=(SELECT role_id FROM creator_managers WHERE id=%s)
          AND permission_id IN (SELECT id FROM permissions WHERE key=ANY(%s))""", (MAX, list(keys)))


def sent_deal(auth, amount=1000):
    deal = open_deal(auth)
    draft = request(auth, "POST", deal + "/contracts", "riya", 201, json=terms(amount))
    sent = request(auth, "POST", deal + f"/contracts/{draft['id']}/send", "riya")
    return deal, sent


def test_creator_capabilities_follow_the_permission_catalog(auth):
    owner = request(auth, "GET", SUMMER + "/room/capabilities", "cara")
    assert owner["party"] == "creator"
    assert all(owner["can"][a] for a in ("changes_resolve", "earnings_view", "work_resubmit", "contract_counter"))
    take(auth, PROPOSE, CHANGES, EARNINGS, RESUBMIT)
    give(auth, "creator.contracts.terms.view")
    manager = request(auth, "GET", SUMMER + "/room/capabilities", "max")["can"]
    assert not any(manager[a] for a in ("changes_resolve", "contract_counter", "changes_request", "earnings_view", "work_resubmit"))
    give(auth, PROPOSE, EARNINGS)
    manager = request(auth, "GET", SUMMER + "/room/capabilities", "max")["can"]
    assert manager["changes_resolve"] and manager["contract_counter"] and manager["earnings_view"]
    request(auth, "GET", SUMMER + "/room/capabilities", "aman", 404)


def test_manager_signs_only_inside_the_cap_the_creator_set(auth):
    deal, sent = sent_deal(auth, 1000)
    path = deal + "/contracts"
    give(auth, "creator.contracts.terms.view", SIGN)
    context = deal + "/room/creator-context"
    owner = request(auth, "GET", context, "cara")
    assert owner["role"] == "creator" and owner["actions"]["accept"]["allowed"] and owner["actions"]["counter"]["allowed"]
    assert not owner["actions"]["sign"]["allowed"] and owner["delegated_signing"]["cap"] is None
    manager = request(auth, "GET", context, "max")
    assert manager["role"] == "manager" and not manager["actions"]["accept"]["allowed"]
    assert "creator accepts" in manager["actions"]["accept"]["reason"]
    request(auth, "GET", context, "aman", 404)
    confirm(auth, path, "max", sent, "accept", "creator", 404)  # a manager never accepts
    accepted = confirm(auth, path, "cara", sent, "accept", "creator")

    reason = lambda: request(auth, "GET", context, "max")["actions"]["sign"]  # noqa: E731
    assert "not turned on" in reason()["reason"]
    execute(auth, "UPDATE creator_managers SET delegated_signing_enabled=true,delegated_signing_cap=500,"
                  "delegated_signing_currency='INR' WHERE id=%s", (MAX,))
    assert "above your signing cap" in reason()["reason"]
    confirm(auth, path, "max", accepted, "sign", "creator", 403)
    execute(auth, "UPDATE creator_managers SET delegated_signing_cap=1000 WHERE id=%s", (MAX,))
    assert reason()["allowed"] and request(auth, "GET", context, "max")["delegated_signing"]["cap"] == 1000
    execute(auth, "UPDATE creator_managers SET ask_me_first=true WHERE id=%s", (MAX,))
    assert "Ask me first" in reason()["reason"]
    confirm(auth, path, "max", accepted, "sign", "creator", 404)
    execute(auth, "UPDATE creator_managers SET ask_me_first=false WHERE id=%s", (MAX,))
    confirm(auth, path, "max", accepted, "sign", "creator")
    assert execute(auth, "SELECT capacity::text,delegated_cap_amount FROM contract_signatures WHERE version_id=%s",
                   (accepted["id"],)) == [("manager_delegated", 1000)]


def test_creator_counters_and_resolves_a_change_request_on_their_own_version(auth):
    deal, first = sent_deal(auth)
    path = deal + "/contracts"
    counter = request(auth, "POST", path, "cara", 201, json={**terms(1200), "party": "creator"})
    assert counter["authored_by_party"] == "creator"
    sent = request(auth, "POST", path + f"/{counter['id']}/send", "cara")
    asked = request(auth, "POST", path + f"/{sent['id']}/request-changes", "riya", json={
        "summary": "Lower total", "items": [{"field_path": "total_amount", "proposed_value": 1100}]})
    assert asked["change_requests"][0]["status"] == "open"
    later = request(auth, "POST", path, "cara", 201, json={**terms(1100), "party": "creator"})
    # Drafting again already closes that request. A second request left open on the old version needs the endpoint.
    request_id = execute(auth, """INSERT INTO contract_change_requests(version_id,requested_by_user_id,requested_by_party,summary)
        VALUES (%s,%s,'brand','Another point') RETURNING id""", (sent["id"], sid("user:riya")))[0][0]
    resolve = path + f"/{sent['id']}/change-requests/{request_id}/resolve"
    give(auth, "creator.contracts.terms.view")
    take(auth, PROPOSE)
    request(auth, "POST", resolve, "max", 404, json={"resolved_in_version_id": later["id"]})
    request(auth, "POST", resolve, "riya", 404, json={"resolved_in_version_id": later["id"]})
    request(auth, "POST", resolve, "cara", 409, json={"resolved_in_version_id": sent["id"]})
    give(auth, PROPOSE)
    done = request(auth, "POST", resolve, "max", json={"resolved_in_version_id": later["id"]})
    assert done["change_requests"][0]["status"] == "resolved"
    request(auth, "POST", resolve, "cara", 409, json={"resolved_in_version_id": later["id"]})


def test_binding_deliverable_actions_wait_for_the_creator_when_ask_me_first_is_on(auth):
    item = second_item(auth)
    base = SUMMER + f"/deliverables/{item}"
    give(auth, "creator.contracts.terms.view", SUBMIT)
    take(auth, RESUBMIT)
    execute(auth, "UPDATE creator_managers SET ask_me_first=true WHERE id=%s", (MAX,))
    queued = request(auth, "POST", base + "/submissions", "max", 202, json={"url": "https://example.test/one"})
    assert queued["queued"] is True and execute(auth, "SELECT status::text FROM creator_manager_actions") == [("pending",)]
    assert execute(auth, "SELECT count(*) FROM deliverable_submissions WHERE deliverable_id=%s", (item,)) == [(0,)]
    execute(auth, "UPDATE creator_managers SET ask_me_first=false WHERE id=%s", (MAX,))
    work = request(auth, "POST", base + "/submissions", "max", 201, json={"url": "https://example.test/one"})
    assert work["submission_no"] == 1
    request(auth, "POST", base + f"/submissions/{work['id']}/review", "riya", 201,
            json={"decision": "changes_requested", "comments": "Add a subtitle"})
    # After a change request the manager needs the resubmit permission, not only submit.
    request(auth, "POST", base + "/submissions", "max", 404, json={"url": "https://example.test/two"})
    give(auth, RESUBMIT)
    execute(auth, "UPDATE creator_managers SET ask_me_first=true WHERE id=%s", (MAX,))
    request(auth, "POST", base + "/submissions", "max", 202, json={"url": "https://example.test/two"})
    execute(auth, "UPDATE creator_managers SET ask_me_first=false WHERE id=%s", (MAX,))
    assert request(auth, "POST", base + "/submissions", "max", 201, json={"url": "https://example.test/two"})["submission_no"] == 2


def test_manager_extension_request_is_recorded_with_the_manager(auth):
    item = second_item(auth)
    base = SUMMER + f"/deliverables/{item}/extensions"
    execute(auth, "UPDATE deliverables SET due_at=now()+interval '5 days' WHERE id=%s", (item,))
    due = execute(auth, "SELECT due_at FROM deliverables WHERE id=%s", (item,))[0][0]
    body = {"proposed_due_at": (due + timedelta(days=3)).isoformat(), "reason": "Shoot was rained out"}
    give(auth, "creator.deliverables.list.view")
    take(auth, EXTEND)
    request(auth, "POST", base, "max", 404, json=body)
    give(auth, EXTEND)
    asked = request(auth, "POST", base, "max", 201, json=body)
    assert execute(auth, "SELECT requested_via_manager_id,status FROM deliverable_extension_requests WHERE id=%s",
                   (asked["id"],)) == [(MAX, "pending")]
    # The creator can withdraw what the manager asked for.
    request(auth, "POST", base + f"/{asked['id']}/withdraw", "cara")
    assert request(auth, "GET", base, "cara")["extensions"][0]["status"] == "withdrawn"
    # Limits come from the settings table.
    execute(auth, "UPDATE deal_room_settings SET max_extension_days=1")
    request(auth, "POST", base, "cara", 409, json=body)


def paid_release(auth):
    """A paid release on the seeded summer deal, so earnings and receipts have something to show."""
    row = execute(auth, "SELECT id FROM payment_releases WHERE deal_id=%s AND status='paid' LIMIT 1", (sid("deal:summer"),))
    return row[0][0] if row else None


def test_earnings_history_and_invoices_follow_permissions_and_settings(auth):
    history = request(auth, "GET", CARA + "/earnings", "cara")
    expected = execute(auth, """SELECT count(*) FROM payment_releases r JOIN deals d ON d.id=r.deal_id
        WHERE d.creator_id=%s AND r.status NOT IN ('cancelled','failed')""", (sid("creator:cara"),))[0][0]
    assert len(history["releases"]) == min(expected, history["limit"]) and history["status_options"] == ["paid", "upcoming"]
    paid = execute(auth, """SELECT COALESCE(sum(r.amount),0) FROM payment_releases r JOIN deals d ON d.id=r.deal_id
        WHERE d.creator_id=%s AND r.status='paid'""", (sid("creator:cara"),))[0][0]
    assert sum(t["paid"] for t in map(lambda t: {"paid": __import__("decimal").Decimal(t["paid"])}, history["totals"])) == paid
    request(auth, "GET", CARA + "/earnings?status=bogus", "cara", 422)
    only_paid = request(auth, "GET", CARA + "/earnings?status=paid", "cara")["releases"]
    assert all(r["status"] == "paid" for r in only_paid)
    execute(auth, "UPDATE deal_room_settings SET earnings_page_size=1")
    assert request(auth, "GET", CARA + "/earnings", "cara")["limit"] == 1
    request(auth, "GET", CARA + "/earnings", "riya", 404)
    request(auth, "GET", CARA + "/earnings", "aman", 404)
    take(auth, EARNINGS)
    give(auth, "creator.money.status.view")
    request(auth, "GET", CARA + "/earnings", "max", 404)
    give(auth, EARNINGS)
    request(auth, "GET", CARA + "/earnings", "max")
    request(auth, "GET", f"/creators/{sid('creator:farhan')}/earnings", "cara", 404)

    release = paid_release(auth)
    receipts = request(auth, "GET", CARA + "/invoices", "cara")["invoices"]
    if release:
        assert any(r["kind"] == "release_receipt" for r in receipts)
        assert execute(auth, "SELECT count(*) FROM payment_invoices WHERE release_id=%s", (release,)) == [(1,)]
    take(auth, INVOICES)
    request(auth, "GET", CARA + "/invoices", "max", 404)
    request(auth, "GET", CARA + "/invoices", "riya", 404)
