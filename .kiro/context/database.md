# Database

PostgreSQL 16/17 on Neon. 111 base tables, 11 views, 87 enums, 66 triggers in the original design (`docs/design/sql/01..16`, `install.sql`); app migrations then extend it.

## Where things live
- Original design SQL: `docs/design/sql/` (01 types, 02 identity, 03 org/RBAC, 04 creator, 05 briefs/events, 06 outreach, 07 invites/network, 08 chat, 09 deals/contracts, 10 execution/payments, 11 disputes/reviews, 12 calendar/notifications/audit, 13 rules triggers, 14 views, 15 state_transitions seed, 16 roles/permissions seed). ERD: `docs/design/erd.md`. Rule-to-table map: `docs/design/rules-traceability.md`. 75 assertions in `docs/design/tests/rules_test.sql`.
- Application migrations: `apps/api/db/migrations/` run by `python -m db.migrate up` (`--test` for the test DB).

## Migration sequence (app)
| No. | Topic |
|---|---|
| 0001 | base schema (do not edit) |
| 0002 | reference genres (do not edit) |
| 0003 | messaging tables, external identity mapping |
| 0004 | optional invitation cooldown |
| 0005 | permission catalog (dependencies, conflicts, conditions; side `brand` renamed `org`) |
| 0006 | custom roles only, `organizations.kind` |
| 0007 | staff accounts |
| 0008 | creator team |
| 0009 | collision rules |
| 0010 | company ops |
| 0020 / 0021 | company settings and dashboard / notification routing |
| 0030 | deal room |
| 0040 | company discover, roster, inbox |
| 0050 | creator profile, find work |
| 0060 | creator deal room |
| 0070 / 0071 | configurable approval policy / review fixes |
| 0080 / 0081 | notification retries / retention |
| 0090 | discover search |
| 0100 | AI chat summary |
| 0101 | confidential contracts |
| 0110 / 0111 | negotiator deals / creator template deals |
| 0120 / 0121 / 0122 | agency representation / visibility / campaigns |
| 0130 | creator find work search (indexes, saved and recent searches, hidden brands, pitch templates, `application_work`, `waitlisted` status, `fn_registration_guard`) |
Numbers are not contiguous; use the next free number in the topic's decade, or after the highest.

## Seeds
`apps/api/db/seed.py` plus `seed_agency, seed_agency_campaigns, seed_creator_admin, seed_creator_team, seed_disputes, seed_roles, seed_staff, seed_team`. Browser write-flow tests change seed data; recreate DB and re-run migrate and seed afterwards.

## Gotchas
- A new enum value cannot be used in the same migration transaction. Compare `column::text` or use a lookup table.
- Rules prefer triggers and data tables over Python. Check `13_rules_triggers.sql` and `state_transitions` before adding Python rules.
- Immutable: signed contract versions, signatures, snapshots, audit_log, payment_ledger, privileged access log.
- Local DB container is `collabonet-db` on port 5433. Tests need a disposable DB (`TEST_DATABASE_URL`); never production.
