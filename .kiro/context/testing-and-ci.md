# Testing and CI

## Commands
| What | Command | Where |
|---|---|---|
| API lint | `ruff check .` | `apps/api` |
| API tests (all) | `python -m pytest` | `apps/api` (needs `TEST_DATABASE_URL`, disposable Postgres with pgcrypto, citext, pg_trgm, btree_gist) |
| One API test | `python -m pytest tests/test_agency_campaigns.py -q` | `apps/api` |
| Web unit tests | `node --test apps/web/tests/*.test.mjs` | repo root |
| Web build | `npm run build:web` | repo root |
| SQL rules | `psql -v ON_ERROR_STOP=1 -d collabonet -f docs/design/tests/rules_test.sql` | prints ALL RULE TESTS PASSED |
| Browser e2e | `apps/web/tests/*_browser.py` (`agency_e2e_browser.py`, `demo_flows_browser.py`, `bt_*.py`) | Playwright and Chromium; writes data, so reseed after |

## CI
`.github/workflows/messaging-ci.yml`: `npm ci`, node tests, `npm run build:web`, `pip install -r apps/api/requirements-dev.txt`, `ruff check .`, `python -m pytest`. `scan-files.yml` runs the file scanner.

## Test file map (apps/api/tests)
accounts, agency_basics, agency_campaigns, agency_visibility, ai_summary, api, approval_routing, collisions, company_center, company_ops, company_side, confidential_contracts, creator_admin, creator_deal_room, creator_findwork_search, creator_profile_findwork, creator_team, deal_room, demo_workspace, discover_search, disputes_reviews, messaging, migrate, notification_delivery, owner_drafts, permission_catalog, rbac_engine, reference_data, reported_bugs, retention, review_fixes, rules, scan_worker, security, seed, sqlfile, staff_branches, storage_sweeper, team_admin, workspace, zero_roles. Fixtures in `conftest.py`.

## Working rules
- Run the targeted test file after a change; run the full suite once at the end.
- `test_rbac_engine.py` fails if `keys.py` and the catalog differ.
- Never point tests at the production database.
- Last recorded full-suite result for messaging era: 52 tests passed on PostgreSQL 17.12. Suite is larger now; do not quote that number.

- Backend flows and simulation: docs/testing/user-flows-backend.md. Known failing (payments, excluded): test_confidential_contracts.py::test_dashboard_sums_audit_log_and_export_do_not_leak (funds_held 4000 vs 10000). Seeded releases are all paid, so company-close blockers are held_funds and open_disputes only.

- Full API suite on local Postgres 18 (`cn-test-pg`, use `apps/api/.venv`): 387 passed, 9 failed, ~17 min. The 9 also fail on commit dccf86b (payments/seed-paid, payout account, attachment preview URL).

- Agents: never use Start-Sleep or fixed waits over 60 s. Run the full suite in the foreground with a long timeout, or poll at most every 60 s / Wait-Process on the pytest PID.
