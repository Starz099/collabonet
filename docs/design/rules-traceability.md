# Traceability: Notion doc -> schema

Every rule in `docs/source/real real flow ... .md` and where the database holds it.
"DB" means enforced by a constraint, unique index or trigger and covered by `tests/rules_test.sql`.
"App" means the rule needs context the database does not have (time, a payment provider, a UI) and is listed in the last section.

## Section 1: Design principles

| # | Principle | Where | How |
|---|---|---|---|
| 1 | One spine | `deals` links `source_brief_id / source_event_id / source_invitation_id / source_application_id / source_registration_id`, `thread_id` | One row ties the source, chat, contract, deliverables, payments, reviews |
| 2 | Invite or apply, then talk | `chat_thread_origins` + `fn_thread_origin_guard` | **DB.** A thread origin is refused unless the invitation/application is `accepted`, the registration is `confirmed`, or the collab request is `accepted` |
| 3 | One Deal record | `deals`, `deal_participants`, `contract_*`, `milestones`, `deliverables`, `payment_*`, `disputes`, `review_cycles`, `audit_log.deal_id` | Every tab of the workspace is a child of `deals` |
| 4 | Money follows proof | `fn_deal_guard`, `fn_payment_release_guard`, `payment_releases` CHECKs | **DB.** Active needs signatures and a hold. Release needs an approved deliverable. Hold cannot exceed the contract total. Release cannot exceed the hold |
| 5 | No dead ends | `disputes`, `dispute_*`, state machines | Every state has a legal exit in `state_transitions` |
| 6 | Two-way trust | `review_cycles.revealed_at`, `reviews`, `v_public_reviews`, `fn_reveal_due_reviews()` | **DB.** Reviews are visible only after the cycle is revealed (both submitted, or window closed) |
| 7 | Context never re-typed | `fn_deal_materialize`, `briefs` / `events` -> `contract_*` | Live milestones and deliverables are copied from the signed contract by trigger |
| 8 | Organizations act, people are accountable | `deals.org_id`, `org_members`, `audit_log` | Deals have no employee owner column that carries the party. `owner_member_id` is the accountable contact, the party is `org_id` |
| 9 | One brand, one voice | `outreach_claims`, `uq_one_live_claim`, `fn_claim_creator`, `fn_invitation_guard`, `uq_thread_brand_creator` | **DB.** One live claim per (org, creator). One thread per (org, creator). Sending needs the claim |
| 10 | Least privilege, split duties | `permissions`, `org_role_permissions`, `org_member_authority`, `approval_requests` CHECK, `payment_releases` CHECKs | **DB** for release/sign/approval separation. Role checks use `v_org_member_permissions` |
| 11 | The creator holds the keys | `creator_private_settings`, `creator_payout_accounts`, `permissions.is_delegable`, `creator_role_permissions` FK | **DB.** Creator-only permissions cannot be inserted into any manager role |
| 12 | Customizable RBAC | `org_roles` (org_id set), `org_role_permissions`, `org_member_permission_overrides`, `creator_roles`, `creator_role_permissions`, `creator_manager_overrides` | Both sides create custom roles from the same permission catalog |
| 13 | Biometric signs | `auth_factors` (`webauthn_biometric`), `step_up_events`, `contract_signatures.step_up_event_id`, `fn_signature_guard` | **DB.** A signature needs a fresh successful step-up by the same user, usable once |
| 14 | Export for disputes | `data_exports` (`dispute_pack`, `chat`, `deal_contract`), `user_sessions`, request timestamps on `invitations` / `applications` | `includes` JSON lists contract, chat, request timestamps, connection log. `authorized_as` records that chat export was done by an Owner |

## Section 3: Organizations, roles, access

| Rule | Where |
|---|---|
| Brand = organization with branches | `organizations`, `org_branches` |
| Roles Owner, Brand Manager, Branch Manager, Marketing, Finance, Viewer, custom | `org_roles` (system rows have `org_id` NULL, custom rows carry `org_id`) |
| Role scope: org-wide, one branch, or either | `org_roles.scope_rule` + `fn_org_member_role_guard` (**DB**) |
| One person, different roles in different branches | `org_member_roles` (many rows per member, each with `branch_id`) |
| Join by invite from Owner / Brand Manager / Branch Manager | `org_member_invites` |
| Flags and limits (Authorized Signatory, Funder, approval, signing, release, spend limit) | `org_member_authority` |
| Who sees what: Media Kit public, chip only cross-branch, chat/rates deal participants, audit log scoped | `v_outreach_chip` (no rates), `deal_participants`, `chat_participants`, `access_requests`; row filters are the app's job |
| Creator contact details never shown | Stored only in `users`; no table exposes them. All contact via `chat_*` |
| Creator side: owner and managers, scope presets Scheduler / Negotiator / Operator | `creators.owner_user_id`, `creator_managers`, `creator_roles` (3 seeded presets, cumulative) |
| Toggles: payment amounts, earnings, dispute details, delegated signing with cap, Ask me first | `creator.payments.view_amounts`, `creator.earnings.view`, `creator.disputes.view_details` as `creator_manager_overrides`; `creator_managers.delegated_signing_*`, `ask_me_first` |
| Never visible to a manager | Rows in `permissions` with `is_delegable = false`; data in `creator_private_settings`, `creator_payout_accounts`, `creator_tax_details`, `verification_*`, `platform_feedback` |
| Multiple managers, each with own scope | `creator_managers` has many rows per creator |
| 🔒 hidden items with Request access | `access_requests` (party = creator) |

## Section 4: Permission matrix

Seeded in `sql/16_seed_roles_permissions.sql`: 33 brand permissions, 35 creator permissions, 120 brand role grants, 33 creator preset grants.
Each 🟡 cell becomes columns on the grant:

| Matrix note | Column |
|---|---|
| 1 Brand Manager cannot touch Owners or grant above own role | `condition_key = cannot_touch_owners_or_grant_above_own_role`; `org_roles.rank` for "above" |
| 2 Branch Manager manages Marketing/Viewer in own branch | `scope = branch`, `condition_key = marketing_and_viewer_members_of_own_branch_only` |
| 3 Inside the branch budget | `limit_kind = budget` |
| 4 Everyone passes the outreach check | `brand.outreach.claim_invite` has no bypass: the check is `fn_invitation_guard`, not a role |
| 5 Within the brief's budget cap | `condition_key = within_brief_budget_cap` + CHECK on `briefs` (above cap needs `approval_request_id`) |
| 6 Up to approval limit, else internal approval | `limit_kind = approval`; `contract_versions.requires_internal_approval` + `fn_contract_version_guard` (**DB**) |
| 7 Authorized Signatory flag + signing limit, second signatory above | `requires_flag = authorized_signatory`, `limit_kind = signing`; `fn_signature_guard`, `fn_contract_version_guard` (**DB**) |
| 8 Funder flag | `requires_flag = funder` |
| 9 Release limit, second approver above | `limit_kind = release`; `fn_payment_release_guard` sets `requires_second_approval` automatically (**DB**) |

Not in the matrix, so denied: every row that has no grant. Marketing has no `events.publish` (section 9 says hosting an event needs Branch Manager or above; the matrix row groups it with briefs, so this is the stricter reading).

## Section 5: Outreach ownership

| Rule | Where |
|---|---|
| 1 Lock per brand and creator | `uq_one_live_claim` partial unique index (**DB**) |
| 2 Claim before you write, 30 min soft claim | `outreach_claims.claim_expires_at`, `org_settings.claim_lock_minutes`, `fn_claim_creator`; CHECK `invitations.claim_id` required unless `held`/`withdrawn` |
| 3 First valid claim wins, atomic, never queued | `fn_claim_creator` returns `granted = false` plus the owner; the loser is not stored |
| 4 One creator, one thread, one contact | `uq_thread_brand_creator`, `chat_participants.is_primary_contact` (unique per thread) |
| 5 Ask owner / handoff / delegation / notify me | `outreach_handoff_requests.kind` |
| 6 Handoff needs consent, 24h escalation, force reassignment, all logged | `outreach_handoff_requests` (`current_level`, `due_at`), `outreach_claim_transfers`, `escalations`, `audit_log` |
| 7 Delegation per campaign | `outreach_delegations` (exactly one of brief/event); `fn_invitation_guard` accepts a delegate only for that brief/event |
| 8 Release triggers | `claim_release_reason` enum. `fn_invitation_after` (expired, withdrawn, rejected), `fn_deal_closed_release_claim` (deal done), `last_owner_activity_at` + `inactivity_warning_sent_at` (7 days, warning on 5), `reassignment_queue` (offboarding). Preferred contact for 90 days: `brand_creator_relationships.preferred_contact_until` |
| 9 Cooldown after decline, same brief, application never blocked | `outreach_cooldowns`, created by `fn_invitation_after`; `fn_invitation_guard` blocks re-invite; `applications` has no cooldown check (**DB**, tested) |
| 10 Inbound never blocked, owner becomes watcher | `outreach_watchers`; `applications` / `event_registrations` have no claim requirement |
| 11 Bulk invites check everyone | `invitation_batches`; each row is its own `invitations` row with its own check and `held` status for conflicts |
| 12 Conflict stays internal | No creator-facing table references claims, handoffs or cooldowns |
| Claim lifecycle diagram | `state_transitions` machine `claim`; `available` = no live row; `cooldown` = `outreach_cooldowns` |
| Discover chips | `v_outreach_chip` (available, being contacted, engaged, worked with before, cooling down) |

## Section 6: Flaws and safeguards

| Flaw | Safeguard in schema |
|---|---|
| B1 duplicate outreach | See section 5 |
| B2 cross-branch leakage | Branch-scoped keys on every table (`branch_id`), `scope = branch` grants, chip view shows owner + branch only, `access_requests` with `valid_until` required when approved |
| B3 one person does everything | Separate permissions for draft, sign, hold, approve, release. CHECKs: second approver differs from releaser and approver. `risk_alerts.repeat_pair_rising_amounts` |
| B4 wrong person binds company | `org_member_authority.is_authorized_signatory`, `signing_limit`, `contract_signatures.authority_snapshot`, second signatory (**DB**) |
| B5 escalation and lockout | `org_roles.rank`, `step_up_event_id` on role changes, `valid_until` for time-boxed roles, `fn_assert_owner_remains` (at least one active Owner, **DB**), `v_org_owner_health` for the "two Owners" rule |
| B6 employee leaves | `org_members.status/suspended_at/removed_at`, `user_sessions.revoked_*`, `reassignment_queue`, `data_exports` (roster export logged, rate limited by `org_settings.roster_export_daily_limit`) |
| B7 stalled deals | `deals.owner_member_id` + `backup_owner_member_id`, `escalations`, `deals.response_window_hours` (copied from contract), dispute reason `unresponsive` |
| B8 shared logins | `org_members` unique (org, user), `work_email_verified_at`, `users.mfa_required`, `user_devices`, `user_sessions` |
| B9 reviews turn personal | `reviews.author_*` never exposed by `v_public_reviews`; review subject is org + branch; `staff_conduct_reports` |
| C1 fake manager | Only the creator invites (`creator_managers.invited_by_user_id`); `status = active` requires `verified_at`; `verification_records` kind identity for managers; `revoked_at` ends the manager; `v_creator_manager_permissions` drops revoked managers |
| C2 manager diverts money | `creator_payout_accounts` (48h `usable_from`, step-up, third party needs explicit naming), payee stored on `contract_versions` and locked on `deals`; releases bound by composite FK to `deals(id, payee_payout_account_id)`; delegated signing off by default with cap; `ask_me_first` |
| C3 transparency set wrong | `creator_roles` presets + `creator_manager_overrides` (per item, per deal, expiry) + `access_requests` |
| C4 two voices | `chat_participants.label`, `chat_messages.capacity`, `creator_private_settings.routing_mode`, `chat_threads.routing_mode` |
| C5 one manager, many creators | `user_sessions.acting_as_creator_id`, `applications.submitted_via_manager_id`, `v_brief_manager_overlap` |
| C6 manager relationship ends | Revoke keeps rows (`revoked_at`); deals and threads belong to the creator, not the manager |
| C7 non-delegable actions | `permissions.is_delegable = false` + composite FK (**DB**) |
| X1 accountability | `audit_log` (append-only trigger, actor, capacity, role snapshot, on behalf of, device, IP) |
| X2 UI-only checks | Deny by default: no grant row, no access. Triggers enforce money and signing regardless of API |
| X3 roles change mid-deal | `contract_signatures.authority_snapshot`; signed versions immutable; removed owner goes to `reassignment_queue` |
| X4 notification overload | `notifications.routed_reason`, `notification_preferences` |
| X5 heavy for small brands | `org_settings.approvals_enabled` default false; solo org = one Owner with all flags |

## Sections 9 to 11: Engage, events, briefs

| Rule | Where |
|---|---|
| Three ways in, one gate | `invitations`, `applications`, `event_registrations`, `collab_requests` -> `chat_thread_origins` |
| Invite / application lifecycle | `state_transitions` machines `invitation`, `application`; `invitations.status` includes `held` for the outreach check |
| Walk-in vs invite-only | `events.mode`; `fn_registration_guard`: invite-only needs an accepted invitation for the same event; walk-in needs status `published` |
| Walk-in criteria, verified creators | `events.verified_creators_only`, `min_followers` (checked against `creator_platforms`) |
| Capacity, approval, full / published flip | `events.capacity`, `requires_approval`, `fn_registration_guard` (row lock + count), `fn_registration_after` |
| Paid participation attaches a deal | `deals.source_event_id`, `source_registration_id`, `events.is_paid` |
| Event status diagram | machine `event`; `fn_event_cancelled` cancels registrations and expires invites |
| Brief fields, owner, branch, cap, approval | `briefs`, `brief_deliverables`, `brief_platforms`, `brief_genres`, `approval_request_id` |
| Brief status diagram, close behavior | machine `brief`; `fn_brief_closed` rejects open applications, expires invites |
| Applicants + invitees list with chips | `applications` + `invitations` per `brief_id` |

## Section 12: Chat

`chat_threads` (one per org + creator, plus creator-creator), `chat_thread_origins` (banner + gate), `chat_participants` (labels, role, branch, primary contact), `chat_messages` (`capacity` marks "Manager, on behalf of Creator"; text, attachments, voice notes via `files.duration_seconds`), `chat_ai_summaries`, `chat_internal_notes` (per side), `chat_read_state`, `thread_privileged_access` (logged Owner/BM reads), `data_exports` (chat export by Owners only, recorded in `authorized_as`).

## Section 13: Deal workspace and contract

| Tab / rule | Where |
|---|---|
| Overview, People and Access | `deals`, `deal_participants` (owner, backup, approver, signatory, funder, manager, watcher) |
| Contract versions, field-level diff, change requests with resolve | `contract_versions`, `contract_change_requests`, `contract_change_request_items` |
| Internal approval above drafter limit | `contract_versions.requires_internal_approval`, `approval_request_id`; cannot reach `sent` without an approved request (**DB**) |
| Signature pad, who signed in what capacity | `contract_signatures` (`capacity`, `signature_file_id`, `authority_snapshot`, `auth_method`) |
| Locked signed snapshot | `contract_snapshots` (append-only), signed version immutable, child rows locked |
| Activation rule | `deals` CHECKs + `fn_deal_guard` (signed + hold) |
| Terms: deliverables with dates, milestones and split, revision rounds, acceptance criteria, dispute clause, parties and payee | `contract_deliverables`, `contract_milestones`, `revision_rounds_included`, `acceptance_criteria`, `ai_mediation_clause`, `dispute_clause_text`, `payee_payout_account_id` |
| Milestone amounts add up to total, every deliverable linked | `fn_contract_content_error` on send and sign (**DB**) |
| "Protected payment hold", not escrow | Table `payment_holds`; no "escrow" naming |

## Sections 14 and 15: Execution, payment, dispute

| Rule | Where |
|---|---|
| Only creator side submits, only brand side approves | `deliverable_submissions.submitted_by_user_id / submitted_via_manager_id`, `deliverable_reviews.reviewer_member_id` (org member). Role check is the app's |
| Approve and release are separate | `deliverables.approved_by_member_id` vs `payment_releases.requested_by_member_id`; snapshot `approved_deliverable_by_member_id` must match (**DB**) |
| Second approver above release limit | `requires_second_approval` computed by trigger; CHECKs on second approver (**DB**) |
| Funds only to named payee | Composite FK (**DB**) |
| Deliverable status diagram | machine `deliverable` |
| Revision rounds cannot loop forever | `revisions_used <= rounds_included` CHECK; counter incremented by `fn_deliverable_guard` |
| Funding status diagram | machine `funding`; `payment_holds.status`; `payment_ledger`; `v_deal_balances` |
| Dispute reasons | `dispute_reason`; `fn_dispute_guard` checks rounds used / deadline passed |
| Who can raise / confirm / accept | `disputes.requested_by_user_id` + `confirmed_by_user_id`, `dispute_party_responses.decided_by_user_id`, `brand.disputes.*` and `creator.disputes.*` permissions |
| Freeze on raise | `fn_dispute_freeze`: deal `disputed`, funding `frozen`, holds `frozen`, deliverable `disputed` |
| Evidence window | `disputes.evidence_*`, `fn_dispute_evidence_guard` |
| AI mediator: scores both sides, recommendation, confidence, inputs | `dispute_ai_assessments` |
| Both accept -> auto apply, else human panel, panel final | `dispute_party_responses`, `dispute_panel_members`, `dispute_resolutions.decided_via`; machine `dispute` |
| Feedback after resolution | `review_cycles` opened for the deal |

## Sections 16 to 19 (referenced, not present in the file)

The Notion export ends in the middle of section 15 and has no sections 2 or 16 to 19. They are designed from how the text refers to them:
Reviews (16) -> `review_cycles`, `reviews`, `review_ratings`, `platform_feedback`.
Calendar (17) -> `calendar_entries` (system rows keyed by `source_ref`, manual rows by Scheduler).
Company Portfolio (18) -> `organizations` profile columns, `org_portfolio_sections`, `org_portfolio_media`.
Notifications (19) -> `notifications`, `notification_deliveries`, `notification_preferences`, `escalations`.
Roster (7) -> `brand_creator_relationships`. Media Kit -> `creators`, `creator_platforms`, `creator_audience_breakdown`, `creator_portfolio_items`, `creator_rates`. Verification -> `verification_records`, `verification_documents`.
Please send the missing sections if they exist; they may add columns.

## Assumptions made

1. `deal_source = 'collab'` has an optional `source_collab_request_id`. In the doc, collab requests are creator to creator, and a deal always has a brand party, so this is only used when a brand-sponsored deal grows out of a creator collaboration.
2. A contract needs at least one milestone. A single payment is one milestone for 100% of the total.
3. Many deliverables may release one milestone; the milestone is releasable when all of its deliverables are approved (checked by the app when it creates the release; the DB checks each release has an approved deliverable).
4. `org_member_authority` limits: `NULL` = unlimited (Owners), `0` = no authority. Amounts are in `organizations.base_currency`; the schema has no FX conversion, and `deals.currency` must equal contract, hold and release currency.
5. "Minimum two Owners" is reported by `v_org_owner_health` and enforced by the app, because a solo brand starts with one (X5). The database guarantees at least one active Owner.
6. No platform fee is modeled; the doc does not mention one.
7. The "confidence high and amount under limit" threshold for auto-offering the AI outcome is a platform setting. `dispute_ai_assessments.auto_eligible` stores the result of that check at the time.

## Enforced by the application or a scheduler (cannot be a constraint)

- Role checks per request using `v_org_member_permissions`, `v_creator_manager_permissions` and the grant columns. Deny when no row.
- "Cannot grant above own role", "Brand Manager cannot touch Owners": compare `org_roles.rank` in the service layer.
- Jobs: expire soft claims (`claim_expires_at`), owner inactivity warning (day 5) and release (day 7), invitation expiry, handoff escalation after 24h, flip `creator_payout_accounts.status` out of `cooling_off`, close walk-in events to `live` / `ended`, `fn_reveal_due_reviews()`.
- Moving money through the payment provider and writing `payment_ledger` rows; applying a dispute outcome (the DB only allows `dispute_resolution` releases from a frozen hold).
- Creating calendar entries when a deal becomes Active.
- Row-level filtering of chat internal notes by `side`, and of any column a manager must not see.
- Encrypting `tax_id_encrypted`, `auth_factors.secret_encrypted`.
