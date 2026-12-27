# Implementation Plan: AI Search Assistant

## Overview

Work in four stages so each one is usable on its own: (1) the OpenRouter interface and env setup, (2) the search interpretation API for Discover creators, (3) the same API extended to the other search categories, (4) web integration. The API is Python (FastAPI, pytest, Hypothesis). The web app is React (fast-check for property tests). The OpenRouter key lives only in `.env`, which you fill in yourself. Code reads it from the environment and tests never use a real key.

## Tasks

- [ ] 1. Set up the OpenRouter interface and environment
  - [x] 1.1 Add the env variables
    - Add `AI_SEARCH_ENABLED`, `OPENROUTER_API_KEY` (empty), `OPENROUTER_MODEL` (default `google/gemini-3.1-flash-lite`), `OPENROUTER_BASE_URL` (default `https://openrouter.ai/api/v1`) and `AI_SEARCH_LOG_PROMPTS=0` to `.env.example` with a one-line comment each
    - Confirm `.env` is git-ignored and do not write any key into it; you add the real key there yourself
    - Load the variables in `apps/api/main.py` the same way the other env vars are loaded and treat a missing key as the feature being off
    - _Requirements: 2.2, 2.6, 6.3, 7.2_
  - [x] 1.2 Create `apps/api/modules/ai/openrouter.py`
    - `complete_json(system, user, schema)` using `httpx`, a 15 second timeout and a strict `response_format` json_schema
    - Return the parsed JSON plus token counts when present
    - Raise `ProviderError` for timeout, non-200 status, non-JSON body or a non-object result
    - Never log or include the API key in errors; independent of any search
    - _Requirements: 2.1, 2.3, 2.5, 6.3, 8.2_
  - [x]* 1.3 Write unit tests for the client using `httpx.MockTransport`
    - Request has the auth header, model, schema and only the prompt plus catalog; no user identity
    - Each failure type raises `ProviderError`; the key never appears in messages or logs
    - _Requirements: 2.1, 2.3, 2.4, 2.5, 6.3_
  - [ ]* 1.4 Add a manual script `python -m modules.ai.try "<prompt>"`
    - Calls the client with a simple test schema to confirm your key and model work
    - _Requirements: 2.1_

- [x] 2. Checkpoint: OpenRouter interface
  - Run the client tests and ruff. Ask the user to add the key to `.env` and run the manual script.

- [x] 3. Build the search interpretation API for Discover creators
  - [x] 3.1 Create `modules/ai/schemas.py` and `modules/ai/limits.py`
    - `InterpretRequest` with prompt length 1 to 500, and `Interpretation` with `intent`, `q`, `filters`, `preferred`, `unmatched`, `model`
    - Sliding window of 20 requests per minute per user with `Retry-After`
    - _Requirements: 1.3, 6.1, 6.2, 9.3_
  - [x] 3.2 Create `modules/ai/catalog.py` with the Discover creators catalog
    - `FilterCatalog` built from `FilterFields` in `discover_search.py` and the option lists used by `filter_options`
    - Registry `CATALOGS` keyed by surface; exclude org-private filters; produce the JSON schema sent to the LLM
    - _Requirements: 2.3, 3.5, 8.1_
  - [x] 3.3 Create `modules/ai/interpreter.py` with `sanitize()`
    - Drop unknown keys, option values not in the catalog (case-insensitive), and ranges with min above max
    - Remove `advanced` and rate filters when the viewer lacks the grants
    - Re-validate with `SearchFilters`, dropping failing fields; collect `unmatched` and leftover keywords into `q`
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.6, 4.2, 4.3, 6.4_
  - [x] 3.4 Add the Name_Guard and intent handling to `interpreter.py`
    - `name_guard()` runs a trimmed, case-insensitive exact name lookup scoped to what the viewer can see and returns a boolean only
    - A match returns `keyword` without calling the provider
    - Apply intent rules: `keyword` clears filters, `filters` clears `preferred`, `hybrid` sets `preferred` to all returned filter names and downgrades to `filters` when `q` is empty
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 9.6_
  - [x] 3.5 Create `modules/ai/router.py` and register it in `main.py`
    - `POST /organizations/{org_id}/discover/interpret` gated with `require_org(... ORG_DISCOVER_SEARCH_RUN ...)`
    - 404 when disabled, 429 on limit, 502 `ai_unavailable` on provider failure
    - Log one structured line per request with model, latency, outcome and token counts; log the prompt only when `AI_SEARCH_LOG_PROMPTS=1`
    - _Requirements: 1.1, 2.5, 2.6, 4.1, 4.4, 6.1, 6.2, 7.1, 7.2_
  - [x]* 3.6 Write property test for sanitized output validity
    - **Property 3: Sanitized output is always a valid search request**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 6.4**
  - [x]* 3.7 Write property test for permission gating
    - **Property 5: Permission-gated filters never leak**
    - **Validates: Requirements 4.2, 4.3**
  - [x]* 3.8 Write property test for the query round trip
    - **Property 4: Output round trips through the search query format**
    - **Validates: Requirements 3.5**
  - [x]* 3.9 Write property test for intent invariants
    - **Property 8: Intent invariants**
    - **Validates: Requirements 9.3, 9.4, 9.5, 9.6**
  - [x]* 3.10 Write property test for the Name_Guard
    - **Property 9: Exact name never reaches the LLM**
    - **Validates: Requirements 9.1, 9.2**
  - [x]* 3.11 Write property test for prompt length
    - **Property 1: Prompt length validation**
    - **Validates: Requirements 1.3**
  - [x]* 3.12 Write property test for provider failures at the endpoint
    - **Property 2: Provider failures never surface as server errors**
    - **Validates: Requirements 2.5**
  - [x]* 3.13 Write integration tests for the Discover endpoint
    - Permission denied, flag off, rate limit, metrics line, no key in logs, prompt not stored by default
    - _Requirements: 2.6, 4.1, 6.1, 6.2, 6.3, 7.1, 7.2_

- [x] 4. Checkpoint: Discover API complete
  - Run the API test suite once and try a few real prompts with your key. Ask the user if anything is unclear.

- [x] 5. Extend the API to the other search categories
  - [x] 5.1 Add the Find Work catalog and route
    - Catalog from `findwork_search.Fields` with `kind` (`briefs` or `events`) settable by the LLM and a Name_Guard lookup on brief and event titles
    - `POST /creators/{creator_id}/findwork/interpret` gated like Find Work search and calling the shared `interpret()`
    - _Requirements: 8.1, 8.3, 4.1, 9.1_
  - [x] 5.2 Add the directory catalog and routes for Find Creators and Network
    - Reuse the creator catalog with each surface's own permission gates and a Name_Guard lookup on creator name and handle
    - Add `/organizations/{org_id}/directory/interpret` and the creator-side network route
    - _Requirements: 8.1, 8.3, 4.1, 9.1_
  - [x]* 5.3 Write a hybrid ranking test against the real search modules
    - **Property 10: Ranking filters never exclude**
    - **Validates: Requirements 9.6, 9.7**
  - [x]* 5.4 Write integration tests for the new routes
    - Each route uses only its own catalog and permissions; Find Work picks `events` for an event prompt
    - _Requirements: 8.3, 4.1_

- [ ] 6. Integrate the API into the web app
  - [x] 6.1 Create `features/creator-search/useAiSearch.js`
    - `interpret(prompt)` through the existing `api()` helper; return `{q, filters, preferred}` or `null` on any failure (including 404 and 429); never throw to the UI
    - _Requirements: 1.1, 2.5, 10.5_
  - [x] 6.2 Wire the Discover search bar submit to the interpreter
    - Keep one input and one submit; no new button, toggle or label
    - Write `q`, filters and `preferred` into the page's normal filter object; on `null` set only `q` to the typed text
    - Block duplicate submits and reuse the existing loading state
    - _Requirements: 1.1, 1.2, 1.4, 2.5, 2.6, 5.1, 5.5, 9.7, 10.4, 10.7_
  - [x] 6.3 Wire the same submit handler into Find Creators, Network, Find Work briefs and Find Work events
    - Share `useAiSearch(surfaceUrl)` across the pages
    - _Requirements: 8.4, 10.7_
  - [x] 6.4 Make interpreted filters behave like manual ones
    - Show them through the existing active-filter chips with no AI marker, no unmatched or empty notices and no ranking-specific style
    - Removing or editing a chip or panel filter removes it from `preferred`
    - Keep `intent` out of rendered output; confirm no search endpoint response includes a method field
    - _Requirements: 5.2, 5.3, 5.4, 5.6, 5.7, 9.8, 9.9, 9.10, 10.1, 10.2, 10.3, 10.6_
  - [x]* 6.5 Write property tests for filter chips with fast-check
    - **Property 6: One chip per applied filter**
    - **Validates: Requirements 5.2**
    - **Property 7: Removing a chip removes only that filter**
    - **Validates: Requirements 5.3**
  - [ ]* 6.6 Write component tests that no search method is disclosed
    - For keyword, filters, hybrid, failed and empty interpretations assert the rendered page has no extra text, badge or notice compared with a manual search
    - _Requirements: 1.4, 2.5, 5.6, 5.7, 10.1, 10.4, 10.5_

- [x] 7. Final checkpoint
  - Run the API and web test suites once, confirm existing keyword search tests still pass, and update `.kiro/context/features-status.md` and `architecture.md`.
  - _Requirements: 1.2_

## Notes

- Tasks marked `*` are optional but recommended.
- Built, with these differences from the plan: see "As built" in design.md. Tasks 1.4 (manual script) and 6.6 (component tests) were not built; the web helpers are covered by `apps/web/tests/ai-search.test.mjs` instead.
- Put the real OpenRouter key only in `.env`. Never commit it or use it in tests.
- Brand-side event and brief management lists are out of scope and can be a later phase.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "3.1", "3.2"] },
    { "id": 2, "tasks": ["1.3", "1.4", "3.3"] },
    { "id": 3, "tasks": ["2", "3.4"] },
    { "id": 4, "tasks": ["3.5", "3.6", "3.7", "3.8", "3.11"] },
    { "id": 5, "tasks": ["3.9", "3.10", "3.12", "3.13"] },
    { "id": 6, "tasks": ["4"] },
    { "id": 7, "tasks": ["5.1", "5.2", "6.1"] },
    { "id": 8, "tasks": ["5.3", "5.4", "6.2"] },
    { "id": 9, "tasks": ["6.3", "6.4"] },
    { "id": 10, "tasks": ["6.5", "6.6"] },
    { "id": 11, "tasks": ["7"] }
  ]
}
```
