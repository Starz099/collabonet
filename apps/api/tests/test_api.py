import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client():
    return TestClient(main.app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_cron_ping_rejects_bad_secret(client, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert client.post("/internal/jobs/ping").status_code == 401
    assert client.post("/internal/jobs/ping", headers={"X-Cron-Secret": "nope"}).status_code == 401


def test_cron_ping_accepts_secret(client, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "s3cret")
    assert client.post("/internal/jobs/ping", headers={"X-Cron-Secret": "s3cret"}).json()["status"] == "ok"


def test_cron_ping_closed_when_secret_unset(client, monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    assert client.post("/internal/jobs/ping", headers={"X-Cron-Secret": ""}).status_code == 401


def test_health_db_without_url(client, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert client.get("/health/db").status_code == 503


def test_health_db_reports_installed_schema(client, monkeypatch, migrated_url):
    monkeypatch.setenv("DATABASE_URL", migrated_url)
    body = client.get("/health/db").json()
    assert body["schema_installed"] is True and body["public_tables"] == 112


def test_health_db_on_empty_database(client, monkeypatch, empty_db_url):
    monkeypatch.setenv("DATABASE_URL", empty_db_url)
    body = client.get("/health/db").json()
    assert body["schema_installed"] is False and body["public_tables"] == 0


def test_health_db_hides_connection_details(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:topsecret@127.0.0.1:1/x")
    r = client.get("/health/db")
    assert r.status_code == 503 and "topsecret" not in r.text
