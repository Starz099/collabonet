"""Reference lists behind the brand's brief forms come from the database, not from the web app."""
from tests.test_accounts import auth  # noqa: F401
from tests.test_workspace import execute, request


def test_brief_options_lists_active_platforms_from_the_database(auth):
    def codes():
        return [p["value"] for p in request(auth, "GET", "/brief-options", "riya", 200)["platforms"]]

    assert codes()[:2] == ["instagram", "youtube"]
    execute(auth, "UPDATE creator_platform_options SET is_active=false WHERE code='youtube'")
    assert "youtube" not in codes() and "instagram" in codes()
