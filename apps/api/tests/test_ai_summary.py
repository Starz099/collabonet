"""AI chat summary: permission, private notes, attachments, limits, company switch and missing configuration.

No network: modules.ai.transport is an httpx.MockTransport, so the provider call never leaves the process.
"""
import json

import httpx
import psycopg
import pytest

from db.seed import sid
from modules import ai
from tests.test_accounts import auth  # noqa: F401 - authenticated, seeded PostgreSQL fixture

THREAD = sid("thread:cara")
ORG = sid("org")
URL = f"/conversations/{THREAD}/summary"
NOTE = "PRIVATE-NOTE-do-not-send"
FILE = "secret-terms-v2.pdf"
FILE_TEXT = "CONTENTS-OF-THE-FILE"


def request(auth, method, path, who, expected=200):
    http, headers, _ = auth
    response = http.request(method, "/api/v1" + path, headers=headers(who))
    assert response.status_code == expected, response.text
    return response.json()


def execute(auth, query, args=()):
    with psycopg.connect(auth[2]) as conn:
        cursor = conn.execute(query, args)
        return cursor.fetchall() if cursor.description else None


@pytest.fixture
def provider(monkeypatch):
    """Configured provider whose calls are recorded; `calls` holds every request body."""
    monkeypatch.setenv("AI_API_BASE_URL", "https://llm.example/v1/")
    monkeypatch.setenv("AI_API_KEY", "test-key-123")
    monkeypatch.setenv("AI_MODEL", "test-model")
    calls = []

    def handler(req):
        calls.append({"url": str(req.url), "auth": req.headers["authorization"], "body": json.loads(req.content)})
        return httpx.Response(200, json={"model": "test-model-2025", "choices": [{"message": {"content": " Agreed on the reel. "}}],
                                         "usage": {"prompt_tokens": 120, "completion_tokens": 18}})

    monkeypatch.setattr(ai, "transport", httpx.MockTransport(handler))
    return calls


def test_summary_is_stored_with_model_tokens_requester_and_audited(auth, provider):
    summary = request(auth, "POST", URL, "riya", 201)
    assert summary["summary"] == "Agreed on the reel." and summary["model"] == "test-model-2025"
    call = provider[0]
    assert call["url"] == "https://llm.example/v1/chat/completions" and call["auth"] == "Bearer test-key-123"
    assert call["body"]["model"] == "test-model" and call["body"]["max_tokens"] == 400
    assert call["body"]["messages"][0]["role"] == "system" and "Shall we agree" in call["body"]["messages"][1]["content"]
    row = execute(auth, """SELECT requested_by_user_id,org_id,model,prompt_tokens,completion_tokens,message_count
                           FROM chat_ai_summaries WHERE id=%s""", (summary["id"],))[0]
    assert row == (sid("user:riya"), ORG, "test-model-2025", 120, 18, 3)
    audit = execute(auth, "SELECT metadata FROM audit_log WHERE action='thread.summarized'")
    assert audit[0][0]["prompt_tokens"] == 120 and "test-key" not in json.dumps(audit[0][0])
    latest = request(auth, "GET", URL, "riya")
    assert latest["summary"]["id"] == summary["id"] and latest["configured"] and latest["enabled"]


def test_prompt_settings_come_from_the_database(auth, provider):
    execute(auth, "UPDATE ai_settings SET text_value='Be brief.' WHERE key='summary_system_prompt'")
    execute(auth, "UPDATE ai_settings SET int_value=77 WHERE key='summary_max_output_tokens'")
    request(auth, "POST", URL, "riya", 201)
    body = provider[0]["body"]
    assert body["messages"][0]["content"] == "Be brief." and body["max_tokens"] == 77


def test_only_readers_of_the_thread_can_summarize(auth, provider):
    request(auth, "POST", URL, "cara", 404)    # creator side
    request(auth, "POST", URL, "aman", 404)    # brand member who is not in the thread
    request(auth, "GET", URL, "aman", 404)
    assert provider == []


def test_private_notes_and_file_contents_are_never_sent(auth, provider):
    execute(auth, "INSERT INTO chat_internal_notes(thread_id,side,author_user_id,body) VALUES (%s,'brand',%s,%s),(%s,'creator',%s,%s)",
            (THREAD, sid("user:riya"), NOTE, THREAD, sid("user:cara"), NOTE))
    message = execute(auth, "SELECT id FROM chat_messages WHERE thread_id=%s ORDER BY created_at LIMIT 1", (THREAD,))[0][0]
    file = execute(auth, """INSERT INTO files(storage_key,original_name,mime_type,size_bytes,scan_status,uploaded_by)
                            VALUES ('k/ai-test',%s,'application/pdf',10,'clean',%s) RETURNING id""", (FILE, sid("user:riya")))[0][0]
    execute(auth, "INSERT INTO chat_message_attachments(message_id,file_id) VALUES (%s,%s)", (message, file))
    request(auth, "POST", URL, "riya", 201)
    sent = json.dumps(provider[0]["body"])
    assert NOTE not in sent and FILE_TEXT not in sent and FILE in sent


def test_input_is_capped_by_database_limits(auth, provider):
    execute(auth, "UPDATE module_limits SET int_value=1 WHERE key='summary_max_messages'")
    request(auth, "POST", URL, "riya", 201)
    assert provider[0]["body"]["messages"][1]["content"].count("\n") == 0
    execute(auth, "UPDATE ai_settings SET int_value=10 WHERE key='summary_max_input_chars'")
    request(auth, "POST", URL, "riya", 201)
    assert len(provider[1]["body"]["messages"][1]["content"]) <= 10


def test_daily_limit_per_company(auth, provider):
    execute(auth, "UPDATE ai_settings SET int_value=2 WHERE key='summary_daily_limit'")
    request(auth, "POST", URL, "riya", 201)
    request(auth, "POST", URL, "riya", 201)
    assert "today" in request(auth, "POST", URL, "riya", 429)["detail"]
    assert len(provider) == 2
    execute(auth, "UPDATE ai_settings SET int_value=0 WHERE key='summary_daily_limit'")
    request(auth, "POST", URL, "riya", 429)


def test_company_switch_off_sends_nothing(auth, provider):
    execute(auth, "INSERT INTO company_setting_values(org_id,key,value) VALUES (%s,'ai_enabled','false')", (ORG,))
    assert "turned off" in request(auth, "POST", URL, "riya", 403)["detail"]
    assert provider == [] and request(auth, "GET", URL, "riya")["enabled"] is False
    assert execute(auth, "SELECT count(*) FROM chat_ai_summaries")[0][0] == 0


def test_ai_is_on_by_default(auth):
    assert execute(auth, "SELECT default_value FROM company_setting_definitions WHERE key='ai_enabled'")[0][0] is True


@pytest.mark.parametrize("missing", ["AI_API_KEY", "AI_API_BASE_URL", "AI_MODEL"])
def test_missing_configuration_is_503_and_makes_no_summary(auth, provider, monkeypatch, missing):
    monkeypatch.setenv(missing, "")
    assert "not configured" in request(auth, "POST", URL, "riya", 503)["detail"]
    assert provider == [] and request(auth, "GET", URL, "riya")["configured"] is False
    assert execute(auth, "SELECT count(*) FROM chat_ai_summaries")[0][0] == 0


def test_provider_failure_is_502_without_the_key(auth, provider, monkeypatch):
    monkeypatch.setattr(ai, "transport", httpx.MockTransport(lambda r: httpx.Response(500, text="boom test-key-123")))
    detail = request(auth, "POST", URL, "riya", 502)["detail"]
    assert "test-key" not in detail and execute(auth, "SELECT count(*) FROM chat_ai_summaries")[0][0] == 0
