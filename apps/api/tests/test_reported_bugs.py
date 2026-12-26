"""Approve buttons, ledger totals, roster export, creator templates and internal ids sent to creators."""
import re

from db.seed import sid
from main import app
from modules.messaging import attachments
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture
from tests.test_deal_room import FakeS3, SUMMER, s3, second_item, step_up  # noqa: F401
from tests.test_workspace import execute, request

ORG = f"/organizations/{sid('org')}"
CARA = sid("creator:cara")


def test_brand_manager_can_export_the_roster(auth):
    assert request(auth, "GET", ORG + "/roster", "bela")["can"]["export"]
    out = request(auth, "POST", ORG + "/roster/export", "bela",
                  json={"step_up_event_id": step_up(auth, "bela", "export_data", "organization", sid("org"))})
    assert out["rows"]


def test_every_creator_template_holds_what_its_permissions_depend_on(auth):
    templates = request(auth, "GET", "/role-templates?kind=creator", "cara")["templates"]
    needs = execute(auth, """
        SELECT p.key,r.key FROM permission_dependencies d JOIN permissions p ON p.id=d.permission_id
        JOIN permissions r ON r.id=d.requires_id WHERE p.side='creator'""")
    for template in templates:
        keys = {p["key"] if isinstance(p, dict) else p for p in template["permissions"]}
        if template["key"] in ("operator", "content-uploader", "negotiator"):
            assert "creator.deals.overview.view" in keys
            assert not [(k, r) for k, r in needs if k in keys and r.startswith("creator.deals.") and r not in keys]


def test_deliverable_download_keeps_the_file_name(auth, monkeypatch):
    class Signing(FakeS3):
        def generate_presigned_url(self, operation, Params, ExpiresIn):
            self.params = Params
            return super().generate_presigned_url(operation, Params=Params, ExpiresIn=ExpiresIn)

    fake = Signing()
    monkeypatch.setattr(attachments, "storage", lambda: (fake, "bucket"))
    base = SUMMER + f"/deliverables/{second_item(auth)}"
    upload = request(auth, "POST", base + "/uploads", "cara", 201,
                     json={"filename": "Final cut.mp4", "mime_type": "video/mp4", "size_bytes": 10})
    execute(auth, "UPDATE files SET scan_status='clean' WHERE id=%s", (upload["id"],))
    request(auth, "GET", base + f"/files/{upload['id']}/download", "cara")
    assert 'filename="Final cut.mp4"' in fake.params["ResponseContentDisposition"]


def test_payments_tab_money_matches_the_ledger(auth):
    for who in ("olivia", "cara"):
        money = request(auth, "GET", SUMMER + "/workspace", who)["money"]
        assert money == request(auth, "GET", SUMMER + "/payments/ledger", "olivia")["totals"]


def test_second_approval_is_offered_only_to_people_the_server_accepts(auth):
    execute(auth, """UPDATE payment_releases SET requires_second_approval=true,status='pending_second_approval',
                     second_approver_member_id=NULL WHERE id=%s""", (sid("release:1"),))
    blocked = {r[0] for r in execute(auth, """SELECT unnest(ARRAY[requested_by_member_id,approved_deliverable_by_member_id])
                                              FROM payment_releases WHERE id=%s""", (sid("release:1"),))}
    for who in ("olivia", "bela", "riya", "fiona"):
        releases = request(auth, "GET", SUMMER + "/workspace", who)["releases"]
        offered = any(r.get("can_second_approve") for r in releases)
        assert not (offered and sid("member:" + who) in blocked)
        if who == "fiona":
            assert offered
        if who == "riya":
            assert not offered


def test_creator_responses_carry_no_brand_member_ids(auth):
    http, headers, _ = auth
    ids = lambda q: [str(r[0]) for r in execute(auth, q, (CARA,))]
    fill = {"creator_id": [str(CARA)], "deal_id": ids("SELECT id FROM deals WHERE creator_id=%s"),
            "thread_id": ids("SELECT id FROM chat_threads WHERE creator_id=%s")}
    brand_members = {str(r[0]) for r in execute(auth, "SELECT id FROM org_members WHERE org_id=%s", (sid("org"),))}

    def strings(value):
        if isinstance(value, dict):
            value = list(value.values())
        if isinstance(value, list):
            for item in value:
                yield from strings(item)
        elif isinstance(value, str):
            yield value

    seen = 0
    for path, operations in app.openapi()["paths"].items():
        urls = [path] if "get" in operations else []
        for name in re.findall(r"{(\w+)}", path):
            urls = [url.replace("{%s}" % name, v) for url in urls for v in fill.get(name, [])]
        for url in urls:
            response = http.get(url, headers=headers("cara"))
            if response.status_code == 200 and "json" in response.headers["content-type"]:
                seen += 1
                assert not brand_members & set(strings(response.json())), url
    assert seen > 20

    brief = request(auth, "GET", f"/creators/{CARA}/opportunities", "cara")["briefs"]
    assert brief and "owner_member_id" not in brief[0]
    execute(auth, "DELETE FROM applications WHERE creator_id=%s AND brief_id=%s", (CARA, brief[-1]["id"]))
    execute(auth, "DELETE FROM invitations WHERE creator_id=%s AND brief_id=%s AND status='invited'", (CARA, brief[-1]["id"]))
    applications = request(auth, "GET", f"/creators/{CARA}/applications", "cara")["applications"]
    assert all("owner_member_id" not in a for a in applications)