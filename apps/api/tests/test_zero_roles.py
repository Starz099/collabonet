"""Phase 4: zero-role workspaces and demo workspace creation."""
from db.seed import sid
from tests.test_demo_workspace import demo, sql  # noqa: F401 - fixture and helpers


def test_new_owner_has_every_permission_without_a_role(demo):
    created = demo("POST", "/demo/workspaces", "olivia", 201,
                   json={"key": "new.brand_1", "kind": "brand", "name": "New Brand"})
    workspace = next(w for w in created["user"]["workspaces"] if w["name"] == "New Brand")
    assert workspace["owner"] is True and workspace["role"] == "Owner"
    assert workspace["roles"] == [] and len(workspace["effective"]) > 100
    assert all(p["key"].startswith("org.") for p in workspace["effective"])
    assert sql(demo, "SELECT count(*) FROM org_roles WHERE org_id=%s", workspace["id"]) == [(0,)]
    assert sql(demo, "SELECT count(*) FROM org_member_roles WHERE org_id=%s", workspace["id"]) == [(0,)]

    # The dotted/underscored key is a valid demo persona key and signs in normally.
    personas = {p["key"]: p for p in demo("GET", "/demo/personas", None)["personas"]}
    assert "new.brand_1" in personas
    token = demo.http.post("/api/v1/demo/session", json={"key": "new.brand_1"})
    assert token.status_code == 200
    account = demo("GET", "/account", "new.brand_1")["user"]
    assert any(w["name"] == "New Brand" for w in account["workspaces"])


def test_demo_workspace_creation_covers_agency_and_creator(demo):
    agency = demo("POST", "/demo/workspaces", "olivia", 201,
                  json={"key": "agency.owner", "kind": "agency", "name": "New Agency"})
    assert agency["kind"] == "agency"
    workspace = next(w for w in agency["user"]["workspaces"] if w["name"] == "New Agency")
    assert workspace["kind"] == "agency" and workspace["side"] == "brand"

    creator = demo("POST", "/demo/workspaces", "olivia", 201,
                   json={"key": "creator_1", "kind": "creator", "name": "New Creator"})
    workspace = next(w for w in creator["user"]["workspaces"] if w["name"] == "New Creator")
    assert workspace["side"] == "creator" and workspace["owner"] is True
    assert sql(demo, "SELECT count(*) FROM creator_roles WHERE creator_id=%s", workspace["id"]) == [(0,)]

    demo("POST", "/demo/workspaces", "olivia", 422,
         json={"key": "bad key", "kind": "brand", "name": "Bad"})


def test_owner_field_is_the_only_owner_and_cannot_be_removed(demo):
    assert sql(demo, "SELECT count(*) FROM org_roles WHERE org_id=%s", sid("org")) == [(6,)]
    assert sql(demo, """SELECT count(*) FROM org_member_roles mr JOIN org_members m ON m.id=mr.member_id
                         JOIN organizations o ON o.id=m.org_id AND o.owner_user_id=m.user_id
                         WHERE mr.revoked_at IS NULL""") == [(0,)]
    assert sql(demo, "SELECT o.owner_user_id FROM organizations o WHERE o.id=%s", sid("org")) == [
        (sid("user:olivia"),)]