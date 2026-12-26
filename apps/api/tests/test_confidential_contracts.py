"""Confidential contracts: terms, amounts and the PDF are limited on the brand side; the creator side is a party.

The seeded Summer deal is owned by Riya (Mumbai), signed by Bela and funded. The tests make its signed version
confidential and give Aman the Branch Manager role for Mumbai: he sees the deal but is no owner, backup owner,
participant, signatory or company-wide contract viewer. Then every path that shows terms or amounts is walked.
"""
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from db.seed import sid
from modules.workspace.contracts import terms_content
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture
from tests.test_workspace import ORG, SUMMER, execute, request

DEAL = sid("deal:summer")
VERSION = sid("contract:summer:v1")
AMOUNT_KEYS = ("total_amount", "versions", "milestones", "holds", "releases")


def mark_confidential(auth, value=True):
    # Signed versions are immutable, so the test writes around the triggers on its own connection.
    with psycopg.connect(auth[2]) as conn:
        conn.execute("SET session_replication_role = replica")
        conn.execute("UPDATE contract_versions SET is_confidential=%s WHERE id=%s", (value, VERSION))


def give_role(auth, role, branch=None):
    execute(auth, "INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id) VALUES (%s,%s,%s,%s)",
            (sid("org"), sid("member:aman"), sid(f"role:lumen:{role}"), sid(f"branch:{branch}") if branch else None))


def restricted_setup(auth):
    mark_confidential(auth)
    give_role(auth, "branch-manager", "mum")


def add_snapshot(auth):
    with psycopg.connect(auth[2], row_factory=dict_row) as conn:
        content, digest = terms_content(conn, VERSION)
        conn.execute("INSERT INTO contract_snapshots(deal_id,version_id,snapshot,content_hash) VALUES (%s,%s,%s,%s)",
                     (DEAL, VERSION, Jsonb({"terms": content, "signatures": []}), digest))


def pdf(auth, who):
    http, headers, _ = auth
    return http.get(f"/api/v1{SUMMER}/contracts/{VERSION}/pdf", headers=headers(who))


def workspace(auth, who, expected=200):
    return request(auth, "GET", SUMMER + "/workspace", who, expected)


def test_not_confidential_changes_nothing(auth):
    give_role(auth, "branch-manager", "mum")
    room = workspace(auth, "aman")
    assert room["total_amount"] == 10000 and room["versions"] and room["contract_confidential"] is False
    assert room["contract_restricted"] is False
    assert request(auth, "GET", SUMMER + "/contracts", "aman")["contracts"]
    assert request(auth, "GET", SUMMER, "aman")["contract_restricted"] is False


def test_workspace_omits_terms_and_amounts_without_access(auth):
    restricted_setup(auth)
    room = workspace(auth, "aman")
    assert room["contract_confidential"] is True and room["contract_restricted"] is True
    assert room["can_view_terms"] is False and room["can_view_payments"] is False
    assert all(key not in room for key in AMOUNT_KEYS)
    assert room["title"] == "Summer Cooler Reel deal" and room["status"] == "active"
    assert request(auth, "GET", SUMMER, "aman")["contract_restricted"] is True


def test_owner_signatory_company_owner_and_creator_keep_access(auth):
    restricted_setup(auth)
    for who in ("riya", "bela", "olivia"):   # deal owner, authorized signatory, company owner
        room = workspace(auth, who)
        assert room["total_amount"] == 10000 and room["versions"] and room["contract_restricted"] is False
    assert workspace(auth, "cara")["total_amount"] == 10000   # the creator side is a party
    assert request(auth, "GET", SUMMER + f"/contracts/{VERSION}", "cara")["total_amount"] == 10000


def test_backup_owner_participant_and_company_wide_role_get_access(auth):
    restricted_setup(auth)
    assert "total_amount" not in workspace(auth, "aman")
    execute(auth, "UPDATE deals SET backup_owner_member_id=%s WHERE id=%s", (sid("member:aman"), DEAL))
    assert workspace(auth, "aman")["total_amount"] == 10000
    execute(auth, "UPDATE deals SET backup_owner_member_id=NULL WHERE id=%s", (DEAL,))
    assert "total_amount" not in workspace(auth, "aman")
    execute(auth, "INSERT INTO deal_participants(deal_id,user_id,party,participant_role,org_member_id) "
                  "VALUES (%s,%s,'brand','approver',%s)", (DEAL, sid("user:aman"), sid("member:aman")))
    assert workspace(auth, "aman")["total_amount"] == 10000
    execute(auth, "UPDATE deal_participants SET removed_at=now() WHERE deal_id=%s AND user_id=%s", (DEAL, sid("user:aman")))
    assert "total_amount" not in workspace(auth, "aman")
    give_role(auth, "finance")   # a role with company-wide contract viewing
    assert workspace(auth, "aman")["total_amount"] == 10000


def test_contract_routes_pdf_and_payments_are_closed_without_access(auth):
    restricted_setup(auth)
    add_snapshot(auth)
    request(auth, "GET", SUMMER + "/contracts", "aman", 403)
    request(auth, "GET", SUMMER + f"/contracts/{VERSION}", "aman", 403)
    assert pdf(auth, "aman").status_code == 404
    request(auth, "GET", SUMMER + "/payments/ledger", "aman", 404)
    request(auth, "GET", SUMMER + "/payments/refunds", "aman", 404)
    request(auth, "GET", SUMMER + "/payments/invoices", "aman", 404)
    caps = request(auth, "GET", SUMMER + "/room/capabilities", "aman")["can"]
    assert not any(caps[a] for a in ("terms_view", "amounts_view", "snapshot_download", "payments_amounts_view",
                                     "ledger_view", "invoices_download"))
    assert request(auth, "GET", SUMMER + f"/contracts/{VERSION}", "bela")["total_amount"] == 10000
    assert request(auth, "GET", SUMMER + "/payments/ledger", "bela")["entries"]
    assert pdf(auth, "bela").content.startswith(b"%PDF")


def test_deal_list_flags_the_restriction_and_has_no_amounts(auth):
    restricted_setup(auth)
    summer = next(d for d in request(auth, "GET", ORG + "/deals", "aman")["deals"] if d["id"] == str(DEAL))
    assert summer["contract_restricted"] is True and "total_amount" not in summer


def test_dashboard_sums_audit_log_and_export_do_not_leak(auth):
    execute(auth, "INSERT INTO audit_log(actor_user_id,actor_capacity,on_behalf_of_party,on_behalf_of_org_id,action,"
                  "entity_type,entity_id,deal_id,metadata) VALUES (%s,'brand_member','brand',%s,'payment.hold_placed',"
                  "'deal',%s,%s,'{\"amount\": \"10000\"}')", (sid("user:riya"), sid("org"), DEAL, DEAL))
    give_role(auth, "branch-manager", "mum")

    def funds(who):
        widgets = request(auth, "GET", ORG + "/dashboard", who)["widgets"]
        return {m["key"]: m["value"] for w in widgets for m in w["metrics"] if m["key"].startswith("funds")}

    def hold_entry(who):
        entries = request(auth, "GET", ORG + "/audit-log", who)["entries"]
        return next(e for e in entries if e["action"] == "payment.hold_placed")

    assert funds("aman")["funds_held"] == 10000 and hold_entry("aman")["metadata"] == {"amount": "10000"}
    mark_confidential(auth)
    assert funds("aman") == {"funds_held": 0, "funds_released": 0}
    assert "metadata" not in hold_entry("aman")
    assert funds("olivia")["funds_held"] == 10000 and hold_entry("olivia")["metadata"] == {"amount": "10000"}