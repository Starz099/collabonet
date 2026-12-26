# Backend user flows (demo personas)

Scope: brand, creator and agency flows against `apps/api`. AI and payment features are excluded (known broken).
Every path below is under `/api/v1`. `O` = organization id, `C` = creator id, both from the persona's `workspaces` list.
Run a flow with the `demo` fixture in `tests/test_demo_workspace.py`, or with a live API and `DEMO_AUTH=true`.

## 0. Demo sign-in (all roles)

1. `GET /demo/personas` lists seeded personas with `key`, `account_kind` and `workspaces` (id, side, role).
2. `POST /demo/session {"key": "<persona key>"}` returns a 60 minute bearer token. Unknown key gives 404.
3. Send `Authorization: Bearer <token>` on every later call. `GET /account` and `GET /me/permissions?workspace=<id>` return the workspace list and the caller's permission keys.
4. `POST /demo/step-up` records a single-use verification for sensitive actions (ownership transfer, role change).
5. Gate check: with `DEMO_AUTH` unset or `APP_ENV=production`, every `/demo/*` route returns 404 and demo tokens are rejected.

Personas used below: brand `olivia` (owner), `riya`, `fiona`, `bela`; creators `cara`, `arjun`, `dev`; agency `northwind`-style persona (verification is required for agency opportunities).

## 1. Brand

| Step | Call | Expected |
| --- | --- | --- |
| Home | `GET /organizations/O/dashboard`, `GET /organizations/O/setup-checklist` | counts and checklist items |
| Feed stand-in | `GET /organizations/O/opportunities` is agency-only. For brands the home feed is the dashboard plus `GET /organizations/O/notifications`. There is no `/feed` route. | 200 |
| Messaging | `GET /organizations/O/threads`, `GET /conversations`, `GET/POST /conversations/{tid}/messages`, `POST /conversations/{tid}/read`, `GET /conversations/{tid}/sync` | 200, 201 on post |
| Connections | `GET /organizations/O/relationships`, `GET/POST /organizations/O/invitations`, `POST /organizations/O/invitations/{id}/withdraw` | 200 |
| Discover | `GET /organizations/O/discover/config`, `/discover/filters`, `GET /organizations/O/creators`, `POST /organizations/O/discover/compare`, `GET/POST /organizations/O/saved-searches` | 200 |
| Briefs | `POST /organizations/O/briefs`, `PUT /briefs/{id}`, `PUT /briefs/{id}/audience`, `POST /briefs/{id}/publish`, `GET /briefs/{id}/applicants`, `POST /briefs/{id}/close` | 200/201 |
| Events | `POST /organizations/O/events`, `PATCH /events/{id}`, `POST /events/{id}/publish`, `GET /events/{id}/invitees`, `POST /events/{id}/cancel` | 200/201 |
| Deal room | `GET /organizations/O/deals`, `GET /deals/{id}`, `GET/POST /deals/{id}/contracts`, `POST /deals/{id}/contracts/{version}/send`, `.../accept`, `.../sign` (needs step-up) | 200 |
| Team | `GET /organizations/O/team`, `GET /organizations/O/members`, `POST /team/members/{id}/role`, `POST /members/{id}/suspend`, `POST /staff` | 200; role change needs step-up |
| Branches | `GET/POST /organizations/O/branches`, `PATCH /branches/{id}`, `POST /branches/{id}/archive`, `GET /organizations/O/budgets` | 200/201 |
| Settings | `GET/PATCH /organizations/O/settings`, `PUT /settings/notifications`, `GET /organizations/O/owner`, `GET /organizations/O/audit-log` | 200; owner and audit are owner/permission gated (404 otherwise) |
| Notifications | `GET /organizations/O/notifications`, `GET /notifications/unread-count`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | 200 |

## 2. Creator

| Step | Call | Expected |
| --- | --- | --- |
| Home | `GET /account`, `GET /creators/C/opportunities`, `GET /creators/C/opportunities/options` | 200 (the opportunities list is the creator feed) |
| Find work | `GET /creators/C/opportunities/briefs/{id}`, `PUT/DELETE /creators/C/saved-briefs/{id}`, `GET/POST /creators/C/findwork/searches`, `GET /findwork/searches/alerts`, `PUT /findwork/dismissed/{brief}` | 200 |
| Events | `GET /creators/C/opportunities/events/{id}`, `POST /creators/C/events/{id}/join`, `/leave`, `GET /creators/C/registrations` | 200 |
| Messaging | `GET /conversations`, `GET/POST /conversations/{tid}/messages`, `POST /conversations/{tid}/attachments/upload-url` | 200 |
| Connections | `GET /creators/C/invitations`, `POST /creators/C/invitations/{id}/respond`, `GET /creators/C/network`, `GET /creators/C/network/directory`, `GET/POST /creators/C/collab-drafts` | 200 |
| Applications | `GET /creators/C/applications` | 200, empty for most seeded creators |
| Deal room | `GET /creators/C/deals`, `GET /deals/{id}`, contract `accept`/`sign` with step-up | 200 |
| Team (managers) | `GET /creators/C/roles`, `GET /creators/C/managers`, `GET /me/manager-invites`, `GET /creators/C/manager-actions` | 200 |
| Settings | `GET/PATCH /users/me`, `PATCH /creators/C/settings`, `GET /creators/C/media`, `PUT /creators/C/media/{kind}` | 200 |
| Notifications | No creator notification routes exist (only `/organizations/O/notifications`). See gaps. | n/a |

## 3. Agency

| Step | Call | Expected |
| --- | --- | --- |
| Home | `GET /organizations/O/agency/dashboard` | 200 for agency orgs, 404 for brands |
| Opportunities | `GET /organizations/O/opportunities`, `/opportunities/events`, `/opportunities/{brief}/matches`, `PUT/DELETE /opportunities/{brief}/save` | 200; 403 until the agency is verified |
| Roster | `GET /organizations/O/roster`, `GET /organizations/O/talent/roster`, `PUT /roster/C/tags`, `POST /roster/C/notes`, `POST /roster/C/end` | 200 |
| Talent search | `GET /organizations/O/talent/...`, `GET /organizations/O/agency-requests`, `GET /organizations/O/agency-links` | 200 |
| Brand links | `GET /organizations/O/brands`, `GET /organizations/O/brand-links`, `GET /organizations/O/pitches` | 200 |
| Messaging, deals, team, branches, settings, notifications | same as brand section | 200 |

## 4. Cross-role checks

- A token for one workspace must get 404 (`Resource unavailable`) on another workspace's `O`/`C`.
- Brand-only routes called by a creator, and agency-only routes called by a brand, return 404.
- No token returns 401 on every route except `/health`, `/health/db` and the gated `/demo/*` routes.

## 5. Simulation results (all 26 demo personas, first workspace each, every parameter-free GET)

1548 GET calls. 697 returned data, 394 returned an empty list or zero counts, 362 returned 404, 90 returned 422, 5 returned 403, **0 returned 5xx**.

- 404: permission or side mismatch (for example a branch manager asking for `/owner`, a brand asking for `/agency/dashboard`). Expected behavior.
- 422: `GET /me/permissions` without the required `workspace` query. Expected.
- 403: `brands`, `opportunities`, `opportunities/events` for an unverified agency. Expected.
- Empty by seed, not by bug: most creator lists (`applications`, `calendar`, `saved-briefs`, `findwork/*`, `registrations`, `portfolio-consents`), org `handoff-requests`, `reassignments`, `saved-searches`, `notifications` for several personas.

## 6. Gaps found

| Item | Detail |
| --- | --- |
| `POST /organizations/{org_id}/team/invites` | Documented in `docs/workspace-api.md` but no route exists. The doc now says so. Members are added through `POST /organizations/{org_id}/staff`. |
| `/feed` | No route and no doc defines one. The dashboard, opportunities lists and notifications act as the feed. |
| Real step-up | `POST /demo/step-up` is the only writer of `step_up_events`. Production has no way to create a proof, so step-up gated actions cannot complete there. |
| Creator notifications | Notification routes exist only under `/organizations/{org_id}`. A creator has no inbox endpoint. |`n| Stub routes | No route body is `pass`, `NotImplemented` or TODO. Two empty top-level files (`attachments.py`, `scan_worker.py`) were removed. |
