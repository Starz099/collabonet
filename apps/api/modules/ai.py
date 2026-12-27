"""Client for an OpenAI-compatible chat completions API.

Connection comes from the environment (AI_API_BASE_URL, AI_API_KEY, AI_MODEL). Prompt, size caps, timeout and daily
limit come from the ai_settings table. The key is only ever put in the Authorization header: it is not logged and not
part of any error message.
"""
import os

import httpx

# Tests replace this with httpx.MockTransport(handler) so no request leaves the process.
transport: httpx.BaseTransport | None = None


class AiNotConfigured(Exception):
    """AI_API_BASE_URL, AI_API_KEY or AI_MODEL is missing."""


class AiError(Exception):
    """The provider could not be reached or gave an unusable answer. The message is safe to show."""


def config():
    """(base_url, api_key, model), or None when any of the three variables is empty."""
    base, key, model = (os.getenv(name, "").strip() for name in ("AI_API_BASE_URL", "AI_API_KEY", "AI_MODEL"))
    return (base.rstrip("/"), key, model) if base and key and model else None


def settings(conn):
    """Every ai_settings row as {key: int or text}."""
    return {r["key"]: r["int_value"] if r["int_value"] is not None else r["text_value"]
            for r in conn.execute("SELECT key,int_value,text_value FROM ai_settings").fetchall()}


def complete(system, user, *, max_tokens, timeout, response_format=None):
    """Send one system + user prompt. Returns {"text", "model", "prompt_tokens", "completion_tokens"}.

    `response_format` is passed to the provider as given, for example {"type": "json_object"}.
    """
    cfg = config()
    if cfg is None:
        raise AiNotConfigured("AI is not configured.")
    base, key, model = cfg
    body = {"model": model, "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if response_format:
        body["response_format"] = response_format
    try:
        with httpx.Client(transport=transport, timeout=timeout) as client:
            response = client.post(f"{base}/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError:
        raise AiError("The AI service did not answer. Try again later.") from None
    if response.status_code >= 400:
        raise AiError(f"The AI service refused the request (HTTP {response.status_code}).")
    try:
        data = response.json()
        text = (data["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise AiError("The AI service sent an answer that could not be read.") from None
    if not text:
        raise AiError("The AI service sent an empty answer.")
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return {"text": text, "model": data.get("model") or model,
            "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens")}
