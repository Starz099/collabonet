# Workspace APIs

Use the Neon Auth bearer token on requests to `/api/v1`. Finish account onboarding
through `POST /api/v1/account/onboard` before using the workspace endpoints.
FastAPI exposes request schemas and interactive endpoint documentation at `/docs`.

## Users and organizations

| Method and path | Behavior |
| --- | --- |
| `GET /users/me` | Return the signed-in user's identity and preferences. |
| `PATCH /users/me` | Update name, display name, locale, or time zone. |
| `GET /organizations` | List the user's organizations and active role assignments. |
| `GET /organizations/{org_id}` | Return organization profile information. |
| `PATCH /organizations/{org_id}` | Update the organization profile with an organization-wide portfolio grant. |
| `GET /organizations/{org_id}/branches` | List branches visible to the member. |
| `GET /organizations/{org_id}/members` | List active team members under the organization or selected branch scope. |

## Creator profiles and discovery

| Method and path | Behavior |
| --- | --- |
| `GET /creators/genres` | List the genre reference catalog. |
| `GET /creators/{creator_id}/profile` | Read the media kit as its owner or an authorized manager. |
| `PATCH /creators/{creator_id}/profile` | Update media kit details, genres, and portfolio links. The creator controls discovery visibility. |
| `PATCH /creators/{creator_id}/rates` | Update the creator's rate card or private floor. |
| `GET /organizations/{org_id}/creators` | Search discoverable creators by keyword, genre, city, platform, and minimum followers. The response includes the organization's outreach status and a next-page offset. |
| `GET /organizations/{org_id}/creators/{creator_id}` | Read a discoverable media kit. Rate bands and exact shared rates follow the caller's role and relationship. |

The signed-in web app exposes discovery at `/brand/discover` and the media kit
editor at `/creator/profile`. Discovery shows active creators who have enabled
visibility. Platform metrics come from existing PostgreSQL records. The rate
floor is accessible to the creator through their own profile endpoint.

## Outreach and invitations

| Method and path | Behavior |
| --- | --- |
| `GET /organizations/{org_id}/outreach/{creator_id}` | Read the brand's relationship status. |
| `POST /organizations/{org_id}/outreach/{creator_id}/claim` | Acquire or refresh a soft claim. Send an empty object to use the assigned branch. |
| `DELETE /organizations/{org_id}/outreach/{creator_id}/claim` | Release an idle claim owned by the caller. |
| `GET/POST /organizations/{org_id}/outreach/{creator_id}/handoff-requests` | List or request owner contact, handoff, campaign delegation, or availability tracking. |
| `POST /organizations/{org_id}/outreach/{creator_id}/handoff-requests/{request_id}/decision` | Record a decision by the current owner. Approved handoffs update the relationship's primary contact. |
| `GET/POST /organizations/{org_id}/invitations` | List invitations within the caller's scope or send an invitation for an existing brief or event. |
| `POST /organizations/{org_id}/invitations/{invitation_id}/withdraw` | Withdraw an open invitation. |
| `GET /creators/{creator_id}/invitations` | List invitations visible to the creator or manager. |
| `POST /creators/{creator_id}/invitations/{invitation_id}/respond` | Accept or decline. Acceptance opens or reuses the parties' inbox conversation. |

An invitation specifies `creator_id`, `target` (`brief` or `event`),
`campaign_id`, and an optional `message`. Invitations expire after seven days.
Sending enforces campaign availability, branch access, relationship ownership or
delegation, and the organization's configured decline cooldown. Availability
requests expose their current status when read.

## Deals, contracts, and deliverables

| Method and path | Behavior |
| --- | --- |
| `GET/POST /organizations/{org_id}/deals` | List accessible deals or open a deal from an accepted `invitation_id`. |
| `GET /creators/{creator_id}/deals` | List the creator's deals. |
| `GET /deals/{deal_id}` | Read the deal overview. |
| `GET/POST /deals/{deal_id}/contracts` | List visible versions or draft a contract with terms, milestones, and deliverables. |
| `GET /deals/{deal_id}/contracts/{version_id}` | Read terms, signatures, changes, and the content hash for confirmation. |
| `POST /deals/{deal_id}/contracts/{version_id}/{action}` | Send, request changes, decide internal approval, accept, sign, or withdraw. Action names are `send`, `request-changes`, `internal-approval`, `accept`, `sign`, and `withdraw`. |
| `GET /deals/{deal_id}/deliverables` | List the deliverables from the signed contract. |
| `GET/POST /deals/{deal_id}/deliverables/{deliverable_id}/submissions` | List submissions or submit an HTTP(S) link and optional note. |
| `POST /deals/{deal_id}/deliverables/{deliverable_id}/submissions/{submission_id}/review` | Approve the latest submission or request changes with comments. |

Send requires a usable primary payout account. Where internal approvals are
enabled, a drafter with a capped approval grant needs approval from a different
authorized member before sending over that cap.

Acceptance and each signature require a trusted, successful, unexpired
step-up event for that particular contract version and action. Submit its ID,
the current `content_hash`, and the signing or accepting `party`. The
authentication integration must issue these events in `step_up_events` with
`entity_type='contract_version'`, `entity_id` set to the version ID, and
`purpose='contract_acceptance'` or `'contract_signature'` as applicable. Proofs
are usable once and within ten minutes of issue. A brand signature requires
an authorized signatory. Contracts above the first brand signer's limit
require a different second signatory.

Signing records a snapshot and moves the deal to `pending_funding`. The
protected hold must be established before execution starts. Deliverable
approval makes a finished milestone ready for release. Funding and releases
are handled by the payment workflow.

## Verification

Run the API suite against a disposable instance or test branch configured through
`TEST_DATABASE_URL`, as described in the [README](../README.md). The workspace
suite exercises both permissions and PostgreSQL changes through authenticated
HTTP requests. Run `node --test apps/web/tests/*.test.mjs` for web unit tests.
The Playwright flow in `apps/web/tests/auth_browser.py` also exercises saving a
profile, reloading it, and finding it through signed-in discovery.
