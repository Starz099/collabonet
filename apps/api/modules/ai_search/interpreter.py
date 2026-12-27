"""Turn what a user typed into search filters.

One request in, one answer out. The model only sees the typed text and the list of filters and allowed values of the
search; it never sees creators, briefs or events. Its answer is checked by sanitize.py before anything leaves the API.

Three outcomes, named `intent` in the answer:
  keyword  the text is a name or a short term: search it as typed, no filters
  filters  the text describes what the user wants: filters only
  hybrid   a name plus a description: the name is the search text and the description becomes ranking-only filters,
           so named matches come first when they also fit and still appear when they do not

Any problem on the way (feature off, no provider, provider error, unreadable answer, nothing usable in it) ends as a
plain keyword search of the typed text. The caller never has to handle an error to keep searching.
"""
import logging
import os
import re
import time
from datetime import date

from fastapi import HTTPException

from modules import ai

from . import limits
from .sanitize import parse_reply, sanitize

log = logging.getLogger("ai_search")
INTENTS = ("keyword", "filters", "hybrid")
MAX_Q_CHARS = 120      # the longest search text any search accepts
MAX_OPTIONS = 300      # allowed values listed per filter
MAX_LABEL = 60


def enabled():
    """AI_SEARCH_ENABLED is on and the provider is configured (AI_API_BASE_URL, AI_API_KEY, AI_MODEL)."""
    return os.getenv("AI_SEARCH_ENABLED", "").strip().lower() in ("1", "true", "yes") and ai.config() is not None


def _tidy(text):
    """One line, no control characters, bounded: option labels come from user-entered data and go into the prompt."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f]", " ", str(text))).strip()[:MAX_LABEL]


def _allowed(options):
    shown = []
    for value, label in options[:MAX_OPTIONS]:
        value, label = _tidy(value), _tidy(label)
        shown.append(value if value.lower() == label.lower() else f"{value} ({label})")
    return ", ".join(shown)


def _type(f):
    if f.kind == "list":
        return f"list of values from: {_allowed(f.options)}"
    if f.kind == "choice":
        return f"one of: {_allowed(f.options)}"
    return {"int": "whole number", "number": "number", "bool": "true", "date": "date as YYYY-MM-DD"}[f.kind]


def catalog_text(surface, today=None):
    """What the model is told about this search. Only names, types and allowed values."""
    lines = [f"This search finds {surface.noun}. Today is {(today or date.today()).isoformat()}.",
             'Filters you may set in "filters" (use only these names):']
    lines += [f"- {f.name} ({_type(f)}): {f.help}" for f in surface.fields]
    return "\n".join(lines)


def _limit(conn, key):
    row = conn.execute("SELECT int_value FROM module_limits WHERE key=%s", (key,)).fetchone()
    return row["int_value"] if row else 8


def _clip(conn, surface, text):
    """Search text as the search accepts it: at most its word limit and character limit."""
    return " ".join(str(text).split()[:_limit(conn, surface.token_key)])[:MAX_Q_CHARS].strip()


def _name_part(raw_q, text):
    """The words of the model's `q` that the user really typed. A name the model made up is dropped."""
    typed = set(re.findall(r"[\w'.@&-]+", text.lower()))
    return " ".join(w for w in str(raw_q or "").split() if w.lower() in typed)


def _is_known_name(conn, surface, text):
    row = conn.execute(surface.name_sql, {"t": text.lower(), **surface.name_params}).fetchone()
    return row is not None


def _keyword(conn, surface, text):
    return {"intent": "keyword", "q": _clip(conn, surface, text), "filters": {}, "preferred": [], "unmatched": []}


def shape(conn, surface, text, raw):
    """The answer for a model reply: apply the three outcomes to the checked filters."""
    intent = raw.get("intent") if raw.get("intent") in INTENTS else None
    if intent == "keyword":
        return _keyword(conn, surface, text)
    cleaned = sanitize(raw.get("filters"), surface.fields, can=surface.can, pairs=surface.pairs,
                       model=surface.model, base=surface.base)
    name = _clip(conn, surface, _name_part(raw.get("q"), text)) if intent == "hybrid" else ""
    if not cleaned.filters:
        return _keyword(conn, surface, name or text)
    if name:
        return {"intent": "hybrid", "q": name, "filters": cleaned.filters, "preferred": cleaned.groups,
                "unmatched": cleaned.unmatched}
    return {"intent": "filters", "q": "", "filters": cleaned.filters, "preferred": [], "unmatched": cleaned.unmatched}


def _record(surface, outcome, started, reply=None, text=None):
    """One log line per request. The prompt is logged only when AI_SEARCH_LOG_PROMPTS is on. The key never is."""
    reply = reply or {}
    log.info("ai_search surface=%s outcome=%s model=%s latency_ms=%d prompt_tokens=%s completion_tokens=%s",
             surface.id, outcome, reply.get("model"), (time.monotonic() - started) * 1000,
             reply.get("prompt_tokens"), reply.get("completion_tokens"))
    if text is not None and os.getenv("AI_SEARCH_LOG_PROMPTS", "").strip() == "1":
        log.info("ai_search prompt=%r", text)


def interpret(conn, surface, prompt, user):
    """The answer for `prompt` typed into `surface` by `user`: {intent, q, filters, preferred, unmatched}."""
    settings = ai.settings(conn)
    text = " ".join(str(prompt).split())
    if not text:
        raise HTTPException(422, "Type something to search for")
    if len(text) > settings["search_max_prompt_chars"]:
        raise HTTPException(422, f"Search text can have up to {settings['search_max_prompt_chars']} characters")
    started = time.monotonic()
    if not enabled():
        _record(surface, "off", started)
        return _keyword(conn, surface, text)
    if " " not in text or _is_known_name(conn, surface, text):
        _record(surface, "name", started)
        return _keyword(conn, surface, text)
    wait = limits.retry_after(user, settings["search_rate_per_minute"])
    if wait:
        _record(surface, "limited", started)
        raise HTTPException(429, "Too many searches. Try again shortly.", headers={"Retry-After": str(wait)})
    try:
        reply = ai.complete(f"{settings['search_system_prompt']}\n\n{catalog_text(surface)}", text,
                            max_tokens=settings["search_max_output_tokens"], timeout=settings["search_timeout_seconds"],
                            response_format={"type": "json_object"})
    except (ai.AiError, ai.AiNotConfigured):
        _record(surface, "provider_error", started, text=text)
        return _keyword(conn, surface, text)
    raw = parse_reply(reply["text"])
    if raw is None:
        _record(surface, "unreadable", started, reply, text)
        return _keyword(conn, surface, text)
    answer = shape(conn, surface, text, raw)
    _record(surface, answer["intent"], started, reply, text)
    return answer
