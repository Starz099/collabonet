# CollaboNet: Current State Review (v2)

**Reviewed commit:** `5d26e36` ("implementation of API in all DB")
**Type:** read-only source review, plus a run of the web unit tests.
**Companion:** [Application flow, Revision 3](../markdown-new/collabonet-flow-v3.md)

**Not verified:** API tests were not run (they need a disposable PostgreSQL database). No browser testing, no penetration testing, no check of the deployed services. Findings about exploitability come from reading the code and were not reproduced against a running system.

---

## 1. Verdict

CollaboNet is a working, API-backed application, much further along than the previous review says. Its access control is server-side and reasonably careful. It is **not yet able to deliver the product you describe**: custom roles are partial and in one case unsafe, nobody can join a team, agencies do not exist, and protected actions cannot be completed by a real (non-demo) account.

### Top findings

| # | Severity | Finding |
|---|---|---|
| 1 | 🔴 Critical | Step-up proofs can only be created in demo mode |
| 2 | 🟠 High | A custom role can contain permissions its author does not have |
| 3 | 🟠 High | Custom roles cannot be narrow: they include Viewer, apply company-wide scope, and only one can be held |
| 4 | 🟠 High | No endpoint accepts a team or manager invite |
| 5 | 🟠 High | Missing management APIs: branches, role edit and archive, creator roles |

---

## 2. The previous review, claim by claim

It examined commit `7a8ec7c`. Much has changed.

| Claim | Now | Evidence |
|---|---|---|
| API has only 3 routes | ❌ False | 123 router endpoints plus 3 in `apps/api/main.py` |
| No authentication dependency | ❌ False | `core/security.py` verifies JWTs. `modules/workspace/access.py` evaluates grants |
| `store.jsx` is ~839 lines of localStorage logic | ❌ False | 124 lines, loads from the API |
| `perms.js` allows by default | ✅ True, advisory only | `apps/web/src/lib/perms.js` lines 241 and 272. The server re-checks |
| `TODAY` hard-coded to 2026-12-10 | ❌ False | `lib/data.js` uses the current date |
| No GitHub Actions | ❌ False | `.github/workflows/messaging-ci.yml` |
| Discover uses 7 hard-coded creators | ❌ False | Loaded from `GET /organizations/{org}/creators`. Saved searches and lists are still local |
| AuthPanel separate from app identity | ❌ Mostly false | `AccountPage.jsx` uses it in the real account flow |
| Users can freely switch personas | 🟡 Partly | Only in demo mode, and the API signs the token |
| `.agents` and `.kiro` duplicate skills | ✅ True | Both folders hold the same skill names |
| README outdated | 🟡 Partly | The endpoint table lists only health and cron routes |
| No row-level security | ✅ True | No `ROW LEVEL SECURITY` in the SQL files |
| Payment triggers lack locks | 🟡 Partly | True in `13_rules_triggers.sql` lines 637–729. The API locks the rows before these writes |
| Migration baseline too permissive | ✅ True | `db/migrate.py` line 73 checks only `public.users` |

Its scores (backend 2/10, production readiness 2/10) no longer describe the code.

---

## 3. Architecture today

```mermaid
flowchart LR
    W["React 19 + Vite web, Cloudflare Pages"] -->|Bearer token| A["FastAPI, Render"]
    N["Neon Auth"] --> W
    A -->|"raw SQL, psycopg 3"| D[("Neon Postgres: design schema + migrations 0002-0004")]
    A --> R2["R2 attachments, presigned"]
    D --- T["CHECKs, triggers, views enforce many business rules"]
```

Keep this. A modular monolith with rules in the database is the right size.

### API surface (approximate, from route decorators)

| Router | Endpoints | Router | Endpoints |
|---|---|---|---|
| messaging | 20 | campaigns | 18 |
| network | 11 | contracts | 9 |
| outreach | 8 | identity | 7 |
| team | 7 | creators | 6 |
| disputes | 6 | team_admin | 5 |
| deals | 4 | deliverables | 4 |
| payments | 4 | creator_admin | 4 |
| handoffs | 3 | demo | 3 |
| accounts | 2 | approvals | 2 |

### Web: what is not wired

| Item | State |
|---|---|
| Discover saved searches, lists, history | localStorage only |
| Export rate limit (3 per hour) | Client only |
| "Opened media kit" and "exported list" audit notes | Never sent |
| Internal notes, pin, "Ask me first" queue (workspace actions) | Listed as unavailable in `features/workspace/actions.js` |
| Step-up outside demo mode | Fails with "needs the identity provider" |
| `testUsers.js`, `LiveCreators.jsx` | Appear unused |

---

## 4. Access control deep-dive

### 4.1 What is good

- Checks run on the server and return 404 for no access.
- Grants model scope, branch, condition, signatory and funder flags, money limits and step-up.
- Creator-only actions cannot be delegated, enforced by a database constraint.
- One outreach claim and one thread per company and creator, enforced by unique indexes.
- Nobody can approve their own request. An organization cannot lose its last owner.
- Nobody can change their own role.

### 4.2 Findings

#### F1 🔴 Step-up proofs exist only in demo mode

The only `INSERT INTO step_up_events` in the API is `modules/demo/router.py` line 81, behind `require_demo`. The web app calls only that endpoint. Team invites, role changes, custom roles, offboarding and several money and dispute actions require a proof. Demo mode is refused in production, so **a real deployment cannot complete them**. `users.mfa_required` is written at onboarding and never read.

*Fix:* authenticator-app (TOTP) enrolment and a real step-up endpoint. `auth_factors` already exists. Neon Auth lists MFA as coming soon.

#### F2 🟠 Privilege escalation through custom roles

`create_custom_role` (`team_admin.py` line 317) checks that the caller may manage members company-wide and that each key is a brand key. It does **not** check that the caller holds those permissions. `COPY_GRANTS` (line 33) copies the guard from whichever system role has the permission. `change_role` (line 215) checks only rank, and a custom role has rank 30.

So a **Brand Manager** can create a role containing `brand.chat.export`, which only the Owner holds, and assign it to another member. They cannot assign it to themselves, but a second account or a colleague is enough.

*Fix now, before the redesign:* reject any key the caller's own grants do not include, and any condition looser than theirs. Add a test.

#### F3 🟠 Custom roles cannot be narrow

| Behaviour | Where | Effect on your goal |
|---|---|---|
| A custom role is assigned together with Viewer | `new_roles`, line 154 | Every custom-role member can read discovery, chats, deals **and the audit log** |
| Every custom grant gets scope `organization` | `COPY_GRANTS` | "Only my own threads" cannot be expressed. Branch limits come only from the assignment |
| A role change revokes all assignments first | `change_role` | A member holds one system role, or Viewer plus one custom role. Roles cannot be combined |

A "can only chat" employee is impossible today.

#### F4 🟠 Nobody can join

`org_member_invites` and `creator_managers` store invite token hashes. No endpoint accepts them, and no email is sent. Your staff-account design removes the problem for companies. Creator manager acceptance still has to be built.

#### F5 🟠 Missing management APIs

| Needed | Exists |
|---|---|
| Create, edit, archive branch | Only `GET .../branches` |
| Edit or archive a role | Only create |
| Creator custom roles | Schema only |
| Set member authority flags and limits | No endpoint writes them. Onboarding inserts an empty row |
| Allow and deny overrides for members | Table only |

#### F6 🟡 Allow overrides are ignored on the brand side

`org_member_permission_overrides.effect` accepts allow, but `brand_grant` reads only deny rows and the view does not include allow rows.

#### F7 🟡 Permissions are too coarse

33 brand and 35 creator keys. Chat has `participate` and `view`, so sending documents cannot be separated from sending text. Similar gaps exist for contracts, deliverables, payments and profile editing.

#### F8 🟡 The web shows a different truth

`perms.js` holds a static matrix and `pages/brand/Team.jsx` renders it as the permission table. Custom roles and server grants are not reflected, so the UI can hide allowed actions or offer refused ones.

#### F9 🟡 Tenant isolation rests on application code alone

No row-level security. One missing filter would expose another company. Add isolation tests per endpoint now and consider RLS with a low-privilege database role before launch.

#### F10 🟢 Smaller

- Payment triggers total holds and releases without locks. Any future writer outside the API would be unprotected.
- `db.migrate baseline` can record success on an incomplete schema.
- The demo step-up creates a proof without a challenge. It is gated to demo users. Keep it that way.

### 4.3 Hard-coded role inventory

Changing to custom roles touches: `campaigns.py`, `contracts.py`, `team_admin.py`, `team.py`, `creator_admin.py`, `network.py`, `messaging/repository.py`, `accounts/router.py`, the seed scripts, SQL seeds, triggers and views, `perms.js`, `data.js`, `App.jsx`, `Gate.jsx`, both Team pages, `Discover.jsx` and several other pages, `actions.js`, `adapters.js`, `store.jsx` and tests. The file-by-file plan is in [Revision 3, section 24](../markdown-new/collabonet-flow-v3.md#24-removing-the-hard-coded-roles).

---

## 5. Gap against your requirements

| Requirement | State |
|---|---|
| Zero roles at start | ❌ 6 brand roles and 3 presets |
| Custom roles for brands | 🟡 Create only, see F2 and F3 |
| Custom roles for creators | ❌ No API |
| Custom roles for agencies | ❌ No agencies |
| Module and sub-permissions | ❌ Coarse |
| Branches with their own managers | 🟡 Modelled and enforced, cannot be created through the API |
| Admin creates username and password | ❌ |
| Password-management permission | ❌ |
| No two branches contact one creator | ✅ |
| No two branches contact one manager | ❌ |
| Agency request, creator accepts | ❌ Only a free-text `agency_name` |

---

## 6. Review of the Revision 2 flow document

**Strong:** one deal record, outreach ownership, money-follows-proof, the B, C and X flaw tables, creator-only actions, state diagrams.

| Gap or contradiction | Detail |
|---|---|
| Missing sections | Numbering jumps from 1 to 3. Sections 16–19 (reviews, calendar, portfolio, notifications) are referenced but absent |
| Custom roles contradict the matrix | Principle 12 promises custom permissions. The matrix is six fixed roles |
| Export rule conflicts | Chat section says only owners export. Principle 14 says both parties can download in a dispute |
| Two owners vs solo brand | B5 requires at least two Owners, X5 describes a solo brand with one |
| Dispute authority unclear | "Request, then confirm" for Branch Managers reads as if they need confirmation and also give it |
| No agency | Only "agency staff" as a kind of manager |
| No account lifecycle | How an employee gets credentials, loses them or recovers is not described |
| No sub-permissions | Actions like "Chat" are single rows |
| Commercial terms absent | Usage rights, exclusivity, disclosure, cancellation |

---

## 7. Product and UX review

| Lens | Observation | Recommendation |
|---|---|---|
| **Designer** | Two personas are designed. A third (agency) and an employee sign-in are not | Design the agency workspace and the employee tab before building |
| **UX** | A 200-row permission list will overwhelm owners | Module-level shortcuts, plain-language summary, templates, preview |
| **UX** | Zero roles means an empty first day | A setup checklist and one-click templates |
| **Developer** | Rules are split between SQL, Python and JavaScript | One key catalog, a drift test, server-provided permissions for the UI |
| **Brand admin** | Needs to know who can do what, fast | "Who has this permission" and per-person effective access |
| **Employee** | A locked control with no reason is frustrating | Say why and whom to ask |
| **Creator** | Fears losing control to an agency | Consent screen that lists in words what the manager will see and do, with one-click removal |
| **Agency** | Wants a roster view and earnings | Roster now. Earnings only later and with creator consent |

### What the product still lacks before launch

| Area | Gap |
|---|---|
| Money | No payment provider. Funding and release are records only |
| Identity | No KYC or business verification flow |
| Email | Invites and notices are not sent |
| Operations | No staff admin console for disputes, verification, abuse |
| Legal | Terms, privacy, e-signature validity, influencer disclosure rules, data protection law in your launch countries. Get legal advice |
| Tax | Invoicing and withholding for creator payouts |
| Trust | Real platform statistics instead of self-reported numbers |
| Abuse | Rate limits on invites and requests, block and report |
| Leakage | Creators and brands moving off the platform once introduced |
| Observability | No error tracking or alerting found |

---

## 8. Quality, tests and delivery

| Item | State |
|---|---|
| API tests | 119 test functions in 14 files. Not run in this review |
| Web unit tests | 40 tests in 4 files. **All 40 pass** (run in this review) |
| CI | Runs on pull requests and manually, not on push. Runs 1 of 4 web test files, the web build and pytest |
| Linting and type checks | None found in CI |
| README | Endpoint table and deploy variables incomplete |
| Docs drift | Hosting notes mention WebSockets. The app polls over HTTP and a test asserts there is no WebSocket route |
| Repository | 3,400+ tracked files, mostly design tooling duplicated in two folders |

---

## 9. Priorities

### P0: before building more

- [ ] Close F2 (custom role escalation) with a test
- [ ] Build real step-up (F1)
- [ ] Create a development database branch
- [ ] Make CI run all four web test files, on push as well

### P1: the product you described

- [ ] Permission catalog and new check
- [ ] Role create, edit, archive with the subset rule
- [ ] Remove system roles (fixes F3)
- [ ] Staff accounts and password permissions (replaces F4 for companies)
- [ ] Branch APIs
- [ ] Creator roles and invite acceptance
- [ ] Agencies and representation
- [ ] Manager contact lock
- [ ] Web permission layer and screens

### P2: before real users and money

- [ ] Payment provider sandbox and reconciliation
- [ ] Email delivery
- [ ] Tenant isolation tests, then row-level security
- [ ] Payment locking in the database
- [ ] Admin console, verification, monitoring, legal review

The step-by-step order is in [Revision 3, section 26.5](../markdown-new/collabonet-flow-v3.md#265-build-order).

---

## 10. Scorecard

Judgments from reading the code, not measurements.

| Area | Score | Why |
|---|---|---|
| Product thinking | 8.5/10 | Clear spine and collision rules. Agency and accounts were missing |
| Database design | 8.5/10 | Strong constraints. Role keys baked into CHECKs |
| Backend | 7/10 | Broad and server-authoritative. Gaps in management APIs |
| Access control | 5.5/10 | Good engine, F1–F3 |
| Frontend | 7.5/10 | API-backed. Local role matrix |
| Tests | 7/10 | Good API coverage. CI partial |
| Fit to your RBAC goal | 3/10 | Most requirements not met |
| Production readiness | 3.5/10 | Step-up, payments, email, legal |
