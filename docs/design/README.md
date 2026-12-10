# CollaboNet database design (PostgreSQL)

Schema for the "real real flow" Notion document (`../source/`). 111 tables, 11 views, 87 enum types,
66 triggers. Tested on PostgreSQL 16.

## Layout

```
docs/
  source/                     original zip + extracted Notion markdown
  design/
    README.md                 this file
    erd.md                    Mermaid ER diagrams per domain
    rules-traceability.md     every rule in the doc -> table / constraint / trigger, assumptions, app-only rules
    sql/                      install with: psql -v ON_ERROR_STOP=1 -d collabonet -f install.sql
    tests/rules_test.sql      75 assertions (rolls back, leaves no data)
```

## Install and test

```bash
createdb collabonet
cd docs/design/sql && psql -v ON_ERROR_STOP=1 -d collabonet -f install.sql
cd .. && psql -v ON_ERROR_STOP=1 -d collabonet -f tests/rules_test.sql    # prints ALL RULE TESTS PASSED
```

## Modules

| File | Domain | Tables |
|---|---|---|
| `01_extensions_types.sql` | Extensions, domains (`money_amount`, `currency_code`, ...), all enum types, helper functions | |
| `02_identity_security.sql` | Accounts, devices, sessions, factors (biometric), step-up proofs, files, verification | `users`, `platform_staff`, `files`, `user_devices`, `auth_factors`, `user_sessions`, `step_up_events`, `verification_records`, `verification_documents` |
| `03_brand_org_rbac.sql` | Brand organization, branches, customizable RBAC, limits, approvals | `permissions`, `organizations`, `org_branches`, `org_settings`, `org_members`, `org_roles`, `org_role_permissions`, `org_member_roles`, `org_member_authority`, `org_member_permission_overrides`, `org_member_invites`, `branch_budgets`, `approval_requests`, `reassignment_queue`, `org_portfolio_*`, `org_payment_methods` |
| `04_creator_profile_manager.sql` | Creator Media Kit, rates, payout, managers, creator RBAC | `creators`, `genres`, `creator_*` (platforms, audience, portfolio, rates, private settings, tax, payout accounts, roles, role permissions, managers, manager overrides), `access_requests` |
| `05_briefs_events.sql` | Briefs and events | `briefs`, `brief_*`, `events`, `event_*` |
| `06_outreach_ownership.sql` | One brand, one voice | `outreach_claims`, `outreach_claim_transfers`, `outreach_handoff_requests`, `outreach_delegations`, `outreach_cooldowns`, `outreach_watchers`, `brand_creator_relationships` |
| `07_invites_applications_network.sql` | Invites, applications, walk-in registrations, creator network | `invitation_batches`, `invitations`, `applications`, `event_registrations`, `creator_connections`, `collab_requests`, `collaborations` |
| `08_chat.sql` | Inbox | `chat_threads`, `chat_thread_origins`, `chat_participants`, `chat_messages`, `chat_message_attachments`, `chat_read_state`, `chat_ai_summaries`, `chat_internal_notes`, `thread_privileged_access` |
| `09_deals_contracts.sql` | Deal workspace, contract, signatures | `deals`, `deal_participants`, `contract_versions`, `contract_clauses`, `contract_milestones`, `contract_deliverables`, `contract_change_requests`, `contract_change_request_items`, `contract_signatures`, `contract_snapshots` |
| `10_execution_payments.sql` | Deliverables, protected hold, release, refund, ledger | `milestones`, `deliverables`, `deliverable_submissions`, `deliverable_submission_files`, `deliverable_reviews`, `payment_holds`, `payment_releases`, `payment_refunds`, `payment_ledger` |
| `11_disputes_reviews.sql` | AI mediator + panel, two-way reviews | `disputes`, `dispute_evidence`, `dispute_ai_assessments`, `dispute_party_responses`, `dispute_panel_members`, `dispute_resolutions`, `review_cycles`, `reviews`, `review_ratings`, `platform_feedback`, `staff_conduct_reports` |
| `12_calendar_notifications_audit.sql` | Calendar, notifications, escalations, risk alerts, audit, exports | `calendar_entries`, `notifications`, `notification_*`, `escalations`, `risk_alerts`, `audit_log`, `data_exports` |
| `13_rules_triggers.sql` | Business rules inside the database | `state_transitions` + triggers and functions |
| `14_views.sql` | Read models | 11 views |
| `15_seed_state_transitions.sql` | Every state diagram in the doc as data | |
| `16_seed_roles_permissions.sql` | Permission catalog, 6 brand system roles, 3 creator manager presets | |

## Key design decisions

1. **Parties are organizations and creators, not people.** `deals.org_id` and `deals.creator_id` are the parties. Employees appear as `owner_member_id`, signers, approvers, releasers, each recorded with role and capacity.
2. **Tenant safety by composite keys.** Org-scoped tables reference `(org_id, id)` of members, branches, briefs and events. A row cannot reference another organization's data.
3. **Deny by default, data-driven RBAC.** `permissions` is the catalog. Brand roles and creator manager roles are rows, so custom roles need no code change. Each 🟡 in the matrix is a column on the grant (`scope`, `condition_key`, `requires_flag`, `limit_kind`). Creator-only actions are `is_delegable = false` and a composite FK keeps them out of every manager role.
4. **The atomic outreach lock is an index.** A partial unique index on `outreach_claims(org_id, creator_id) WHERE released_at IS NULL` decides the winner; `fn_claim_creator()` is the supported entry point.
5. **The acceptance gate is a trigger.** `chat_thread_origins` accepts only an accepted invite or application, a confirmed registration, or an accepted collab request.
6. **Money cannot move without proof.** Signing needs a one-time step-up proof, activation needs signatures plus a hold, release needs an approved deliverable, a second approver above the releaser's limit, and the payee fixed at signing. The ledger is append-only.
7. **State machines are data.** `state_transitions` holds every status diagram from the doc; one trigger function enforces all of them.
8. **Immutability.** Signed contract versions and their children, signatures, snapshots, audit log, ledger and privileged-access log cannot be updated or deleted.

See `rules-traceability.md` for the full mapping and the list of rules that stay in the application or in scheduled jobs.
