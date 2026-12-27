# Feature status (from git history and docs)

| Date | Commit | What |
|---|---|---|
| 2026-12-10 | 4f942d8..3dcf2d3 | Init, Cloudflare config, React 19/Vite 8, migration and seeding tools, Neon auth panel, DB schema docs, routes and navigation |
| 2026-12-10/11 | bf764d4, 81f9fd9, 7a8ec7c | Inbox UI, calendar add task, Discover Creators full redesign (`docs/discover-creators-module.md`) |
| 2026-12-20 | 088d25d..85cd389 | Persistent messaging over HTTP polling, brand and creator inboxes (`docs/messaging.md`) |
| 2026-12-20 | ae8e2a9, be5e25e | Auth v2, Neon session restoration and bounded JWT renewal (`docs/authentication.md`) |
| 2026-12-24 | 15bf743 | Neon managed auth integration refined |
| 2026-12-25 | 793fd3c, 5d26e36 | API implemented over the whole DB (`docs/workspace-api.md`) |
| 2026-12-25 | e449de8 | Phases 0, 1, 2 (flow-v3 build checklist) |
| 2026-12-26 | 849d00f | Phases 3 and 4: role builder, zero-role workspaces |
| 2026-12-26 | f34d020 | Phases 5 and 6: branches, employees, creator roles and managers |
| 2026-12-26 | bcf7ee3 | Phases 10 to 13: agency representation, visibility, campaigns, demo walkthrough (`docs/agency.md`) |
| 2026-12-26 | ef5e54c | Find Work redesign, brief publishing fix (`docs/findwork-redesign-pr.md`) |
| 2026-12-26 | uncommitted | Isolated Tailwind v4 / shadcn-style design-system seed in `apps/web/src/design-system/`; not yet imported by the app |

Phases 7 to 9 of the flow-v3 build checklist are not named in any commit message. Before assuming they are done or missing, read section 26 of `docs/md/markdown-new/collabonet-flow-v3.md` and grep tests/migrations for the topic.

## Known open items
- Messaging: staff privileged reads and handover endpoints; cross-device draft sync; server-wide search; receipt aggregation; durable outbox dispatcher; external notification delivery; per-IP rate limits; reconnect stress tests; live R2 and ClamAV staging verification; retention and moderation policies need approval.
- Find Work: push notifications off (`module_limits.findwork_alert_push = 0`); no creator notification centre page; `shortlisted_at` wording needs product-owner confirmation; "Pays at least my rate" is approximate; rails need a 960 px content width (app shell 240 px sidebar and `max-w-6xl` limit it).
- Agency: D18 confirmed; D19 to D22 still assumed; only the lead can pitch.
- Auth: `org.passwords.*` keys not seeded in the first catalog pass; production SMTP must be configured in Neon; production Google OAuth needs own credentials.
- Hosting: Render free sleeps when idle, so cron pings also act as keep-alive; see `docs/context/free-tier-hosting.md` sections 8 to 10 for decisions and upgrade triggers.
- Open questions list: flow-v3 section 27.

## Measured facts (Find Work)
Worst INP 56 ms; 204 cards scroll at 59 fps; one 12-item page of 254 briefs with facets in 156 ms locally; Find Work chunk 86 kB (28 kB gzip).

- Brand Home stat tiles (eatures/company/StatTiles.jsx): counts load from /deals, /applications, /approvals; click re-fetches and opens a dialog list.

Notification bell is top right in every workspace (2026-12-27): creators use `/api/v1/creators/{id}/notifications` (`modules/company/notifications.py`). New test not run locally (no pytest/Postgres).

- Brief create/edit forms load platforms (GET /brief-options) and genres (GET /creators/genres) from the API; no hardcoded lists in `lib/data.js`. `useBriefOptions` fills missing keys with empty lists, so an API without `platforms` no longer blanks /brand/briefs.
- `safeLink` (features/company/api.js) now allows `/agency/...`; before, agency dashboard tiles and their list rows lost their links. Fixed mojibake dash and dot in `MetricTiles.jsx`.

- AI search (branch `feat/ai-search-assistant`): API `modules/ai_search/`, web `features/ai-search/`, `lib/aiSearch.js`; tests `apps/api/tests/test_ai_search.py`, `apps/web/tests/ai-search.test.mjs`. Not verified with a real OpenRouter key yet; set `AI_*` and `AI_SEARCH_ENABLED=1` in `.env`.
