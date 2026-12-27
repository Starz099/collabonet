# Decisions (from flow-v3 section 2, docs/agency.md and docs/*)

Status: Agreed = product owner agreed; Assumed = planning assumption, not yet confirmed.

| # | Decision | Status |
|---|---|---|
| D1 | Two access systems: company side (brands, agencies) and creator side. No third system | Agreed |
| D2 | Agency is an `organizations` row with `kind='agency'` | Agreed |
| D3 | Brands, agencies, creators start with zero roles and build custom ones | Agreed |
| D4 | Owner is a field, not a role | Agreed |
| D5 | Employees join only via an admin creating a staff account (username, password, Gmail). No in-company requests | Agreed |
| D6 | Staff never set or change their own password; a permission controls it | Agreed |
| D7 | One company speaks to a creator and that creator's manager through one person. No collisions between employees or branches | Agreed |
| D8 | One active agency per creator, one agency staffer per creator | Agreed |
| D9 | Agency to creator is request and accept. Accepted staffer becomes the creator's manager | Agreed |
| D10 | Pre-launch, no real data. Demo data rebuilt with custom roles only | Agreed |
| D11 | Outside an agency campaign, brands see an agency manager only as "Manager for Creator". Inside a campaign both see the agency name. Agencies never read creator chats or payout details | Revised |
| D12 | Staff sign-in handled by the CollaboNet API (username + password hash), not Neon Auth | Assumed |
| D13 | Payout, tax, identity, security, raising/deciding disputes, submitting reviews, managing team, accepting agency requests are creator-only forever (`is_delegable=false`) | Assumed |
| D14 | Agency fees recorded and disclosed; paying them out is not in v1 | Assumed |
| D15 | Agency can run a campaign for a brand. It is not the contracting party and never receives creator payments | Revised |
| D16 | One owner per company in v1; ownership transfer supported | Assumed |
| D17 | Agencies see open briefs/events, can pitch on them, can approach a brand without a brief | Agreed |
| D18 | Brand and creator sign each deal, even if an agency sourced it. Money goes to creator. Agency fee settled outside platform. Delegated signing off on agency-sourced deals | Confirmed in `docs/agency.md` |
| D19 | Agency sees a represented creator's invites/deals/amounts only if creator enables each switch. Always sees deals it sourced | Assumed |
| D20 | Agency may invite a non-represented creator to one campaign with consent; no manager access | Assumed |
| D21 | Only the creator (never a manager) can agree to be put forward by an agency | Assumed |
| D22 | A creator represented by one agency cannot be put forward by another | Assumed |

## Database design principles (docs/design/README.md)
1. Parties are organizations and creators, not people. Employees appear as owner, signer, approver, releaser.
2. Tenant safety through composite keys `(org_id, id)`.
3. Deny by default, data-driven RBAC. Roles are rows.
4. Outreach lock is a partial unique index on `outreach_claims(org_id, creator_id) WHERE released_at IS NULL`; `fn_claim_creator()` is the entry point.
5. Acceptance gate is a trigger: chat opens only from an accepted invite/application, confirmed registration, or accepted collab request.
6. Money cannot move without proof: one-time step-up to sign, signatures + hold to activate, approved deliverable + second approver above limit to release. Ledger is append-only.
7. State machines are data (`state_transitions`).
8. Signed contracts, signatures, snapshots, audit log, ledger are immutable.

## Deviations from the design doc (built differently on purpose)
- Agency migrations are `0120/0121/0122`, not `0008/0009` (those numbers were already used).
- Agency deals keep `deals.source='brief'` and set `deals.source_mandate_id`. No new enum value, because PostgreSQL cannot use an enum value added in the same transaction. New constraints compare `column::text`.
- Thread index uses `WHERE agency_org_id IS NOT NULL`.
- Only the account lead pitches; lead changes via `PUT /organizations/{org}/brand-links/{link}/lead`. No delegation to colleagues.
- Agency numbers are DB rows, not code: `agency_rules` (request expiry 14d, decline cooldown 30d, approach cooldown 30d, campaign invite expiry 7d, brief invite expiry 14d), `agency_visibility_switches`, `agency_dashboard_metrics`, `agency_slot_stages`, `agency_notices`.
- Invitations expire after 7 days; decline cooldown is configured per organization.
- Do not edit migrations `0001` or `0002`. Add new numbered migrations.

## Security stances
- Never link Neon identity to a user by email; link by immutable subject through an admin workflow.
- Browsers never get direct DB access. Never accept trust settings (issuer, JWKS) from a request.
- File downloads need clean scan and live permission; signed URLs last 60 s. Pending uploads are copied to a new key before scanning.
- Agency reads never reuse creator or brand endpoints; chat, payout, tax, identity never selected in agency queries.

## Dates a user sets may not be in the past
- API: `modules/workspace/dates.py` (`not_past`, `day_not_past`, `changed_not_past`, 422, 60 s slack, 1 day slack for all-day or day-only values). Edits re-check only values the caller changed. Brief and event publish also refuse an already-passed deadline or start.
- Web: `apps/web/src/lib/dates.js` (`today`, `dayFromNow`, `nowLocal`, `isPastDay`, `isPastMoment`). Every `type="date"` or `datetime-local` that sets a future date has `min` and a submit guard. Filters (audit log, discover) stay free.
- Team access end dates use "tomorrow or later" (existing rule), everything else allows today.
- Related guards: dates more than 5 years ahead are refused; events last at most 14 days; applying after a brief deadline and joining a started event are refused; accepting applicants needs an open brief; contract milestones and rates must be above 0; contract due dates sit inside starts_on/ends_on; contract total may not exceed the source brief budget (same currency); reversed filter ranges give 422.

## AI search (typed text to filters)
- One endpoint per search: `POST .../interpret` for Discover, agency Find Creators, creator Network and Find Work (`apps/api/modules/ai_search/`). The model sees only the typed text and the filter names and allowed values; it never sees creators, briefs or events. Its JSON is checked by `sanitize.py` against the search's own pydantic model, option lists and permission tiers (advanced, rates). Company-private filters (relationship, ownership, lists, deals, hand-offs) are not offered.
- Three outcomes (`intent`): `keyword` (a name: no filters), `filters` (a description: filters only), `hybrid` (name in `q`, description as `preferred` filters that rank and never exclude). A typed exact name (creator, brand, brief or event title) or a single word skips the model.
- Every failure (switch off, no provider, provider error, unreadable reply, nothing usable) answers 200 with a keyword search of the typed text; the rate limit answers 429 and the web falls back the same way. The web shows nothing about how text was read: one search box, ordinary chips. The old client-side "Smart" toggle in Discover was removed.
- Provider reuses `AI_API_BASE_URL`/`AI_API_KEY`/`AI_MODEL` (chat summaries use them too); `AI_SEARCH_ENABLED=1` turns it on. Tunables are `ai_settings` rows `search_*` (migration 0132). Reply format is `json_object` plus the allowed values in the prompt, not strict JSON schema, because providers differ on schema support.
