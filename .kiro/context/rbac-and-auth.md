# RBAC and authentication

## Sign-in
- Real accounts: Neon Managed Better Auth. Web uses `VITE_NEON_AUTH_URL`; API verifies signature, algorithm, expiry, issuer, audience, subject. Issuer and audience are the Auth URL origin; JWKS must be HTTPS. Derived from `NEON_AUTH_BASE_URL` unless overridden.
- `GET /api/v1/account` returns server-resolved identity and workspace scopes. `POST /api/v1/account/onboard` accepts only a new workspace name and persona, reads the trusted `neon_auth.user` row from the same DB, cannot claim existing orgs.
- Staff: created by an admin, sign in through the API (username/password), per D5, D6, D12. Migration `0007_staff_accounts`.
- Demo: see overview.md. Demo tokens rejected when `DEMO_AUTH` off or `APP_ENV=production`; `demo:` subjects rejected on Neon tokens.
- OAuth callback: `<frontend-origin>/start?next=<encoded-internal-path>`. No OAuth secrets in VITE vars.
- A valid provider session alone is not an application identity; the 503 seen earlier meant backend JWT settings missing or non-HTTPS JWKS.

## Engine
- `modules/rbac/engine.py`: `require_org(...)`, `require_creator(...)` with constants from `keys.py`. Keys have four parts: `org.<module>.<feature>.<action>` and `creator.<...>`. Old three-part keys (`brand.x.y`) are mapped by `legacy.py` and not in the tree.
- Catalog tables (migration `0005`): `permissions` (side `org` or `creator`, risk 0 to 4, scopes, kinds, owner_only, requires_step_up), `permission_dependencies`, `permission_conflicts` (separation of duty), `permission_conditions`. `org_role_permissions.condition_key` is a FK.
- `organizations.kind` is `brand` or `agency` (migration `0006`). Keys invalid for the kind are refused even for the owner. Owner gets every key valid for the kind.
- Effective permissions: `GET /me/permissions?workspace={id}` returns scope, branch_id, condition_key, requires_flag, limit_kind, requires_step_up, `via` (owner, role, override). For UI menus and locked buttons only; every action is still checked on the server. 404 if no workspace access.
- Deny overrides win. Unsupported conditional or override grants are denied conservatively in messaging.
- Creator side: owner plus managers (scheduler, negotiator, operator presets, or custom roles). Creator-only actions are not delegable (D13); a composite FK keeps them out of manager roles. Per-deal grants carry `deal_id`. Manager actions that need the creator's approval return 202 ("Ask me first" queue).
- Company side: roles are custom rows (D3), plus branch scoping, approval limits (`approval_policy`), branch budgets. Seeded system roles were replaced by custom-only roles (migration `0006`, "zero roles").

## Messaging access
Only active participants with matching org/creator membership and live grants. Finance has no inbox, viewer is read-only, scheduler has no chat, negotiator and operator chat only as assigned managers. Notes are party-only and never in message responses. Privileged read, handoff in follow-up work.

## Step-up
Signing, funding, releases, disputes, role changes and payout changes need a single-use proof (`step_up_events`). Demo issues it from `/api/v1/demo/step-up`.

## Web side
`apps/web/src/lib/perms.js` and `scope.js`; gates `B/A/C` in `App.jsx` take a key list and a page name; `pages/shared/Gate.jsx`.

- Demo mode in deployed builds (2026-12-27): `VITE_DEMO_MODE=true` at build time now switches the web app to the persona picker in production too (`apps/web/src/auth.js`). The API still needs `DEMO_AUTH=true`, `DEMO_AUTH_SECRET` and no `APP_ENV=production`, plus a migrated and seeded DB. Neon DB in `.env` was at migration 0003 of 30 on 2026-12-27.
