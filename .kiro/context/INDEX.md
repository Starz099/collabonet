# Context index (read this first, then only the file you need)

Purpose: replace repo-wide exploration. Read the one topic file that matches the task, then open the specific source files it names.
Do not run codebase-wide graphing, directory dumps, or read the 139 KB design doc in full.

| If the task is about | Read |
|---|---|
| What the product is, stack, how to run, env vars | [overview.md](overview.md) |
| Where code lives (API modules, web features, routes, naming) | [architecture.md](architecture.md) |
| Why something works the way it does (D1 to D22, deviations) | [decisions.md](decisions.md) |
| Permissions, roles, sign-in, demo auth | [rbac-and-auth.md](rbac-and-auth.md) |
| Tables, migrations, seeds, SQL rules | [database.md](database.md) |
| What is built, in what order, what is unfinished | [features-status.md](features-status.md) |
| Tests, CI, lint, how to verify | [testing-and-ci.md](testing-and-ci.md) |
| Theme tokens, the app shell, the tab system, page layout | [ui-shell-and-theme.md](ui-shell-and-theme.md) |

## Deep sources (open a section, never the whole file)
- Target design: `docs/md/markdown-new/collabonet-flow-v3.md` (sections: 2 decisions, 8 RBAC engine, 10/11 permission catalogs, 13 no-collision, 15/15A agency, 16 creator team, 23 API contract, 26 build checklist, 27 open questions). Use `Select-String '^## '` to find line numbers, then read a range.
- Built-state docs: `docs/agency.md`, `docs/authentication.md`, `docs/messaging.md`, `docs/workspace-api.md`, `docs/findwork-redesign-pr.md`, `docs/discover-creators-module.md`.
- Schema: `docs/design/README.md`, `docs/design/erd.md`, `docs/design/rules-traceability.md`.
- Hosting: `docs/context/free-tier-hosting.md`.

## Keeping this folder fresh
After finishing a feature, update the matching topic file (one or two lines) and the status table in `features-status.md`. Add new decisions to `decisions.md`. Context was generated from repo docs and git history through commit `ef5e54c` (2026-12-26); earlier chat transcripts were not available.
