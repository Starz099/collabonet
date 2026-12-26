# Agencies (phases 10 to 13)

Design source: `docs/md/markdown-new/collabonet-flow-v3.md`, sections 15 and 15A. This file records what was built and where it
differs from the design doc.

## Decision confirmed (D18)

The brand signs the contract and pays the creator. The agency is named on the deal as its source, with its fee terms. The fee is
settled outside the platform and the platform keeps the record. The agency never signs, and delegated signing is off on any deal an
agency sourced.

## Differences from the design doc

| Design doc | Built | Why |
|---|---|---|
| Migrations `0008` and `0009` | `0120_agency_representation`, `0121_agency_visibility`, `0122_agency_campaigns` | `0008` and `0009` were already used by the creator team and collision rules |
| `deal_source` gets `'agency'` | Agency deals keep `source = 'brief'` and set `deals.source_mandate_id` | The existing source check stays intact. A new enum value cannot be used in the migration transaction |
| Thread index `WHERE thread_type = 'brand_agency'` | `WHERE agency_org_id IS NOT NULL` | PostgreSQL rejects an enum value added in the same transaction. All new constraints compare `column::text` instead |
| Account lead may delegate to a colleague | Only the lead pitches. The lead can be changed with `PUT /organizations/{org}/brand-links/{link}/lead` | Delegation is not in the task list. A colleague is refused by name |

## What lives in the database

Nothing below is hard-coded in Python: day counts (`agency_rules`: request expiry 14, decline cooldown 30, approach cooldown 30,
campaign invite expiry 7, brief invite expiry 14), switch wording (`agency_visibility_switches`), dashboard numbers
(`agency_dashboard_metrics`), campaign stage labels (`agency_slot_stages`), and the deal banners (`agency_notices`). Agency
verification is `organizations.verification_status`; the demo seed marks Talent Desk verified and Northwind Talent pending.

## API

Routers: `agency.py` (dashboard), `agency_talent.py`, `agency_creator.py`, `agency_visibility.py`, `agency_links.py`,
`agency_pitches.py`, `agency_campaigns.py` in `apps/api/modules/workspace/`. Agency reads never reuse the creator or brand
endpoints. Conventions as in the design doc: 404 no access, 403 account or verification problem, 409 a plain sentence, 422 invalid
input.

* Representation: talent search, requests, withdraw, roster, swap, end (`/organizations/{org}/talent/...`,
  `/creators/{id}/agency...`, `/representations/{id}/...`). A staffer who is suspended or removed loses creator access in the same
  statement (trigger `trg_agency_staffer_left`).
* Visibility: `PUT /creators/{id}/agency-visibility` and the agency reads `/organizations/{org}/talent/{creator}/opportunities` and
  `/deals`. Chat, payout, tax and identity are not selected by any query.
* Campaigns: opportunities, brands and approaches, pitches, brief invitations, brief audience, fee changes, creator slots, proposals,
  mandates (`/mandates/{id}/end`). Approving a proposal takes the claim, opens the chat thread and creates the deal in one transaction.

## Demo story (python -m db.seed)

* Talent Desk (owner Max) is verified. Nisha is represented by Pranav. Dev has a request waiting. Maya declined five days ago (cooldown).
* Lumen accepted Talent Desk. Their chat thread exists. Max is the account lead, Olivia the contact.
* Festive Sparkle Campaign: Talent Desk holds an active mandate (creator pays 10%). Nisha agreed and is proposed to Lumen. Esha has an
  invite waiting for her answer.
* Cara is open to agencies and not represented. Propose Max to her from Find Creators.

## Checks

* `ruff check .` and `python -m pytest` in `apps/api` (CI does both).
* `node --test apps/web/tests/*.test.mjs` and `npm run build:web` (CI does both).
* `apps/web/tests/agency_e2e_browser.py` walks brand, agency and creators through the story in four browser windows and checks a
  375 px screen for chat, approvals and the deal room. It changes data, so reseed afterwards.
