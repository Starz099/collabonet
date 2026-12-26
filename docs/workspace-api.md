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

## Permission catalog

| Method and path | Behavior |
| --- | --- |
| `GET /permissions?side=org&kind=brand` | Any signed-in account. Return the catalog as a module → feature → action tree, in catalog order. `side` is `org` or `creator`. `kind` (`brand` or `agency`) is optional and only allowed with `side=org`; it keeps the keys valid for that company kind. Each action lists `risk` (0–4), `scopes`, `kinds`, `owner_only`, `requires_step_up` and the keys it `requires`. The old three-part keys (`brand.x.y`, `creator.x.y`) are not in the tree. |
| `GET /me/permissions?workspace={id}` | The caller's effective permissions in one company or creator workspace, as new keys. A company entry has `scope`, `branch_id`, `condition_key`, `requires_flag`, `limit_kind`, `requires_step_up` and `via` (`owner`, `role` or `override`); a creator entry has `deal_id` for per-deal grants. The owner gets every key valid for the company kind. Deny overrides are applied. Use it for menus and locked buttons only: every action is still checked by the API. 404 when the caller has no access to the workspace. |

The API checks permissions with `require_org()` and `require_creator()` in `modules/rbac/engine.py`, always with a
constant from `modules/rbac/keys.py`. Until custom roles replace the system roles, grants on the old keys still count
for the new keys listed in `modules/rbac/legacy.py`. Migration `0006` adds `organizations.kind` (`brand` by default);
keys not valid for the company kind are refused, even for the owner.

Migration `0005` holds the catalog. It renames the permission side `brand` to `org` (chat participant sides keep `brand`)
and adds `permission_dependencies`, `permission_conflicts` (separation-of-duty warnings) and `permission_conditions`.
`org_role_permissions.condition_key` is now a foreign key to `permission_conditions`. `org.passwords.*` keys are not
seeded yet.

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

## Disputes and reviews

| Method and path | Behavior |
| --- | --- |
| `POST /deals/{deal_id}/disputes` | Raise a dispute on an active deal once a deadline is missed or the included revision rounds are used. The creator, an Owner or a Brand Manager raise it directly with a `dispute_action` step-up proof, which freezes the funds and opens a 72 hour evidence window. A Branch Manager or the deal's Marketing owner creates a request that an Owner or Brand Manager confirms from the Approvals queue. |
| `POST /deals/{deal_id}/disputes/{dispute_id}/evidence` | Add a statement while the evidence window is open. An Operator manager may prepare evidence for the creator. |
| `POST /deals/{deal_id}/disputes/{dispute_id}/close-evidence` | Close the window and run the rules-based mediator. A confident recommendation under 3,00,000 goes to both parties; otherwise the dispute goes to the review panel. |
| `POST /deals/{deal_id}/disputes/{dispute_id}/responses` | Accept or reject the recommendation (step-up required). Two acceptances apply the outcome: the frozen hold is paid out and refunded accordingly and the deal completes. A rejection sends the dispute to the panel. |
| `POST /demo/disputes/{dispute_id}/panel-decision` | Demo only: records the seeded panel reviewer's decision and applies it. |
| `POST /deals/{deal_id}/reviews` | Submit the brand or creator review of a completed deal. Reviews stay hidden from the other side until both are in or the window closes. |

`GET /deals/{deal_id}/workspace` includes the current `dispute` and the `reviews` of the deal, limited to what the
caller may see. Dispute confirmations appear in `GET /organizations/{org_id}/approvals` with `subject_type` `dispute`.

## Team administration

| Method and path | Behavior |
| --- | --- |
| `GET /organizations/{org_id}/team` | Members with their system role and custom roles, pending invites, the organization's custom roles and the reassignment queue. |
| `POST /organizations/{org_id}/team/invites` | **Not implemented.** Members currently join through `POST /organizations/{org_id}/staff` (company-created staff accounts). |
| `POST /organizations/{org_id}/team/members/{member_id}/role` | Change a member's system role, or give a custom role on top of Viewer. |
| `POST /organizations/{org_id}/team/members/{member_id}/offboard` | Suspend a member and queue their creator relationships and open deals for reassignment. |
| `POST /organizations/{org_id}/team/roles` | Create a custom role from brand permissions. |
| `POST /organizations/{org_id}/outreach/{creator_id}/reassign` | Owners and Brand Managers move a creator relationship, its open deals and the primary chat contact to another member. |

Every write needs a `role_change` (or, for reassignment, `owner_change`) step-up proof. Nobody grants a role above
their own, only an Owner changes an Owner, an organization keeps at least one active Owner, and Branch Managers manage
Marketing and Viewer members of their own branch.

## Creator administration

| Method and path | Behavior |
| --- | --- |
| `POST /creators/{creator_id}/managers` | Invite a manager by email with a preset. |
| `PATCH /creators/{creator_id}/managers/{manager_id}` | Also turns the payment amounts, earnings and dispute details toggles on or off. |
| `POST /creators/{creator_id}/payout-account` | Replace the primary payout account (step-up required). The new account starts a 48 hour cooling-off; signed deals keep their payee. |
| `GET/POST /creators/{creator_id}/access-requests` | A manager asks the creator for access to a locked item; the creator sees every request, a manager only their own. |

## Verification

Run the API suite against a disposable instance or test branch configured through
`TEST_DATABASE_URL`, as described in the [README](../README.md). The workspace
suite exercises both permissions and PostgreSQL changes through authenticated
HTTP requests. Run `node --test apps/web/tests/*.test.mjs` for web unit tests.
The Playwright flow in `apps/web/tests/auth_browser.py` also exercises saving a
profile, reloading it, and finding it through signed-in discovery.
