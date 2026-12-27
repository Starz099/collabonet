# Architecture map

## API: `apps/api`
- `main.py`: loads env, CORS, `/health`, `/health/db`, cron endpoints (`/internal/jobs/ping`, `expire-access`, `outreach`; `frequent|hourly|daily` are dispatched by a catch-all registered last), then registers every router. Add new routers here.
- `core/security.py`: JWT verify (Neon JWKS), demo tokens, `subject()` dependency.
- `db/`: `migrate.py` (`python -m db.migrate up`, `--test`), `connection.py`, `sqlfile.py`, `migrations/*.sql`, `seed*.py` (`python -m db.seed`).
- `modules/`
  - `accounts/`: `/account`, `/account/onboard` (new verified identity creates its own workspace only).
  - `demo/`: demo sign-in and step-up.
  - `messaging/`: inbox. `router, service, repository, permissions, schemas, attachments, scan_worker` (HTTP polling via `/conversations/{id}/sync`, no websockets). `repository.connection()` is the shared DB connection helper.
  - `rbac/`: `engine.py` (`require_org`, `require_creator`), `keys.py` (catalog constants), `legacy.py` (old key mapping), `roles.py`, `role_router.py`, `creator_roles_router.py`, `router.py` (`/permissions`, `/me/permissions`).
  - `ai_search/`: typed text to search filters (`interpreter.py`, `sanitize.py`, `surfaces.py`, `routes.py`, `limits.py`); `modules/ai.py` is the shared OpenAI-compatible client.
  - `company/`: owner, dashboard, notifications, settings, audit log, retention, storage sweeper; `register.py` exposes `routers`.
  - `workspace/` (largest). Group by prefix:
    - creators and discovery: `creators, creator_profile, creator_rates, creator_findwork, findwork_routes, findwork_search, discover_search, discover_lists, directory_search, creator_drafts, creator_room, creator_team, creator_admin, manager_actions`
    - outreach and ownership: `outreach, outreach_jobs, handoffs, collisions, network`
    - deals: `deals, deal_room, deal_admin, contracts, contract_access, contract_extras, deliverables, deliverable_extras, payments, payment_extras, approvals, approval_policy, disputes, dispute_evidence, company_reviews`
    - company: `team, team_admin, staff, branches, roster, campaigns, brief_extras, event_extras, company_calendar, company_ops, company_portfolio, company_side, inbox, uploads, pdf`
    - agency: `agency, agency_talent, agency_creator, agency_visibility, agency_links, agency_pitches, agency_campaigns`
    - shared: `common.py, access.py, room_access.py, identity.py, schemas.py`
- `tests/`: pytest (see testing-and-ci.md).

## Web: `apps/web/src`
- `App.jsx`: all routes; wraps pages in `B` (brand), `A` (agency), `C` (creator) permission gates with key lists. `RequirePersona` guards `/brand`, `/agency`, `/creator`.
- `store.jsx`, `auth.js`, `AuthPanel.jsx`: client state and Neon auth.
- `pages/{brand,agency,creator,shared}`: thin page components. Shared: Calendar, Deals, DealWorkspace, Inbox, Gate.
- `features/`: logic and API hooks per area: `ai-search, account, agency, brand-agencies, briefs-events, collisions, company, company-ops, company-side, creator-profile, creator-search, creator-team, creators, deal-room, findwork, inbox-live, messaging, roster-live, team, workspace`. Find Work reads API shape directly (`features/findwork/useFindWork.js`).
- `components/`: `ui.jsx`, `bits.jsx`, `Shell.jsx`, `InviteFlow.jsx`, `TermsForm.jsx`, `discover/`, `inbox/`, `magicui/`, `watermelon-ui/`. `lib/`: `perms.js`, `scope.js`, `deal.js`, `discover.js`, `outreach.js`, `export.js`.
- Routes: `/start`, `/workspace`, `/messages`, `/{brand,creator,agency}/inbox`. Brand: dashboard, discover, briefs(/:id), events(/:id), roster, deals(/:id, /:id/dispute), calendar, portfolio, approvals, agencies, team, audit, settings. Agency: dashboard, find-creators, talent(/:creatorId), opportunities, brands, campaigns(/:id), team, branches, portfolio. Creator: dashboard, find-work/*, invites, network, deals, calendar, profile, team, agency, earnings, activity.

## Cron: `apps/cron/src/index.js`
One POST per trigger to `/internal/jobs/{frequent|hourly|daily}`. All logic stays in the API.

## Where to start for common tasks
- New endpoint: add to the right `modules/workspace/*.py`, gate with `require_org`/`require_creator` + a `keys.py` constant, register router in `main.py` if new file, add a migration if schema changes, add a pytest in `tests/`.
- New page: add `pages/...`, route and gate in `App.jsx`, hook in `features/<area>/`.
- New permission: migration inserting into `permissions` catalog, regenerate `keys.py` (test `test_rbac_engine.py` fails if they differ).
