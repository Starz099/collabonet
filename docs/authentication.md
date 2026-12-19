# Authentication and role access

## Why a signed-in user could not reach the inbox

The Neon SDK session and the application session were independent. The Google
callback returned to the home page, and the inbox offered another sign-in even
when the API returned HTTP 503. The old /start page hid the actual account behind
a demo role chooser. The screenshot error is emitted when backend JWT settings
are missing or the JWKS URL is not HTTPS; a valid provider session alone is not
an application identity.

## Setup on a staging branch first

1. Enable Managed Better Auth and Google social sign-in in Neon. Allow the actual
   frontend origin as a trusted domain; configure Google's OAuth client in Neon
   and use the callback URL shown by Neon. The app's callback is
   `<frontend-origin>/start?next=<encoded-internal-path>`. The SDK handles the
   provider flow and session; do not put OAuth secrets in VITE variables.
2. Set frontend build variables VITE_NEON_AUTH_URL (the trusted branch's Auth URL)
   and VITE_API_URL (the matching API origin). Rebuild the frontend.
3. On the API set DATABASE_URL (same branch/database as Auth), CORS_ORIGINS
   (frontend origin), NEON_AUTH_ISSUER, NEON_AUTH_AUDIENCE and NEON_AUTH_JWKS_URL.
   Obtain issuer, audience and HTTPS JWKS URL from the trusted provider configuration;
   do not accept these values from the request or paste access tokens into chat.
   The Render blueprint now declares the three missing settings, but deploying
   a source change does not fill them automatically.
4. Use the privileged, trusted administrator workflow to associate existing
   CollaboNet users with their immutable Neon subject. Verify the identity
   independently; never automatically link by email. Existing staff need an
   active membership/role or a verified manager assignment. New verified
   identities can create their own isolated brand or creator workspace on first
   login. Onboarding reads the trusted `neon_auth.user` row from the same database,
   not from the client; it cannot claim an existing organization or user.
5. Enable email verification in Neon. Confirm that the limited API database
   role can read the provider's identity fields needed for onboarding, and that
   it can access the application tables. Never grant browser clients direct
   database permissions for these tables.

Provider reference: https://neon.com/docs/auth/authentication-flow
and https://better-auth.com/docs/concepts/database

## Live access policy

- Server JWT verification requires a signature, allowed algorithm, expiry,
  issuer, audience and subject. GET /api/v1/account returns the server-resolved
  identity and assigned workspace scopes; POST /api/v1/account/onboard accepts
  only a new workspace name and persona. Account data cannot be self-assigned to
  an existing brand, creator, admin, manager or staff seat.
- Brand: owner, brand manager, branch manager, marketing, finance and viewer
  assignments are read from the database. Inbox write/read checks enforce
  current membership, branch, explicit participation, grants, denials and
  revocation. Finance has no inbox; viewer is read-only.
- Creator: owner, scheduler, negotiator and operator; scheduler has no chat;
  negotiator and operator can chat only as assigned managers. Creator-only
  rights (e.g. payout, identity) are never granted to managers. Custom roles
  use the same grant catalog; unsupported conditional/override grants are
  conservatively denied by messaging.
- Non-messaging routes use role-based gates and fail closed for real accounts:
  campaigns, events, deals, finance, team management, etc. are still demo
  reducers, not production APIs. No real user is impersonated as a sample role.
  Explicit VITE_ENABLE_DEMO=true enables sample mode only for a signed-out
  session. Dev without provider configuration also permits explicit demo mode.
- Brand onboarding creates a new owner role in a new org only. It does not
  grant signatory/funder flags; step-up-sensitive operations remain unavailable.
  Team/manager invitations and assignment management still need a trusted
  admin backend with step-up authentication and auditing.

## Tests

- `cd apps/api && python -m pytest` with disposable local TEST_DATABASE_URL.
- `node --test apps/web/tests/account.test.mjs`.
- `npm run build:web`.
- `apps/web/tests/auth_browser.py` is the local Playwright integration
  regression suite. It targets localhost Vite/API with test-only provider
  interception and a disposable database seeded with riya, cara, fiona and
  provider-only new. Set COLLABONET_LOCAL_TEST_TOKENS to a local JSON mapping
  those subjects to signed JWTs issued by a local test JWKS server, and set
  COLLABONET_TEST_CHROMIUM to a local Chromium executable if necessary.
  Never supply real user tokens or point the harness at production. The local
  browser test uses actual API endpoints and PostgreSQL; provider traffic is
  simulated, including Google callback navigation.

## Release gates

Local browser and DB tests are necessary but not sufficient for release. Verify
real Google OAuth trusted domains, email verification, provider subject mapping,
token claims, staging DB permissions, revoked users and actual session expiration.
No real provider credentials, deployment or production data were used for local
tests. MFA/step-up, role assignment UI, live non-messaging APIs, rate limits for
onboarding, and full cross-tenant integration are follow-up work. Don't disable
JWT verification to resolve an environment error.

## Watermelon Auth1 frontend

The shared sign-in and sign-up card is adapted from the Watermelon UI
`auth-01` registry item (https://registry.watermelon.sh/r/auth-01.json).
It uses existing Vite React JSX, CollaboNet's Tailwind tokens and UI primitives
rather than replacing the global styling with a new shadcn configuration.
It delegates credentials and social sign-in to the existing Neon Auth client;
no credentials are logged, and role resolution and deep-link return are unchanged.

Google is visible by default. Set `VITE_AUTH_SOCIAL_PROVIDERS=google,github,microsoft`
only after enabling the corresponding providers in the same Neon Auth environment.
An empty value hides social sign-in. GitHub and Microsoft require real staging
provider verification before being enabled for users. Forgot-password is not
displayed until a real password reset flow is available.

## Production redirect-loop recovery

Neon's official [Managed Better Auth verification guide](https://neon.com/docs/compute/functions/authentication)
derives the issuer from the **origin** of the Auth base URL (no `/neondb/auth`
suffix). The [Better Auth JWT guide](https://better-auth.com/docs/plugins/jwt)
explains the audience default and how it can be customized. Verify the actual
audience of a signed staging token; never turn off issuer, audience, expiry or
signature checks and never learn trust settings from an incoming token.

For the currently reported CollaboNet Neon branch, the public
`/neondb/auth/.well-known/jwks.json` endpoint returned HTTP 200 with an EdDSA
Ed25519 key; the generic `/neondb/auth/jwks` endpoint returned 404.
The expected issuer per Neon documentation is:
`https://ep-lively-fire-bifj79ov.neonauth.c-5.ap-southeast-1.aws.neon.tech`.
The audience must still be confirmed against a real token. Configure Render
with the trusted `NEON_AUTH_ISSUER`, `NEON_AUTH_AUDIENCE`, and
`NEON_AUTH_JWKS_URL` (the public endpoint above), or set the optional full
`NEON_AUTH_BASE_URL` and audience to derive issuer and JWKS defaults. Explicit
issuer/JWKS settings take precedence; remove an incorrect explicit override.
All configuration stays on the server. Rebuild the frontend if its
`VITE_NEON_AUTH_URL` differs from that Auth branch.

The exact production audience, authenticated subject mapping, and real
OAuth flow cannot be verified from public JWKS keys alone. In a trusted browser
session inspect the JWT payload locally, returning only `iss` and `aud` to
the operator (not the token or other claims). Confirm the values against
provider configuration before changing Render. Keep the backend and database
on the same branch as Neon Auth.

The frontend uses Neon Auth's provider-managed cookie and pinned SDK 0.9.0.
It bypasses the SDK's local session cache via its version-specific
`X-Force-Fetch` option and asks Better Auth to bypass its cookie cache for
account checks. The SDK itself consumes OAuth verifiers and manages cookies.
An API 401 is not a provider sign-out. Read requests renew their JWT once;
write requests are not automatically replayed. Tokens are cached only in
memory for at most 30 seconds and invalidated on identity change or logout.
A rejected account has no application privileges and automatic checks stop
until Retry account access (or explicit logout). Healthy sessions are checked
on focus and periodically, with coalescing and throttling. A provider outage
does not become a false login prompt. A confirmed absent provider session
does. Already issued JWTs remain valid until expiry unless separately revoked
by the provider; signing out clears local credentials, not every issued JWT.

API responses include stable diagnostic codes (for example
`token_issuer_mismatch`, `token_audience_mismatch`, `token_expired`,
`token_signature_invalid`). Logs contain codes only, not tokens or claims.
These codes support configuration troubleshooting without automatic fallback
to weaker verification. Tests use isolated Ed25519 keys and disposable
PostgreSQL, not production credentials.

Additional regression commands: `node --test apps/web/tests/*.test.mjs`
and `python -m pytest tests/test_security.py` from apps/api. The browser
harness also covers JWT renewal, persistent rejection, callback verifier,
reload, provider outage and confirmed session absence; its provider stub
does not prove actual browser third-party cookie compatibility.
