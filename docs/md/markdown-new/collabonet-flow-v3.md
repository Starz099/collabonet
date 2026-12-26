# 🧭 CollaboNet: Application Flow, Custom RBAC and Agency Design (Revision 3)

> **Status:** target design, pre-launch. It replaces "CollaboNet: Final Application Flow & Design" (Revision 2).
> **Checked against:** commit `5d26e36` ("implementation of API in all DB").
> **Companion:** [Review of the current application](../review-of-markdown-2/collabonet-review-v2.md).
> **Rule for the whole document:** every permission and business rule is enforced by the API or the database. The web app only reflects it.

---

## 📑 Contents

0. [How to read this](#0-how-to-read-this) · 1. [What changed since Revision 2](#1-what-changed-since-revision-2) · 2. [Decisions log](#2-decisions-log) · 3. [Design principles](#3-design-principles)
4. [Personas](#4-personas-and-account-types) · 5. [Identity and sign-in](#5-accounts-identity-and-sign-in) · 6. [Onboarding](#6-onboarding-flows) · 7. [Companies and branches](#7-company-model-organizations-kinds-and-branches)
8. [RBAC engine](#8-the-rbac-engine) · 9. [Role builder](#9-role-builder-rules-guardrails-and-templates) · 10. [Company permission catalog](#10-permission-catalog-company-side) · 11. [Creator permission catalog](#11-permission-catalog-creator-side)
12. [Dependencies, conflicts, conditions](#12-dependencies-conflicts-and-conditions) · 13. [No-collision rules](#13-no-collision-rules) · 14. [Staff accounts and passwords](#14-staff-accounts-passwords-and-step-up) · 15. [Agency and creator](#15-agency-and-creator-representation) · 15A. [Agency campaigns](#15a-agency-brand-and-creator-campaigns)
16. [Creator team](#16-creator-team) · 17. [Navigation](#17-navigation-driven-by-permissions) · 18. [Master flow and module map](#18-master-flow-and-module-map) · 19. [Module flows](#19-module-flows)
20. [Flaws and safeguards](#20-rbac-flaws-and-safeguards) · 21. [UI and UX](#21-ui-and-ux-specification) · 22. [Data model](#22-data-model-changes) · 23. [API contract](#23-api-contract)
24. [Removing hard-coded roles](#24-removing-the-hard-coded-roles) · 25. [Test plan](#25-test-plan) · 26. [Build checklist](#26-build-checklist) · 27. [Open questions](#27-open-questions-and-assumptions) · 28. [Glossary](#28-glossary)

---

## 0. How to read this

| Symbol | Meaning |
|---|---|
| ✅ / 🟡 / 👁️ / ❌ | Allowed / allowed with a condition, scope or limit / view only / not allowed |
| 🔒 | Exists, but the viewer lacks access. Shown locked, never silently hidden |
| 👑 | Owner-only. Can never be put in a role |
| 🎬 | Creator-only. Can never be delegated to any manager |
| ⚡ | Needs step-up verification (a fresh one-time code or biometric) at the moment of use |
| R0–R4 | Risk tier of a permission (section 8.6) |

| Term | Meaning |
|---|---|
| **Company** | An `organizations` row. `kind` is `brand` or `agency` |
| **Owner** | The one user in `organizations.owner_user_id` or `creators.owner_user_id`. A field, not a role |
| **Member** | A user who works inside a company (`org_members`) |
| **Staff account** | A member account an admin creates with a username and password. It cannot self-register |
| **Role** | A named set of permission grants. Always custom. There are no system roles |
| **Grant** | One permission inside a role, with scope and optional condition, flag and limit |
| **Manager** | A user who acts for a creator. Either a **personal manager** (invited by the creator) or an **agency manager** (proposed by an agency, accepted by the creator) |
| **Representation** | The accepted link between one agency and one creator |
| **Workspace** | The context a user is acting in: one company or one creator |

---

## 1. What changed since Revision 2

| Area | Revision 2 | Revision 3 |
|---|---|---|
| Personas | Brand, Creator | Brand, **Agency**, Creator, company staff, personal manager, agency manager, platform staff |
| System roles | 6 brand roles and 3 creator presets | **None.** Everyone starts with zero roles. The old roles survive only as optional templates |
| Owner | A role that had to be assigned | A field. It cannot be lost by editing roles |
| Permissions | 33 brand keys, 35 creator keys | A **module → feature → action** catalog with risk, scope, dependencies and conflicts |
| Hierarchy | Numeric rank | **Subset rule:** you grant only what you hold |
| Joining a company | Email invite (accept step never built) | **Admin-created staff accounts** with username, password and the employee's Gmail |
| Passwords | Each user manages their own | Staff cannot. Only holders of the password permissions set or reset them |
| Agencies | A free-text `agency_name` | A company of `kind='agency'` with branches, staff and roles |
| Collisions | One brand voice per creator | Also: one contact per manager, one agency per creator, one staffer per creator |
| Approvals | Routed to role names | Routed to a **permission plus amount** |
| Navigation | Lists of role names | Each item maps to permission keys |
| 2FA | Assumed | Specified, because today only demo mode can produce a step-up proof |
| Missing sections | Reviews, calendar, portfolio, notifications were referenced but absent | Written (section 19) |
| Agencies and brand deals | Not covered | Agencies see open briefs and events, approach brands, win campaigns and bring creators to them (section 15A) |
| What agencies see of creators | Not covered | Only what each creator switches on, plus the deals the agency itself sourced |

---

## 2. Decisions log

| # | Decision | Source | Status |
|---|---|---|---|
| D1 | Two access systems: **company side** (brands and agencies) and **creator side**. No third system for agencies | Planning | Agreed |
| D2 | An agency is an `organizations` row with `kind='agency'` | Planning | Agreed |
| D3 | Brands, agencies and creators start with **zero roles** and build custom ones | Product owner | Agreed |
| D4 | The owner is a field, not a role | Planning | Agreed |
| D5 | Employees join only through an admin creating a staff account (username, password, Gmail). No requests inside a company | Product owner | Agreed |
| D6 | Staff never set or change their own password. A password-management permission controls it | Product owner | Agreed |
| D7 | One company speaks to a creator, **and to that creator's manager**, through one person. No two employees or branches collide | Product owner | Agreed |
| D8 | One active agency per creator, one agency staffer per creator | Product owner | Agreed |
| D9 | Agency to creator is request-and-accept. On acceptance the proposed staffer becomes the creator's manager | Product owner | Agreed |
| D10 | Pre-launch. No real data. Demo data is rebuilt with custom roles only | Product owner | Agreed |
| D11 | Outside an agency campaign, brands see an agency manager only as "Manager for Creator". Inside a campaign the agency runs, the brand and creator both see the agency's name. Agencies never read creator chats or payout details | Planning | **Revised** for section 15A |
| D12 | **Staff sign-in is handled by the CollaboNet API** (username + password hash), not by Neon Auth. Reasons in section 5.3 | Planning | **Assumed. Changes the earlier proposal** |
| D13 | Payout, tax, identity, security, raising and deciding disputes, submitting reviews, managing the team and accepting agency requests are creator-only forever | Planning | **Assumed** |
| D14 | Agency fees are **recorded and disclosed** in the platform. Paying them out (split payments) is not in v1 | Planning | **Revised. Assumed** |
| D15 | An agency can run a campaign for a brand (find and put forward creators). It is **not** the contracting party and never receives creator payments | Product owner, then planning | **Revised** |
| D16 | One owner per company in v1. Others can hold a full-access role. Ownership transfer is supported | Planning | Assumed |
| D17 | Agencies see the open briefs and events creators see, can pitch on them, and can approach a brand with no brief | Product owner | Agreed |
| D18 | Each deal is signed by the **brand and the creator**, even when an agency sourced it. Money goes to the creator | Planning | **Assumed. Please confirm** (15A.2) |
| D19 | An agency sees a represented creator's invites, deals and amounts only if the creator turns each on. It always sees the deals it sourced | Planning | **Assumed** |
| D20 | An agency may invite a creator it does not represent to one campaign, with that creator's consent. This gives no manager access | Planning | **Assumed** |
| D21 | Only the creator (never a manager) can agree to be put forward by an agency | Planning | **Assumed** |
| D22 | A creator represented by one agency cannot be put forward by another | Follows from D8 | Assumed |

---

## 3. Design principles

| # | Principle | In the product |
|---|---|---|
| 1 | **One spine** | Discover → Engage → Converse → Contract → Fund → Execute → Close. Each step has one primary action that carries context forward |
| 2 | **Invite or apply, then talk** | Chat opens only after acceptance. No cold messages |
| 3 | **One Deal record** | Chat, contract, deliverables, payments, activity and reviews in one workspace |
| 4 | **Money follows proof** | Active only after both signatures and a protected hold. Release only on approved work |
| 5 | **No dead ends** | Every state has a way forward, including disputes |
| 6 | **Two-way trust** | Reviews on both sides, revealed together |
| 7 | **Context is never re-typed** | Brief, event, chat and invite details prefill the contract |
| 8 | **Organizations act, people are accountable** | Deals belong to the company or creator. Every action names the person and "on behalf of" |
| 9 | **One company, one voice** | One relationship owner per creator and per manager |
| 10 | **Least privilege, split duties** | Roles start empty. No one person drafts, signs, funds, approves and releases |
| 11 | **The creator holds the keys** | Identity, payout, security, disputes, reviews and team stay with the creator |
| 12 | **Fully custom roles** | No system roles. Templates help, nothing is pre-assigned |
| 13 | **Ownership is a fact** | Transferable only by the owner through a verified flow |
| 14 | **Grant only what you hold** | The subset rule replaces rank |
| 15 | **Admin-issued staff identities** | The company creates, credentials and removes staff accounts |
| 16 | **Consent for every cross-party link** | Agency to creator needs acceptance. Brand to creator needs an accepted invite or application |
| 17 | **Step-up for binding actions** | Signing, money, disputes, passwords and role changes need a fresh proof |
| 18 | **Exportable evidence** | Both sides can download contract, chat and timeline for a dispute |
| 19 | **Deny by default** | On the server and in the UI |
| 20 | **Visible locks** | 🔒 with "Request access" instead of hiding |

---

## 4. Personas and account types

```mermaid
graph TD
    subgraph SELF["Self-serve: sign up themselves"]
        BO["Brand owner"]
        AO["Agency owner"]
        CO["Creator"]
        PM["Personal manager, invited by a creator"]
    end
    subgraph STAFF["Staff: created by a company admin"]
        BS["Brand employee"]
        AS["Agency employee"]
    end
    BO -->|creates| BS
    AO -->|creates| AS
    CO -->|invites by email| PM
    AS -->|"proposed to a creator, then accepted"| AM["Agency manager of that creator"]
```

| Persona | Gets in by | Can never |
|---|---|---|
| 🏢 Brand owner | Signs up, picks Brand | Be removed by a member |
| 🤝 Agency owner | Signs up, picks Agency | Read creators' chats or payout details, or see a creator's own deals unless that creator shares them |
| 🎬 Creator | Signs up, picks Creator | Delegate creator-only actions (D13) |
| 🧑‍💼 Personal manager | Accepts a creator's email invite | Act outside the role given, or add other managers |
| Brand or agency employee | Admin creates the account | Self-register, change own password, or use the account for another company |
| Agency manager | Agency proposes, creator accepts | See other creators' data, or keep access after removal |
| 🛡️ Platform staff | Seeded (`platform_staff`) | Be a party to a deal |

| Workspace | Main areas |
|---|---|
| **Brand** | Dashboard, Discover, Briefs, Events, Roster, Inbox, Deals, Calendar, Approvals, Portfolio, Team & Access, Audit, Settings |
| **Agency** | Dashboard, Opportunities, Brands, Pitches & Campaigns, Talent, Find Creators, Requests, Inbox, Calendar, Team & Access, Portfolio, Audit, Settings |
| **Creator** | Dashboard, Find Work, Invites & Applications, Network, Inbox, Deals, Calendar, Profile, Team, Activity, Settings |

A person can have several workspaces. An agency employee has one agency workspace and one creator workspace per creator they manage. A switcher lists them and an **Acting as** banner shows the current one.

---

## 5. Accounts, identity and sign-in

### 5.1 Two account kinds

| Kind (`users.account_kind`) | Sign-in | Password control | Can create a workspace |
|---|---|---|---|
| `self_serve` | Neon Auth: email + password or Google | The user. Forgot password works | ✅ |
| `company_staff` | CollaboNet API: **username + password** | Only a company member holding the password permissions | ❌ |

### 5.2 Staff identity fields

| Field | Example | Rule |
|---|---|---|
| `username` | `riya.lumen` | 3–40 characters, `a-z 0-9 . - _`, unique platform-wide. Suggested `firstname.companyslug` |
| `password_hash` | argon2id | Column already exists on `users`. The plain password is never stored or logged |
| `contact_email` | `riya.sharma@gmail.com` | Required. For notices and security alerts. **Not** a login and not unique, because one person may work for two companies |
| `email` | NULL | Must become nullable for staff |
| `managed_by_org_id` | Lumen Beverages | Exactly one company |
| `full_name` | Riya Sharma | Shown as "Lumen Beverages, contact Riya" |

### 5.3 Why staff sign-in should not go through Neon Auth

| Problem with creating staff in Neon Auth | Effect |
|---|---|
| Neon Auth signs in by email. It has no username plugin ([roadmap](https://neon.com/docs/auth/roadmap)) | Needs invented "hidden" email addresses |
| Its [Admin API](https://neon.com/docs/auth/guides/plugins/admin) requires a logged-in **admin** session with cookies, not a server API key | The API would have to hold the session of a global admin that can change **any** user on the platform |
| Better Auth lets a signed-in user change their own password | Breaks D6 unless it can be switched off |
| Neon Auth MFA is listed as "coming soon" | Staff 2FA would have to be built anyway |

The API already selects a token verifier by issuer (demo tokens in [security.py](../../../apps/api/core/security.py)), and `users.password_hash` and `user_sessions` already exist. So staff sign-in is a contained addition. The price: CollaboNet owns password hashing, lockout and rate limiting (section 14).

### 5.4 Sessions

| Item | Rule |
|---|---|
| Self-serve token | Neon Auth JWT checked against JWKS (exists) |
| Staff token | API-signed JWT, issuer `collabonet-staff`, carries `sid`. Every request checks `user_sessions` is not revoked or expired |
| Staff session length | 12 hours. Ended at once by reset, suspend, offboard or force logout |
| Workspace | Every path names it (`/organizations/{id}` or `/creators/{id}`) and membership is re-checked per request |
| Step-up proof | Single use, 5 minutes |

---

## 6. Onboarding flows

### 6.1 Self-serve

```mermaid
flowchart TD
    S["Sign up with email or Google"] --> V{"Email verified?"}
    V -->|no| VE["Verify email"] --> V
    V -->|yes| P{"What are you?"}
    P -->|Brand| B["Company name, industry, country, currency"]
    P -->|Agency| A["Agency name, country, creator categories"]
    P -->|Creator| C["Display name, handle, genres, platforms"]
    B --> B2["Company kind brand, owner is you, branch Main, ZERO roles"]
    A --> A2["Company kind agency, owner is you, branch Main, ZERO roles"]
    C --> C2["Creator profile, owner is you, ZERO roles, not discoverable yet"]
```

| Persona | Rows created | Not created |
|---|---|---|
| Brand or agency | `users`, `organizations` (kind, `owner_user_id`), `org_settings`, `org_branches` "Main", `org_members` (owner, active) | No roles, no role assignments, no authority row needed |
| Creator | `users`, `creators` | No creator roles, no managers |

> Today [router.py](../../../apps/api/modules/accounts/router.py) assigns the system `owner` role to a new brand and fails with 503 if it is missing. That insert goes away.

### 6.2 Setup checklist (also the empty states)

| Workspace | Step | Done when | Who |
|---|---|---|---|
| Company | Add branches | A second branch exists, or "one location" is ticked | `org.branches.branch.create` |
| Company | Create the first role | One role exists | `org.team.roles.create` |
| Company | Add the first employee | One staff account exists | `org.team.staff.create` |
| Company | Turn on 2FA | Owner enrolled an authenticator | 👑 |
| Company | Portfolio | Logo, description, website | `org.portfolio.basics.edit` |
| Brand | First brief or event | A draft exists | `org.briefs.draft.create` |
| Agency | First creator request | Sent | `org.talent.requests.send` |
| Creator | Media kit | Bio, one platform, one portfolio item | 🎬 or delegated |
| Creator | Rates, payout, verification | Completed | 🎬 |
| Creator | Go discoverable | Switched on | 🎬 |
| Creator | Open to agencies | Switched on if wanted | 🎬 |

### 6.3 Staff onboarding (no requests)

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Admin with staff.create
    participant API
    actor Emp as Employee
    Admin->>API: Name, username, Gmail, password, branch, role (step-up)
    API->>API: Subset check on every role
    API->>API: Create user, membership, role assignment, audit entry
    API-->>Admin: Account active. Password shown once
    API->>Emp: Gmail notice with username and company, no password
    Admin->>Emp: Hands over the password safely
    Emp->>API: Sign in with username and password
    API-->>Emp: Session in the company workspace
    Emp->>API: Enrol authenticator app if the role needs step-up
```

### 6.4 Personal manager (the only email invite left)

```mermaid
sequenceDiagram
    autonumber
    actor C as Creator
    participant API
    actor M as Manager
    C->>API: Email, creator role, toggles (step-up)
    API->>M: One-time link, 7 days
    M->>API: Sign in or sign up, then accept
    API->>API: Check the email matches, activate, attach role
    API-->>C: Manager is active
```

The accept endpoint does not exist today and has to be built.

---

## 7. Company model: organizations, kinds and branches

```mermaid
flowchart TD
    ORG["Company: kind brand or agency, owner_user_id"]
    ORG --> BR["Branches"]
    BR --> NY["New York"]
    BR --> DL["Delhi"]
    BR --> MB["Mumbai"]
    BR --> AF["Africa: Lagos"]
    ORG --> RO["Custom roles, start empty"]
    ORG --> MEM["Members"]
    MEM --> MR["Role assignments: role plus branch or company-wide"]
    MEM --> AU["Authority: signatory, funder, money limits"]
    MEM --> OV["Overrides: allow or deny, with expiry"]
```

| Branch rule | Detail |
|---|---|
| Main branch | Created at onboarding. Renamable. The last active branch cannot be archived |
| Fields | Name, city, country, timezone, status |
| Branch data | Briefs, events, deals, budgets and claims carry `branch_id` |
| Members | A home branch, plus role assignments per branch or company-wide |
| Different roles per branch | Allowed: "Campaign Lead" in Mumbai and "Viewer" in Delhi |
| Branch-owned roles | A role is company-wide or belongs to one branch. A Delhi admin can build Delhi-only roles without touching Mumbai's |
| Archiving | ⚡ Close or move open briefs, move home members. Live deals stay readable |
| Cross-branch view | Only the status chip (who and which branch). Never rates, chat or amounts |
| Agencies | Branches work as offices or desks |

> **Today only `GET /organizations/{org_id}/branches` exists.** Creating, editing and archiving branches has to be built.

| Scope | Covers |
|---|---|
| `own` | Items the member owns, participates in or was delegated |
| `branch` | Everything in the branch of the role assignment |
| `org` | Everything in the company |

### 7.1 Owner

| Question | Answer |
|---|---|
| How many? | One per company and per creator (D16) |
| Powers | Every permission company-wide, every flag, unlimited limits, plus 👑 actions |
| Removable by members? | ❌ |
| Leaving | Transfer ownership or close the company (blocked while deals are live) |
| Lost access | Platform recovery with identity verification, logged and announced |
| Outreach check | Applies to the owner too |
| Step-up | Applies to the owner too |

Ownership transfer: the owner picks an active member with a self-serve account, confirms with step-up, and that member accepts with step-up within 7 days. The old owner keeps only the roles the new owner gives them. Staff accounts cannot own a company, because the company controls their password.

---

## 8. The RBAC engine

### 8.1 Building blocks

```mermaid
erDiagram
    PERMISSIONS ||--o{ ORG_ROLE_PERMISSIONS : granted
    PERMISSIONS ||--o{ CREATOR_ROLE_PERMISSIONS : granted
    PERMISSIONS ||--o{ PERMISSION_DEPENDENCIES : needs
    ORG_ROLES ||--o{ ORG_ROLE_PERMISSIONS : contains
    ORG_ROLES ||--o{ ORG_MEMBER_ROLES : assigned
    ORG_MEMBERS ||--o{ ORG_MEMBER_ROLES : holds
    ORG_MEMBERS ||--o| ORG_MEMBER_AUTHORITY : limits
    ORG_MEMBERS ||--o{ ORG_MEMBER_PERMISSION_OVERRIDES : exceptions
    CREATOR_ROLES ||--o{ CREATOR_ROLE_PERMISSIONS : contains
    CREATOR_ROLES ||--o{ CREATOR_MANAGERS : used_by
    CREATOR_MANAGERS ||--o{ CREATOR_MANAGER_OVERRIDES : exceptions
```

| Block | Company side | Creator side |
|---|---|---|
| Catalog | `permissions` side `org` | `permissions` side `creator` |
| Role | `org_roles` (always has `org_id`) | `creator_roles` (always has `creator_id`) |
| Grant | scope, condition, flag, limit | condition, cap |
| Assignment | `org_member_roles`: **any number of roles per member**, each with a branch and optional end date | `creator_managers.role_id` |
| Personal authority | Signatory, funder, limits | Delegated-signing cap, Ask me first |
| Exceptions | Allow or deny per member | Allow or deny per manager, deal or item |

### 8.2 Company check

```text
can(user, company, key, resource)
 1. company active, user active, active membership                  else deny
 2. key is owner-only      -> allow only the owner                   (step-up if ⚡)
 3. user is the owner      -> allow: org scope, all flags, no limits (step-up if ⚡)
 4. key not valid for company.kind                                   deny
 5. an unexpired DENY override matches (member, key, branch)         deny
 6. grants = permissions of all active, unexpired role assignments
             + unexpired ALLOW overrides
 7. for each grant:
      branch    : assignment tied to branch X -> resource is in X
      scope     : own -> member owns / participates / was delegated
                  branch -> resource in the assignment branch
                  org -> anything
      condition : must hold for this resource (12.3)
      flag      : member has signatory / funder if required
      limit     : amount within the member's limit, else create an approval request
      step-up   : valid single-use proof if ⚡
    first grant that passes wins (record which role allowed it)
 8. nothing passed -> deny with 404 so existence is not revealed
```

An agency company reading a creator's data passes this check **and** needs that creator's consent (15A.6).

### 8.3 Creator check

```text
can(user, creator, key, resource)
 1. creator and owner user active                                    else deny
 2. user is the creator                  -> allow (step-up if ⚡)
 3. key is creator-only                  -> deny
 4. active, unrevoked, unexpired manager row                         else deny
    agency manager: representation active AND still an active staffer of that agency
 5. deny override for this deal or item                              -> deny
 6. role grant or allow override                                     else deny
 7. condition and cap (delegated signing amount <= cap)              else deny
 8. Ask me first and the action is binding -> queue it for the creator (202)
 9. step-up if ⚡
```

### 8.4 Precedence

1. 👑 and 🎬 are absolute.
2. A deny override beats every grant.
3. Roles add up. Two roles give the union of their grants, each keeping its own scope and branch.
4. A role says **whether** someone may sign. Their authority record says **up to how much**.
5. Everything else is denied.

### 8.5 What a grant carries

| Field | Values |
|---|---|
| `scope` | own, branch, org (limited to what the permission allows) |
| `condition_key` | From the `permission_conditions` table |
| `requires_flag` | authorized_signatory, funder |
| `limit_kind` | approval, signing, release, budget, refund, export_count |
| `valid_until` | On the assignment or override |

### 8.6 Risk tiers

| Tier | Meaning | Guardrail |
|---|---|---|
| **R0** | Read inside own scope | None |
| **R1** | Internal write, counterparties never see it | Logged |
| **R2** | Visible to another party | Logged and rate-limited |
| **R3** | Money, binding, people or bulk data | ⚡ at use and when granting it. Owner is alerted |
| **R4** | Not grantable | 👑 or 🎬 only |

### 8.7 Where this lives in code

| Concern | Today | Target |
|---|---|---|
| Company check | `brand_grant()` in [access.py](../../../apps/api/modules/workspace/access.py) | `org_grant()` with owner short-circuit, kind check, allow overrides |
| Creator check | `creator_grant()` in the same file | Adds the agency validity join |
| Chat | Two keys chosen in [permissions.py](../../../apps/api/modules/messaging/permissions.py) | A key per message type |
| Web | Static matrix and allow-by-default in [perms.js](../../../apps/web/src/lib/perms.js) | `can(key, context)` from the server's effective permissions |

---

## 9. Role builder: rules, guardrails and templates

### 9.1 Managing roles

| Action | Permission | Extra rule |
|---|---|---|
| View | `org.team.roles.view` | |
| Create or duplicate | `org.team.roles.create` ⚡ | Subset rule |
| Edit | `org.team.roles.edit` ⚡ | Subset rule on old **and** new grants. Shows who is affected |
| Archive | `org.team.roles.archive` ⚡ | Members left with no role keep their account but can do nothing until reassigned |
| Assign or remove | `org.team.members.assign_role` ⚡ | Subset rule, inside the assigner's branch |

### 9.2 The subset rule

> You can grant only a permission you hold, at the same or narrower scope, with the same or stricter condition and limit. You can manage only a member whose permissions are a subset of yours. You can never change your own roles.

```text
may_grant(grantor, P, scope, branch, condition, limit)
  P is owner-only or creator-only            -> no
  grantor is owner                           -> yes
  g = grantor's grant for P                  -> none: no
  scope wider than g.scope (own<branch<org)  -> no
  g is branch scoped and branch differs      -> no
  g has a condition the new grant drops      -> no
  limit above grantor's limit                -> no
  -> yes

may_manage(grantor, member)
  grantor != member AND (grantor is owner OR effective(member) is a subset of effective(grantor))
```

This replaces the numeric rank checks and the Branch Manager special case in [team_admin.py](../../../apps/api/modules/workspace/team_admin.py).

### 9.3 Guardrails

| # | Guardrail | Behaviour |
|---|---|---|
| G1 | Dependencies added automatically | Ticking "Send documents" also ticks "Read messages" and "View threads", marked "needed by". Unticking warns first |
| G2 | Scope per row | Only scopes the permission allows and the grantor holds |
| G3 | Separation of duties | Yellow warning or red block (12.2) |
| G4 | R3 confirmation | Step-up, "the owner will be notified" |
| G5 | Plain-language summary | "Can read and send text in own Mumbai threads. Cannot send documents, sign, fund or release" |
| G6 | Impact preview | "Affects 4 members". Warns if it removes a signer or approver from a live deal |
| G7 | Preview as member | Renders the app read-only with that role's access |
| G8 | Who has this? | Reverse lookup from any permission to roles and people |
| G9 | No empty roles | At least one permission |
| G10 | Unique names | Per company or per branch, case-insensitive |
| G11 | History | Every edit stores added and removed grants in the audit log |
| G12 | Time-boxed access | Assignments can end on a date. A scheduled job closes them |
| G13 | Templates only prefill | Saving creates an ordinary custom role. Template updates never change it |

### 9.4 Templates (optional, never auto-assigned)

Stored in code and served by `GET /role-templates?kind=`.

| Kind | Template | Summary |
|---|---|---|
| Brand | Administrator | Team, branches, roles, settings, audit. No money execution |
| Brand | Brand Manager | All branches: briefs, events, outreach, deals, approvals. Signs and funds only with flags |
| Brand | Branch Manager | The same, one branch |
| Brand | Campaign Executive | Discover, claim, invite, chat, draft, review own work |
| Brand | Chat Only | Read and send text in own threads |
| Brand | Finance | Payment view, hold, second approval, refunds |
| Brand | Legal | Contract view and redline, signing with flag, dispute evidence |
| Brand | Password Admin | Staff password set, reset, unlock, force logout. Nothing else |
| Brand | Auditor | Read-only plus audit log |
| Brand | Agency Relations | Review agency approaches and pitches, approve proposed creators, chat with agencies |
| Agency | Agency Administrator | Team, roles, passwords, talent overview |
| Agency | Talent Manager | Find creators, send requests, can be proposed as manager |
| Agency | Coordinator | View talent and request status |
| Agency | Account Lead | Approach brands, own the brand relationship, submit pitches |
| Agency | Campaign Manager | Find and invite creators for won campaigns, track the sourced deals |
| Creator | Scheduler | Calendar, invite titles and dates, suggestions |
| Creator | Negotiator | Scheduler plus briefs, chat, terms, apply, counter |
| Creator | Operator | Negotiator plus invites, events, deliverables, media kit, payment status, evidence |
| Creator | Inbox Assistant | Read chat, send text |
| Creator | Content Uploader | Upload and submit deliverables |

### 9.5 Builder screen

```text
┌ New role ──────────────────────────────────────────────────────────────────────┐
│ Name [Mumbai Chat Only]   Applies to [Mumbai ▾]   Start from [blank ▾]         │
├───────────────────────────────────────────┬────────────────────────────────────┤
│ 🔎 Search permissions                     │ SUMMARY                            │
│ ▸ Discover                          0/14  │ Read and send text and links in    │
│ ▾ Inbox                             4/23  │ threads they are part of, Mumbai.  │
│    ☑ View threads        [own ▾]     R0   │ Cannot send documents, media or    │
│    ☑ Read messages       [own ▾]     R0   │ voice, export, or open Deals.      │
│    ☑ Send text           [own ▾]     R2   │                                    │
│    ☑ Send links          [own ▾]     R2   │ Warnings: none                     │
│    ☐ Send documents                  R2   │ Affects: 0 members                 │
│    ☐ Send images and video           R2   │                                    │
│    ☐ Export chat                     R3   │ [Preview as member]                │
│ ▸ Deals                             0/9   │ [Cancel]  [Save role ⚡]            │
└───────────────────────────────────────────┴────────────────────────────────────┘
```


---

## 10. Permission catalog: company side

**How to read.** Key format is `org.module.feature.action`. **Scope:** o = own, b = branch, c = company. **Risk:** R0–R3 (⚡ on every R3). **Needs:** auto-added dependencies, written without the `org.` prefix. **Kind:** B = brand, A = agency.

### 10.1 Dashboard

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.dashboard.home.view` | Open the dashboard | o b c | R0 | | B A |
| `org.dashboard.tasks.view` | My pending actions | o | R0 | dashboard.home.view | B A |
| `org.dashboard.pipeline.view` | Brief, invite and deal counts | o b c | R0 | dashboard.home.view | B |
| `org.dashboard.money.view` | Spend, held and released totals | b c | R0 | payments.summary.view | B |
| `org.dashboard.team.view` | Team activity and seats | b c | R0 | team.members.view | B A |
| `org.dashboard.talent.view` | Represented creators and requests | b c | R0 | talent.roster.view | A |

### 10.2 Discover Creators

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.discover.search.run` | Search with basic filters | c | R0 | | B |
| `org.discover.search.advanced` | Audience, engagement, radius, past brands | c | R0 | discover.search.run | B |
| `org.discover.search.smart` | Natural-language search | c | R0 | discover.search.run | B |
| `org.discover.mediakit.view` | Open a media kit | c | R0 | discover.search.run | B |
| `org.discover.mediakit.view_audience` | Audience breakdown | c | R0 | discover.mediakit.view | B |
| `org.discover.mediakit.view_rates` | Public rate card | c | R0 | discover.mediakit.view | B |
| `org.discover.mediakit.view_history` | Our past work with this creator | b c | R0 | discover.mediakit.view | B |
| `org.discover.shortlists.create` | Create shortlists | o b c | R1 | discover.search.run | B |
| `org.discover.shortlists.edit` | Add, remove, rename | o b c | R1 | discover.shortlists.create | B |
| `org.discover.shortlists.share` | Share with colleagues | b c | R1 | discover.shortlists.create | B |
| `org.discover.searches.save` | Save searches | o | R1 | discover.search.run | B |
| `org.discover.searches.alerts` | Alerts for new matches | o | R1 | discover.searches.save | B |
| `org.discover.compare.use` | Compare creators | c | R0 | discover.mediakit.view | B |
| `org.discover.list.export` | Export a creator list (logged, daily limit) | b c | R3 | discover.shortlists.create | B |

### 10.3 Outreach

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.outreach.status.view` | See who owns a creator (name and branch) | c | R0 | discover.search.run | B |
| `org.outreach.claim.take` | Take a 30-minute claim | o | R1 | outreach.status.view | B |
| `org.outreach.claim.release` | Release my claim | o | R1 | outreach.claim.take | B |
| `org.outreach.invite.send` | Send one invite | o b | R2 | outreach.claim.take | B |
| `org.outreach.invite.send_bulk` | Invite many at once | o b | R2 | outreach.invite.send | B |
| `org.outreach.invite.withdraw` | Withdraw an invite | o b c | R2 | outreach.invite.send | B |
| `org.outreach.handoff.request` | Ask for a creator | o | R1 | outreach.status.view | B |
| `org.outreach.handoff.respond` | Approve or refuse for my relationship | o | R1 | outreach.claim.take | B |
| `org.outreach.handoff.escalate_decide` | Decide escalated requests | b c | R1 | outreach.status.view | B |
| `org.outreach.delegation.give` | Delegate one brief to a colleague | o | R1 | outreach.claim.take | B |
| `org.outreach.owner.reassign` | Force a new relationship owner | b c | R3 | outreach.status.view | B |
| `org.outreach.rules.edit` | Claim minutes, cooldown, inactivity, manager lock | c | R2 | settings.general.view | B |

### 10.4 Briefs

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.briefs.list.view` | See briefs | o b c | R0 | | B |
| `org.briefs.budget.view` | See budget and cap | o b c | R0 | briefs.list.view | B |
| `org.briefs.draft.create` | Create a draft | o b | R1 | briefs.list.view | B |
| `org.briefs.draft.edit` | Edit text and requirements | o b c | R1 | briefs.draft.create | B |
| `org.briefs.draft.edit_budget` | Change budget | o b c | R1 | briefs.budget.view, briefs.draft.edit | B |
| `org.briefs.draft.attach_files` | Attach files | o b c | R1 | briefs.draft.edit | B |
| `org.briefs.draft.duplicate` | Duplicate | o b c | R1 | briefs.draft.create | B |
| `org.briefs.draft.delete` | Delete an unpublished draft | o b c | R1 | briefs.draft.create | B |
| `org.briefs.brief.publish` | Publish within budget cap | o b c | R2 | briefs.draft.edit | B |
| `org.briefs.brief.request_publish` | Ask approval to publish over cap | o b | R1 | briefs.draft.edit | B |
| `org.briefs.brief.close` | Close (rejects open applications) | o b c | R2 | briefs.list.view | B |
| `org.briefs.applicants.view` | Applicants and pitches | o b c | R0 | briefs.list.view | B |
| `org.briefs.applicants.view_quotes` | Quoted rates | o b c | R0 | briefs.applicants.view | B |
| `org.briefs.applicants.shortlist` | Internal shortlist | o b c | R1 | briefs.applicants.view | B |
| `org.briefs.applicants.accept` | Accept (opens chat) | o b c | R2 | briefs.applicants.view | B |
| `org.briefs.applicants.reject` | Reject | o b c | R2 | briefs.applicants.view | B |
| `org.briefs.invitees.view` | Invited tab | o b c | R0 | briefs.list.view | B |

### 10.5 Events

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.events.list.view` | See events | o b c | R0 | | B |
| `org.events.draft.create` | Create a draft | o b | R1 | events.list.view | B |
| `org.events.draft.edit` | Details, venue, deliverables, capacity | o b c | R1 | events.draft.create | B |
| `org.events.event.publish` | Publish | o b c | R2 | events.draft.edit | B |
| `org.events.event.cancel` | Cancel | o b c | R2 | events.list.view | B |
| `org.events.walkins.decide` | Approve or reject walk-ins | o b c | R2 | events.list.view | B |
| `org.events.invitees.edit` | Edit the invite list | o b c | R2 | outreach.invite.send | B |
| `org.events.attendance.mark` | Attended or no-show | o b c | R1 | events.list.view | B |
| `org.events.deal.attach` | Attach paid participation | o b c | R1 | deals.deal.create | B |

### 10.6 Roster

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.roster.list.view` | Saved and past creators with owners | o b c | R0 | | B |
| `org.roster.notes.write` | Internal notes | o b c | R1 | roster.list.view | B |
| `org.roster.tags.edit` | Tag creators | o b c | R1 | roster.list.view | B |
| `org.roster.relationship.end` | End a relationship | o b c | R2 | roster.list.view | B |
| `org.roster.list.export` | Export roster (logged, limited) | c | R3 | roster.list.view | B |

### 10.7 Inbox

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.inbox.threads.view` | See my threads or threads in scope | o b c | R0 | | B A |
| `org.inbox.threads.open_privileged` | Open a thread without being a participant (logged, banner) | b c | R3 | inbox.threads.view | B |
| `org.inbox.messages.read` | Read messages | o b c | R0 | inbox.threads.view | B A |
| `org.inbox.messages.send_text` | Send text | o b c | R2 | inbox.messages.read | B A |
| `org.inbox.messages.send_link` | Send links | o b c | R2 | inbox.messages.send_text | B A |
| `org.inbox.messages.send_document` | Send PDF, DOCX, XLSX | o b c | R2 | inbox.messages.read | B A |
| `org.inbox.messages.send_media` | Send images and video | o b c | R2 | inbox.messages.read | B A |
| `org.inbox.messages.send_voice` | Send voice notes | o b c | R2 | inbox.messages.read | B A |
| `org.inbox.files.download` | Download attachments | o b c | R0 | inbox.messages.read | B A |
| `org.inbox.messages.react` | React | o b c | R1 | inbox.messages.read | B A |
| `org.inbox.messages.pin` | Pin | o b c | R1 | inbox.messages.read | B A |
| `org.inbox.messages.edit_own` | Edit own within 10 minutes | o | R2 | inbox.messages.send_text | B A |
| `org.inbox.messages.delete_own` | Delete own (leaves a marker) | o | R2 | inbox.messages.send_text | B A |
| `org.inbox.participants.add` | Add a colleague | o b c | R1 | inbox.threads.view | B A |
| `org.inbox.participants.remove` | Remove a colleague | o b c | R1 | inbox.participants.add | B A |
| `org.inbox.participants.set_primary` | Change the named contact | b c | R2 | inbox.participants.add | B A |
| `org.inbox.notes.read` | Read internal notes | o b c | R0 | inbox.threads.view | B A |
| `org.inbox.notes.write` | Write internal notes | o b c | R1 | inbox.notes.read | B A |
| `org.inbox.search.use` | Search messages | o b c | R0 | inbox.messages.read | B A |
| `org.inbox.ai.summarize` | AI summary | o b c | R1 | inbox.messages.read | B A |
| `org.inbox.contract.propose` | "Propose contract" button | o b c | R1 | contracts.draft.create | B |
| `org.inbox.chat.export` | Export chat as PDF | b c | R3 | inbox.messages.read | B A |

> **Your example:** `read`, `send_text` and `send_link` without `send_document` lets an employee type in the chat while the attach-document button shows 🔒. The API also refuses the upload request.

### 10.8 Deals

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.deals.list.view` | See deals | o b c | R0 | | B |
| `org.deals.overview.view` | Open a deal | o b c | R0 | deals.list.view | B |
| `org.deals.people.view` | People & Access tab | o b c | R0 | deals.overview.view | B |
| `org.deals.activity.view` | Activity log | o b c | R0 | deals.overview.view | B |
| `org.deals.deal.create` | Create a deal room from a thread | o b c | R1 | inbox.threads.view | B |
| `org.deals.owner.change` | Change owner and backup | b c | R2 | deals.people.view | B |
| `org.deals.participants.edit` | Approvers and watchers | o b c | R1 | deals.people.view | B |
| `org.deals.deal.cancel` | Cancel before activation | o b c | R3 | deals.overview.view | B |
| `org.deals.deal.complete` | Mark complete | o b c | R2 | deals.overview.view | B |

### 10.9 Contracts

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.contracts.terms.view` | Clauses, deliverables, dates | o b c | R0 | deals.overview.view | B |
| `org.contracts.amounts.view` | Amounts and milestones | o b c | R0 | contracts.terms.view | B |
| `org.contracts.draft.create` | Start a version | o b c | R1 | contracts.terms.view | B |
| `org.contracts.draft.edit_clauses` | Edit clauses | o b c | R1 | contracts.draft.create | B |
| `org.contracts.draft.edit_deliverables` | Deliverables and acceptance criteria | o b c | R1 | contracts.draft.create | B |
| `org.contracts.draft.edit_amounts` | Amounts and milestones | o b c | R1 | contracts.amounts.view, contracts.draft.create | B |
| `org.contracts.version.send` | Send within approval limit | o b c | R2 | contracts.draft.create | B |
| `org.contracts.version.request_approval` | Above limit: ask for approval | o b | R1 | contracts.draft.create | B |
| `org.contracts.version.withdraw` | Withdraw a sent version | o b c | R2 | contracts.version.send | B |
| `org.contracts.changes.request` | Request changes | o b c | R2 | contracts.terms.view | B |
| `org.contracts.changes.resolve` | Resolve change requests | o b c | R1 | contracts.draft.create | B |
| `org.contracts.signature.sign` | Sign (signatory flag + limit) | b c | R3 | contracts.amounts.view | B |
| `org.contracts.signature.countersign` | Second signature above the limit | b c | R3 | contracts.amounts.view | B |
| `org.contracts.snapshot.download` | Signed PDF | o b c | R0 | contracts.terms.view | B |

### 10.10 Deliverables

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.deliverables.list.view` | Deliverables and due dates | o b c | R0 | deals.overview.view | B |
| `org.deliverables.files.view` | Open submissions | o b c | R0 | deliverables.list.view | B |
| `org.deliverables.review.comment` | Comment | o b c | R2 | deliverables.files.view | B |
| `org.deliverables.review.request_changes` | Request changes (uses a round) | o b c | R2 | deliverables.files.view | B |
| `org.deliverables.review.approve` | Approve | o b c | R2 | deliverables.files.view | B |
| `org.deliverables.review.reject` | Final reject after rounds are used | b c | R3 | deliverables.files.view | B |
| `org.deliverables.dates.extend` | Agree a new date | o b c | R2 | deliverables.list.view | B |

### 10.11 Payments

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.payments.status.view` | Funding status chip | o b c | R0 | deals.overview.view | B |
| `org.payments.summary.view` | Totals only | o b c | R0 | payments.status.view | B |
| `org.payments.amounts.view` | Every hold and release | o b c | R0 | payments.summary.view | B |
| `org.payments.ledger.view` | Ledger | b c | R0 | payments.amounts.view | B |
| `org.payments.hold.place` | Place a protected hold (funder flag) | b c | R3 | payments.amounts.view | B |
| `org.payments.release.execute` | Release up to release limit | o b c | R3 | payments.amounts.view | B |
| `org.payments.release.second_approve` | Second approval above limit | b c | R3 | payments.amounts.view | B |
| `org.payments.refund.request` | Request a refund | o b c | R2 | payments.amounts.view | B |
| `org.payments.refund.approve` | Approve a refund | b c | R3 | payments.amounts.view | B |
| `org.payments.invoices.download` | Invoices and receipts | b c | R0 | payments.amounts.view | B |
| `org.payments.methods.view` | Saved methods, masked | c | R0 | | B |
| `org.payments.methods.manage` | Add or remove methods | c | R3 | payments.methods.view | B |

### 10.12 Approvals

Nobody decides their own request (already a database constraint).

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.approvals.queue.view` | Open the queue | o b c | R0 | | B A |
| `org.approvals.brief_publish.decide` | Over-cap briefs | b c | R2 | approvals.queue.view | B |
| `org.approvals.event_publish.decide` | Events | b c | R2 | approvals.queue.view | B |
| `org.approvals.contract_send.decide` | Over-limit contracts | b c | R2 | approvals.queue.view, contracts.amounts.view | B |
| `org.approvals.release.decide` | Second release approvals | b c | R3 | approvals.queue.view, payments.amounts.view | B |
| `org.approvals.refund.decide` | Refunds | b c | R3 | approvals.queue.view, payments.amounts.view | B |
| `org.approvals.access_request.decide` | Cross-branch access requests | b c | R2 | approvals.queue.view | B A |
| `org.approvals.policy.edit` | Which approvals are on, and caps | c | R3 | settings.general.view | B A |

### 10.13 Disputes

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.disputes.status.view` | Stage of a dispute | o b c | R0 | deals.overview.view | B |
| `org.disputes.details.view` | Evidence, statements, scores | o b c | R0 | disputes.status.view | B |
| `org.disputes.dispute.request` | Ask someone to raise | o b | R1 | disputes.status.view | B |
| `org.disputes.dispute.raise` | Raise (freezes funds) | b c | R3 | disputes.details.view | B |
| `org.disputes.evidence.upload` | Upload evidence | o b c | R2 | disputes.details.view | B |
| `org.disputes.statement.write` | Company statement | o b c | R2 | disputes.details.view | B |
| `org.disputes.outcome.decide` | Accept or reject the AI outcome (limit) | b c | R3 | disputes.details.view | B |
| `org.disputes.pack.export` | Dispute pack PDF | o b c | R3 | disputes.details.view | B |

### 10.14 Reviews, Calendar, Portfolio

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.reviews.received.view` | Reviews received | b c | R0 | | B A |
| `org.reviews.review.draft` | Draft a review | o b c | R1 | deals.overview.view | B |
| `org.reviews.review.submit` | Submit | o b c | R2 | reviews.review.draft | B |
| `org.reviews.reply.post` | Public reply | c | R2 | reviews.received.view | B A |
| `org.reviews.abuse.report` | Report abuse | b c | R1 | reviews.received.view | B A |
| `org.calendar.entries.view` | See calendar | o b c | R0 | | B A |
| `org.calendar.entries.create` | Add entries | o b c | R1 | calendar.entries.view | B A |
| `org.calendar.entries.edit` | Edit entries | o b c | R1 | calendar.entries.create | B A |
| `org.calendar.external.sync` | Sync own Google or Outlook | o | R1 | calendar.entries.view | B A |
| `org.portfolio.draft.view` | Unpublished changes | c | R0 | | B A |
| `org.portfolio.basics.edit` | Name, tagline, description, website | c | R1 | portfolio.draft.view | B A |
| `org.portfolio.media.edit` | Logo, cover, gallery | c | R1 | portfolio.draft.view | B A |
| `org.portfolio.branch_section.edit` | Own branch's section | b | R1 | portfolio.draft.view | B A |
| `org.portfolio.case_studies.edit` | Case studies (creator consent needed) | c | R1 | portfolio.draft.view | B A |
| `org.portfolio.changes.publish` | Publish | c | R2 | portfolio.draft.view | B A |

### 10.15 Team and access

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.team.members.view` | Members, roles, branches | b c | R0 | | B A |
| `org.team.members.view_contact` | Contact Gmail | b c | R0 | team.members.view | B A |
| `org.team.staff.create` | Create a staff account | b c | R3 | passwords.initial.set, team.members.view | B A |
| `org.team.staff.edit` | Name, title, Gmail | b c | R2 | team.members.view | B A |
| `org.team.members.assign_role` | Assign or remove roles | b c | R3 | team.roles.view | B A |
| `org.team.members.change_branch` | Home branch | b c | R2 | team.members.view | B A |
| `org.team.members.suspend` | Suspend, end sessions | b c | R3 | team.members.view | B A |
| `org.team.members.reactivate` | Reactivate | b c | R3 | team.members.suspend | B A |
| `org.team.members.offboard` | Offboard and queue their work | b c | R3 | team.members.suspend | B A |
| `org.team.reassignment.decide` | Work the reassignment queue | b c | R2 | team.members.view | B A |
| `org.team.roles.view` | See roles | b c | R0 | | B A |
| `org.team.roles.create` | Create roles | b c | R3 | team.roles.view | B A |
| `org.team.roles.edit` | Edit roles | b c | R3 | team.roles.view | B A |
| `org.team.roles.archive` | Archive roles | b c | R3 | team.roles.view | B A |
| `org.team.authority.set_flags` | Signatory and funder flags | b c | R3 | team.members.view | B |
| `org.team.authority.set_limits` | Money limits, never above own | b c | R3 | team.members.view | B |
| `org.team.overrides.manage` | Per-member allow and deny | b c | R3 | team.roles.view | B A |
| `org.team.effective.view` | Anyone's effective access, "who has this" | b c | R0 | team.roles.view | B A |

### 10.16 Passwords and sign-in

Nobody uses these on themselves, on the owner, or on someone they may not manage.

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.passwords.status.view` | Last reset, failures, locked | b c | R0 | team.members.view | B A |
| `org.passwords.initial.set` | Set the first password | b c | R3 | passwords.status.view | B A |
| `org.passwords.password.reset` | Reset (ends sessions) | b c | R3 | passwords.status.view | B A |
| `org.passwords.sessions.revoke` | Force logout | b c | R3 | passwords.status.view | B A |
| `org.passwords.account.unlock` | Unlock after failures | b c | R2 | passwords.status.view | B A |
| `org.passwords.mfa.reset` | Reset a lost authenticator | b c | R3 | passwords.status.view | B A |
| `org.passwords.policy.edit` | Length, expiry, session hours, 2FA rule | c | R3 | passwords.status.view | B A |

### 10.17 Branches, audit, settings

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.branches.list.view` | See branches | c | R0 | | B A |
| `org.branches.branch.create` | Create | c | R2 | branches.list.view | B A |
| `org.branches.branch.edit` | Rename, city, timezone | b c | R1 | branches.list.view | B A |
| `org.branches.branch.archive` | Archive | c | R3 | branches.list.view | B A |
| `org.branches.budgets.view` | See budgets | b c | R0 | branches.list.view | B |
| `org.branches.budgets.set` | Set budgets within own spend limit | b c | R3 | branches.budgets.view | B |
| `org.audit.own.view` | My own actions | o | R0 | | B A |
| `org.audit.activity.view` | Activity in scope | b c | R0 | | B A |
| `org.audit.money.view` | Payment entries | b c | R0 | audit.activity.view | B |
| `org.audit.security.view` | Sign-ins, resets, role changes | c | R0 | audit.activity.view | B A |
| `org.audit.log.export` | Export audit log | c | R3 | audit.activity.view | B A |
| `org.settings.general.view` | See settings | c | R0 | | B A |
| `org.settings.general.edit` | Timezone, currency display, locale | c | R2 | settings.general.view | B A |
| `org.settings.notifications.edit` | Routing rules | c | R1 | settings.general.view | B A |
| `org.settings.retention.edit` | Data retention | c | R3 | settings.general.view | B A |

Personal notification preferences need no permission.

### 10.18 Agency talent

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.talent.roster.view` | Represented creators and their staffer | b c | R0 | | A |
| `org.talent.creators.search` | Creators open to agencies | c | R0 | | A |
| `org.talent.requests.view` | Sent requests and replies | b c | R0 | | A |
| `org.talent.requests.send` | Propose a staffer to a creator | b c | R2 | talent.creators.search, team.members.view | A |
| `org.talent.requests.withdraw` | Withdraw a pending request | b c | R2 | talent.requests.view | A |
| `org.talent.staffer.propose_swap` | Propose a replacement (creator must accept) | b c | R2 | talent.roster.view | A |
| `org.talent.representation.end` | End a representation | c | R3 | talent.roster.view | A |
| `org.talent.notes.write` | Agency-internal notes | b c | R1 | talent.roster.view | A |
| `org.talent.manager.eligible` | May be proposed as a creator's manager | o | R1 | | A |
| `org.talent.opportunities.view` | Invites and applications the creator shares | o b c | R0 | talent.roster.view | A |
| `org.talent.deals.view_status` | Deal titles, brands, status, due dates the creator shares | o b c | R0 | talent.roster.view | A |
| `org.talent.deals.view_terms` | Shared contract terms and deliverables | o b c | R0 | talent.deals.view_status | A |
| `org.talent.deals.view_amounts` | Shared amounts | b c | R0 | talent.deals.view_terms | A |

The four keys above work only where the creator has also switched that item on (15A.6). No `org.talent.*` key opens a creator's workspace, chat or payout details. What a staffer can **do** for a creator comes only from the creator-side role.

### 10.19 👑 Owner-only (not grantable)

| Key | Action |
|---|---|
| `org.owner.ownership.transfer` | Transfer ownership |
| `org.owner.company.close` | Close the company |
| `org.owner.verification.submit` | Submit legal verification |
| `org.owner.billing.manage` | CollaboNet plan and billing |
| `org.owner.recovery.edit` | Recovery contacts |

### 10.20 Agency: opportunities, brands, pitches and campaigns

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.opportunities.briefs.view` | Open briefs, with the fields creators see | c | R0 | | A |
| `org.opportunities.events.view` | Open events | c | R0 | | A |
| `org.opportunities.briefs.save` | Save briefs for the team | o b c | R1 | opportunities.briefs.view | A |
| `org.opportunities.roster.match` | Match briefs to represented creators | b c | R0 | opportunities.briefs.view, talent.roster.view | A |
| `org.brands.directory.view` | Brands that accept agency approaches | c | R0 | | A |
| `org.brands.approach.send` | Approach a brand | o b c | R2 | brands.directory.view | A |
| `org.brands.approach.withdraw` | Withdraw an approach | o b c | R2 | brands.approach.send | A |
| `org.brands.lead.change` | Change the agency's account lead for a brand | b c | R2 | brands.directory.view | A |
| `org.pitches.list.view` | See pitches | o b c | R0 | | A |
| `org.pitches.draft.create` | Start a pitch | o b | R1 | pitches.list.view | A |
| `org.pitches.draft.edit` | Edit a pitch and its proposed fee | o b c | R1 | pitches.draft.create | A |
| `org.pitches.pitch.submit` | Send a pitch to the brand | o b c | R2 | pitches.draft.edit | A |
| `org.pitches.pitch.withdraw` | Withdraw a pitch | o b c | R2 | pitches.list.view | A |
| `org.campaigns.list.view` | Won campaigns | o b c | R0 | | A |
| `org.campaigns.creators.search` | Find creators for a campaign | c | R0 | campaigns.list.view | A |
| `org.campaigns.creators.invite` | Ask a creator to be put forward | o b c | R2 | campaigns.creators.search | A |
| `org.campaigns.creators.propose` | Send a consenting creator to the brand | o b c | R2 | campaigns.creators.invite | A |
| `org.campaigns.creators.remove` | Remove a creator before signing | o b c | R2 | campaigns.creators.invite | A |
| `org.campaigns.fee.view` | See fee terms | o b c | R0 | campaigns.list.view | A |
| `org.campaigns.fee.set` | Set or change the fee | b c | R3 | campaigns.fee.view | A |
| `org.campaigns.deals.view` | Terms, status, deliverables and amounts of sourced deals | o b c | R0 | campaigns.list.view | A |
| `org.campaigns.mandate.end` | Leave a campaign | b c | R3 | campaigns.list.view | A |

### 10.21 Brand: working with agencies

| Key | Action | Scope | Risk | Needs | Kind |
|---|---|---|---|---|---|
| `org.agencies.directory.view` | Browse agencies | c | R0 | | B |
| `org.agencies.requests.decide` | Accept or decline an agency approach | b c | R2 | agencies.directory.view | B |
| `org.agencies.brief.set_access` | Who can see a brief: open, invited, none | o b c | R1 | briefs.draft.edit | B |
| `org.agencies.brief.invite` | Invite an agency to a brief | o b c | R2 | agencies.directory.view, briefs.list.view | B |
| `org.agencies.pitches.view` | Read pitches | o b c | R0 | briefs.list.view | B |
| `org.agencies.pitches.decide` | Award or decline a pitch | o b c | R2 | agencies.pitches.view | B |
| `org.agencies.creators.view` | See proposed creators | o b c | R0 | agencies.pitches.view | B |
| `org.agencies.creators.decide` | Approve or reject a proposed creator | o b c | R2 | agencies.creators.view, outreach.claim.take | B |
| `org.agencies.mandate.end` | End a campaign mandate | o b c | R2 | agencies.pitches.view | B |
| `org.agencies.lead.change` | Change the brand's owner of an agency relationship | b c | R2 | agencies.directory.view | B |
| `org.agencies.link.end` | End or block an agency relationship | c | R3 | agencies.directory.view | B |

Chat with agencies uses the `org.inbox.*` keys, scoped to agency threads.

---

## 11. Permission catalog: creator side

No scopes: a creator is one business. Narrowing uses per-deal and per-item overrides. **Binding** actions wait for the creator when **Ask me first** is on. 🎬 rows can never be put in a role.

| Key | Action | Risk | Binding | Needs (without `creator.`) |
|---|---|---|---|---|
| **Dashboard and Find Work** | | | | |
| `creator.dashboard.home.view` | Dashboard | R0 | | |
| `creator.dashboard.money.view` | Earnings widgets | R0 | | money.amounts.view |
| `creator.findwork.briefs.view` | Open briefs | R0 | | |
| `creator.findwork.briefs.save` | Save for later | R1 | | findwork.briefs.view |
| `creator.findwork.briefs.apply` | Apply with pitch and quote | R2 | ✅ | findwork.briefs.view |
| `creator.findwork.applications.withdraw` | Withdraw | R2 | ✅ | findwork.briefs.apply |
| `creator.findwork.events.view` | Walk-in events | R0 | | |
| `creator.findwork.events.join` | Join | R2 | ✅ | findwork.events.view |
| `creator.findwork.events.leave` | Cancel registration | R2 | ✅ | findwork.events.join |
| **Invites** | | | | |
| `creator.invites.list.view` | Titles, brand, dates | R0 | | |
| `creator.invites.details.view` | Full details and offer | R0 | | invites.list.view |
| `creator.invites.reply.suggest` | Suggest a reply to the creator | R1 | | invites.list.view |
| `creator.invites.invite.accept` | Accept | R2 | ✅ | invites.details.view |
| `creator.invites.invite.decline` | Decline | R2 | ✅ | invites.details.view |
| `creator.invites.applications.view` | Application statuses | R0 | | |
| **Inbox** | | | | |
| `creator.inbox.threads.view` | See threads | R0 | | |
| `creator.inbox.messages.read` | Read | R0 | | inbox.threads.view |
| `creator.inbox.messages.send_text` | Send text, labeled Manager | R2 | | inbox.messages.read |
| `creator.inbox.messages.send_link` | Send links | R2 | | inbox.messages.send_text |
| `creator.inbox.messages.send_document` | Send documents | R2 | | inbox.messages.read |
| `creator.inbox.messages.send_media` | Images and video | R2 | | inbox.messages.read |
| `creator.inbox.messages.send_voice` | Voice notes | R2 | | inbox.messages.read |
| `creator.inbox.files.download` | Download | R0 | | inbox.messages.read |
| `creator.inbox.messages.react` | React | R1 | | inbox.messages.read |
| `creator.inbox.messages.pin` | Pin | R1 | | inbox.messages.read |
| `creator.inbox.messages.delete_own` | Delete own | R2 | | inbox.messages.send_text |
| `creator.inbox.side_channel.read` | Private creator-manager channel | R0 | | inbox.threads.view |
| `creator.inbox.side_channel.write` | Write there | R1 | | inbox.side_channel.read |
| `creator.inbox.search.use` | Search | R0 | | inbox.messages.read |
| `creator.inbox.ai.summarize` | AI summary | R1 | | inbox.messages.read |
| **Deals and contracts** | | | | |
| `creator.deals.list.view` | Deals list | R0 | | |
| `creator.deals.overview.view` | Deal overview | R0 | | deals.list.view |
| `creator.deals.activity.view` | Deal activity | R0 | | deals.overview.view |
| `creator.contracts.terms.view` | Clauses and dates | R0 | | deals.overview.view |
| `creator.contracts.amounts.view` | Amounts | R0 | | contracts.terms.view |
| `creator.contracts.version.propose` | Propose or counter | R2 | | contracts.terms.view |
| `creator.contracts.changes.request` | Request changes | R2 | | contracts.terms.view |
| `creator.contracts.version.accept` | Accept a version | R3 | ✅ | contracts.amounts.view |
| `creator.contracts.signature.sign_delegated` | Sign within cap ⚡ | R3 | ✅ | contracts.version.accept |
| `creator.contracts.snapshot.download` | Signed PDF | R0 | | contracts.terms.view |
| **Deliverables** | | | | |
| `creator.deliverables.list.view` | Deliverables and dates | R0 | | deals.overview.view |
| `creator.deliverables.draft.upload` | Upload a private draft | R1 | | deliverables.list.view |
| `creator.deliverables.work.submit` | Submit to the brand | R2 | ✅ | deliverables.draft.upload |
| `creator.deliverables.work.resubmit` | Resubmit | R2 | ✅ | deliverables.work.submit |
| `creator.deliverables.comments.reply` | Reply to comments | R2 | | deliverables.list.view |
| `creator.deliverables.dates.request_extension` | Ask for more time | R2 | | deliverables.list.view |
| **Money** | | | | |
| `creator.money.status.view` | Funding and release status | R0 | | deals.overview.view |
| `creator.money.amounts.view` | Amounts | R0 | | money.status.view |
| `creator.money.earnings.view` | Earnings history | R0 | | money.amounts.view |
| `creator.money.invoices.download` | Invoices | R0 | | money.amounts.view |
| 🎬 `creator.money.payout.view` | Payout, bank, tax | R4 | | |
| 🎬 `creator.money.payout.change` | Change payout (48 h cooling-off) ⚡ | R4 | | |
| 🎬 `creator.money.tax.edit` | Tax details | R4 | | |
| **Disputes and reviews** | | | | |
| `creator.disputes.status.view` | Stage | R0 | | deals.overview.view |
| `creator.disputes.details.view` | Evidence and scores | R0 | | disputes.status.view |
| `creator.disputes.evidence.prepare` | Upload evidence | R2 | | disputes.details.view |
| `creator.disputes.statement.draft` | Draft statement | R1 | | disputes.details.view |
| `creator.disputes.pack.export` | Dispute pack | R3 | | disputes.details.view |
| 🎬 `creator.disputes.dispute.raise` | Raise ⚡ | R4 | ✅ | |
| 🎬 `creator.disputes.outcome.decide` | Decide outcome ⚡ | R4 | ✅ | |
| `creator.reviews.received.view` | Reviews received | R0 | | |
| `creator.reviews.review.draft` | Draft | R1 | | deals.overview.view |
| 🎬 `creator.reviews.review.submit` | Submit ⚡ | R4 | ✅ | |
| 🎬 `creator.reviews.platform_feedback.view` | Private platform feedback | R4 | | |
| **Network and calendar** | | | | |
| `creator.network.directory.view` | Browse creators | R0 | | |
| `creator.network.connections.view` | Connections and collabs | R0 | | |
| `creator.network.requests.draft` | Draft a request | R1 | | network.directory.view |
| 🎬 `creator.network.requests.send` | Send a request | R4 | ✅ | |
| 🎬 `creator.network.requests.decide` | Accept or decline | R4 | ✅ | |
| `creator.calendar.entries.view` | Calendar | R0 | | |
| `creator.calendar.entries.create` | Add entries | R1 | | calendar.entries.view |
| `creator.calendar.entries.edit` | Edit entries | R1 | | calendar.entries.create |
| **Profile** | | | | |
| `creator.profile.mediakit.view` | Editor | R0 | | |
| `creator.profile.mediakit.edit_bio` | Bio, headline, languages | R2 | | profile.mediakit.view |
| `creator.profile.mediakit.edit_portfolio` | Portfolio items | R2 | | profile.mediakit.view |
| `creator.profile.mediakit.edit_platforms` | Platforms and handles | R2 | | profile.mediakit.view |
| `creator.profile.stats.refresh` | Refresh stats | R1 | | profile.mediakit.view |
| `creator.profile.rates.suggest` | Suggest rate changes | R1 | | profile.mediakit.view |
| 🎬 `creator.profile.rates.edit` | Edit rates | R4 | | |
| 🎬 `creator.profile.rate_floor.view` | Private minimum | R4 | | |
| 🎬 `creator.profile.private_notes.view` | Private notes | R4 | | |
| 🎬 `creator.profile.discoverable.toggle` | Discoverability | R4 | | |
| **Team, agency, security** | | | | |
| `creator.activity.own.view` | My own actions | R0 | | |
| `creator.activity.all.view` | Every manager's actions | R0 | | |
| `creator.team.list.view` | Names and labels of other managers | R0 | | |
| 🎬 `creator.team.managers.manage` | Invite, edit, revoke ⚡ | R4 | | |
| 🎬 `creator.team.roles.manage` | Build creator roles ⚡ | R4 | | |
| 🎬 `creator.agency.requests.decide` | Accept or decline agencies ⚡ | R4 | ✅ | |
| 🎬 `creator.agency.representation.end` | End representation ⚡ | R4 | ✅ | |
| 🎬 `creator.agency.openness.toggle` | Allow agency requests | R4 | | |
| 🎬 `creator.settings.routing.edit` | Manager first, or either | R4 | | |
| 🎬 `creator.security.settings.change` | Password, 2FA, sessions | R4 | | |
| 🎬 `creator.security.identity.view` | Identity documents | R4 | | |
| 🎬 `creator.security.identity.change` | Change identity ⚡ | R4 | | |
| **Agency campaigns and visibility** | | | | |
| `creator.agency.campaigns.view` | See agency campaign invites | R0 | | |
| 🎬 `creator.agency.campaigns.decide` | Agree to be put forward ⚡ | R4 | ✅ | |
| 🎬 `creator.agency.campaigns.withdraw` | Withdraw before signing | R4 | ✅ | |
| 🎬 `creator.agency.visibility.edit` | Choose what the agency sees | R4 | | |
| 🎬 `creator.agency.campaign_openness.toggle` | Allow invites from agencies I am not signed with | R4 | | |

**Per-manager toggles (not permissions):** Ask me first · delegated signing cap (amount, currency, optionally per deal) · access end date.

---

## 12. Dependencies, conflicts and conditions

### 12.1 Dependencies

| Rule | Detail |
|---|---|
| Sub-permissions need their view permission | Stored in `permission_dependencies`, never guessed from names |
| A dependency's scope must be at least as wide | `send_text` at branch needs `read` at branch or company |
| No cycles | Enforced by a test |
| Removing a dependency removes dependants | After confirmation |

### 12.2 Separation-of-duty conflicts

| # | Combination | Level |
|---|---|---|
| SD1 | Send a contract version and sign it | ⚠️ Warn |
| SD2 | Place hold, approve deliverable and release | ⚠️ Warn |
| SD3 | Approve a high-value deliverable and be its only releaser | ⛔ Block at runtime |
| SD4 | Decide an approval you requested | ⛔ Block (database constraint exists) |
| SD5 | Request and approve the same refund | ⛔ Block at runtime |
| SD6 | Create staff, reset passwords and assign roles | ⚠️ Warn (one person could create a ghost account and use it) |
| SD7 | Reset a password and sign in as that member | Cannot be blocked technically. Alert the member's Gmail and the owner on every reset, and force a new step-up enrolment check |
| SD8 | Raise a dispute and decide its outcome on your own deal | ⚠️ Warn |
| SD9 | Act as a creator's manager on a deal your own agency sourced | ⚠️ Disclose to creator. ⛔ Delegated signing blocked |

> **SD7 matters.** Because admins set staff passwords (D6), an admin can know an employee's password. So binding actions must depend on the employee's **own authenticator**, which the admin does not hold. Resetting that authenticator (`org.passwords.mfa.reset`) is a separate permission, is announced to the owner and the employee, and blocks signing and money actions for 24 hours.

### 12.3 Conditions

| Key | Meaning |
|---|---|
| `own_briefs` | Member owns the brief or was delegated it |
| `own_engagements` | Member participates in the thread |
| `own_deals` | Member is owner, backup or participant |
| `within_budget_cap` | Budget at or under the brief cap |
| `within_approval_limit` | Contract total at or under the member's limit |
| `within_signing_limit` | Otherwise a second signature |
| `within_release_limit` | Otherwise a second approval |
| `within_spend_limit` | For budget setting |
| `summary_only` | Totals without line items |
| `logged_rate_limited` | Exports: logged and capped per day |

Today `condition_key` is free text. Make it a foreign key to a `permission_conditions` table so a typo cannot create a grant that silently never matches.


---

## 13. No-collision rules

| # | Rule | Enforced by | Today |
|---|---|---|---|
| R1 | One relationship owner per (company, creator), across all branches and roles | `uq_one_live_claim` on `outreach_claims` | ✅ Exists |
| R2 | One thread per (company, creator) | `uq_thread_brand_creator` on `chat_threads` | ✅ Exists |
| R3 | **One contact per (company, manager).** If Riya owns creator A managed by Max, a colleague cannot open a parallel line to Max for creator B | New check at claim time | ❌ New |
| R4 | One active agency per creator | Partial unique index on representations | ❌ New |
| R5 | One manager row per (creator, user) | `uq_creator_manager_live` | ✅ Exists |
| R6 | One agency staffer per creator | Partial unique index on `creator_managers(creator_id)` where `via_org_id` is set and not revoked | ❌ New |
| R7 | A staff account belongs to one company | `managed_by_org_id` and one membership | ❌ New |
| R8 | An agency cannot request a creator who already has an agency | Check at send time | ❌ New |
| R9 | One relationship per (brand, agency), with one owner on each side. Agency branches never approach the same brand in parallel | Unique index on the link | ❌ New |
| R10 | One live pitch or mandate per (brief, agency) | Partial unique index | ❌ New |
| R11 | One live route per (brief, creator): own application, brand invite, or one agency | Lock on the pair plus a check across the three tables | ❌ New. Applications and invitations are each unique today, not across each other |
| R12 | A creator with an agency cannot be put forward by another agency | Check at invite, propose and approval | ❌ New |
| R13 | R1 and R3 also apply when a brand approves a proposed creator | Claim taken at approval | ❌ New |

Different companies never block each other: Brand A and Brand B can both work with the same creator.

### 13.1 Claim lifecycle

```mermaid
stateDiagram-v2
    [*] --> available
    available --> claimed: member opens Invite
    claimed --> available: abandoned or lock expires
    claimed --> invited: invite sent
    invited --> engaged: accepted
    invited --> available: expired or withdrawn
    invited --> cooldown: creator declined
    cooldown --> available: cooldown ends
    engaged --> available: relationship ends
```

### 13.2 Two branches reach for the same creator

```mermaid
sequenceDiagram
    autonumber
    actor R as Riya, Mumbai
    actor A as Aman, Delhi
    participant S as Outreach check
    actor M as Approver
    R->>S: Invite creator
    A->>S: Invite the same creator
    S-->>R: Claim granted for 30 minutes
    S-->>A: Refused. Riya in Mumbai owns this creator
    A->>R: Request handoff or delegation with a reason
    alt Riya approves
        S-->>A: Allowed
    else No reply in 24 hours
        S->>M: Escalate to someone holding handoff.escalate_decide
        M-->>S: Decision is logged
    end
```

### 13.3 Rules

| # | Rule |
|---|---|
| 1 | The lock belongs to the company and creator, not to a person or branch |
| 2 | Claim before you write. No send path skips the claim |
| 3 | The first valid claim wins atomically. The second person is told, never queued silently |
| 4 | The creator sees one company, one thread and a named contact |
| 5 | Blocked colleagues can: ask the owner, request handoff, ask for delegation, ask to be notified |
| 6 | Handoff needs consent. 24 hours of silence escalates |
| 7 | Delegation is per brief or event and does not move the relationship |
| 8 | Release on: expiry, withdrawal, rejection, 7 idle days (warning on day 5), owner suspended or moved, relationship ended (preferred contact for 90 days) |
| 9 | After a decline the whole company waits 30 days for that brief. The creator may still apply |
| 10 | A creator's own application is never blocked. The relationship owner is added as a watcher |
| 11 | Bulk invites run the check on every creator and list the conflicts |
| 12 | Claims and conflicts stay inside the company |

**R3 is a company setting `manager_contact_lock`:** `strict` (default, blocks and offers delegation), `warn` (shows who already talks to this manager) or `off`. Strict is what was asked for. Its cost: a Delhi campaign can be delayed because Mumbai already works with the same manager on a different creator, so delegation must be one click.

### 13.4 Status chips on a creator card

| Chip | Meaning | Actions |
|---|---|---|
| 🟢 Available | No owner | Claim and invite |
| 🟡 Being contacted by Name, Branch | Claim or unanswered invite | Ask, handoff, notify me |
| 🔵 Engaged with Name, Branch | Active relationship | Ask, handoff, delegation |
| 🟣 Manager in contact with Name, Branch | R3 applies | Ask for delegation |
| ⚪ Worked with Branch before | Past relationship | Claim, previous owner is told |
| ⏳ Cooling down until date | Declined | Wait |

---

## 14. Staff accounts, passwords and step-up

### 14.1 Lifecycle

```mermaid
stateDiagram-v2
    [*] --> active: admin creates
    active --> locked: too many failed sign-ins
    locked --> active: unlock or wait
    active --> suspended: admin suspends
    suspended --> active: admin reactivates
    active --> offboarded: admin offboards
    suspended --> offboarded: admin offboards
    offboarded --> [*]
```

Accounts are never deleted: audit entries keep pointing at them.

### 14.2 Password rules

| Rule | Default |
|---|---|
| Set and reset by | `org.passwords.initial.set`, `org.passwords.password.reset`, or the owner |
| Self-change by staff | ❌ No endpoint exists |
| "Forgot password" | Shows "Ask your company administrator" |
| Minimum length | 12, checked against a common-password list. Offer a generated one |
| Storage | argon2id. Never logged, never returned after creation |
| Lockout | 5 failures in 15 minutes locks for 15 minutes |
| Rate limit | Per IP and per username |
| Error message | Same text for wrong username and wrong password |
| Reset effect | All sessions end, Gmail alert, audit entry, owner notified |
| Expiry | Off by default, configurable in policy |
| Display | Shown once to the admin |

### 14.3 Who may reset whom

```text
may_reset(admin, member)
  member is staff of admin's company
  AND member is not the owner and not the admin
  AND admin holds the reset permission at a scope covering member's branch
  AND may_manage(admin, member)          -- subset rule
```

Without the last line, a low-privilege "Password Admin" could reset a Finance head's password and sign in as them. With it, a Password Admin can only reset people with fewer permissions. To let one role reset everyone, the owner grants a dedicated flag **"may reset passwords of any member"**, shown with a red warning.

> This deserves your decision. A pure Password Admin role (only password permissions) would otherwise be able to reset almost nobody. The flag is the recommended answer.

### 14.4 Reset flow

```mermaid
sequenceDiagram
    autonumber
    actor A as Password admin
    participant API
    actor E as Employee
    A->>API: Reset password for E (own step-up code)
    API->>API: may_reset check
    API->>API: New hash, revoke all sessions, audit
    API-->>A: New password shown once
    API->>E: Gmail alert: your password was reset by A
    E->>API: Sign in with the new password
    E->>API: Binding actions still need E's own authenticator
```

### 14.5 Offboarding

1. Revoke sessions and block sign-in.
2. Revoke role assignments.
3. Release outreach claims and pending invites to the reassignment queue.
4. Reassign deals to the backup owner or queue them.
5. Cancel pending approval requests made by or waiting only on them.
6. If an agency staffer: revoke their creator manager rows and tell each creator.
7. Keep chat history, labeled with their name.

### 14.6 Step-up verification (must be built)

Today a `step_up_events` proof is created only by the demo endpoint. The web app says step-up "needs the identity provider, which is not set up". So a real account cannot currently invite members, change roles, sign, fund or release.

| Item | Design |
|---|---|
| Method v1 | TOTP authenticator app. Table `auth_factors` already exists |
| Method v2 | Passkey or biometric (WebAuthn) |
| Who | Every account that holds an R3 permission or is an owner |
| Endpoint | `POST /api/v1/security/step-up` with code, purpose, entity → single-use proof, 5 minutes |
| Recovery | One-time backup codes. Staff: `org.passwords.mfa.reset` |

---

## 15. Agency and creator representation

### 15.1 Model

```mermaid
flowchart LR
    AG["Agency company"] -->|"proposes staffer Max"| RQ["Representation request"]
    CR["Creator"] -->|"accepts and picks a role"| RQ
    RQ --> REP["Representation: active"]
    REP --> CM["creator_managers: Max, via_org_id = agency, role chosen by creator"]
    CM -->|"acts for the creator"| BR["Brands see: Max, Manager for the creator"]
    AG -. "sees who manages whom, plus what the creator shares" .- REP
```

| The creator controls | The agency controls |
|---|---|
| Whether to accept, which role, toggles, when to end | Which staffer to propose, internal staffing, when to end |

### 15.2 Request and accept

```mermaid
sequenceDiagram
    autonumber
    actor AA as Agency admin
    participant API
    actor C as Creator
    actor M as Staffer Max
    AA->>API: Find creators open to agencies
    AA->>API: Request: creator, staffer Max, message, suggested role
    API->>API: Creator has no agency and no pending request from us
    API->>C: Notification: agency wants Max to manage you
    C->>API: View agency profile and Max
    alt Accept
        C->>API: Pick or build a role, set toggles (step-up)
        API->>API: Representation active, create manager row
        API->>M: Creator workspace added
        API-->>AA: Accepted
    else Decline
        API-->>AA: Declined. 30 day cooldown
    end
```

The creator has no roles at first, so the accept screen offers templates and saves the choice as the creator's own role.
The request also lists what the agency wants to see (15A.6). All items start switched off, and the creator turns on what they accept.

### 15.3 States

```mermaid
stateDiagram-v2
    [*] --> pending: agency sends
    pending --> active: creator accepts
    pending --> declined: creator declines
    pending --> withdrawn: agency withdraws
    pending --> expired: 14 days
    active --> ended: creator or agency ends
    declined --> [*]
    withdrawn --> [*]
    expired --> [*]
    ended --> [*]
```

### 15.4 Changes and endings

| Event | What happens |
|---|---|
| Agency wants a different staffer | Swap request. Max stays until the creator accepts |
| Creator removes Max but keeps the agency | Max's access ends at once. Agency may propose someone else |
| Agency suspends or offboards Max | Max's creator access ends at once. Creator is told |
| Either side ends the representation | All that agency's manager rows revoked, pending queued actions cancelled, brands told the contact changed |
| Live deals at the end | Stay with the creator. Nothing transfers to the agency |
| Chat history | Stays with the creator. The ex-manager loses access |
| Creator already has a personal manager | Allowed alongside the agency. Routing order is the creator's setting |
| Agency closes | All its representations end |

### 15.5 What each party can see

| Data | Creator | Agency manager | Agency owner or admin | Brand |
|---|---|---|---|---|
| Representation exists | ✅ | ✅ | ✅ | Only inside that agency's campaign |
| Agency name | ✅ | ✅ | ✅ | Only inside that agency's campaign (D11) |
| Manager's name | ✅ | ✅ | ✅ | ✅ |
| Creator chats | ✅ | Per creator role | ❌ | Own side only |
| Creator's own deals and invites | ✅ | Per creator role | Only what the creator shares | Own side only |
| Agency-sourced deals | ✅ | Per creator role | ✅ terms, status, deliverables, amounts | Own side only |
| Payout and identity | ✅ | ❌ | ❌ | ❌ |

> Agency visibility is per creator and switched on by that creator. The full model is in 15A.6. Paying agency fees through the platform comes later (D14).

---

## 15A. Agency, brand and creator campaigns

### 15A.1 What an agency can do with brands

| Route | Starts when | First consent needed |
|---|---|---|
| **A. Pitch on an open brief** | The agency finds a brief in Opportunities | Brand awards the pitch |
| **B. Approach a brand** | No brief yet | Brand accepts the approach |
| **C. Brand invites an agency** | A brand wants help filling a brief | Agency accepts |

All three end in the same place: a **mandate** (the brand's permission for the agency to bring creators to one brief), then creators, then one deal per creator.

An agency manager applying to a brief **for** a creator (with the creator's role) stays what it is today: the creator's own application. It carries no agency fee and needs no mandate.

### 15A.2 Who signs and who gets paid

```mermaid
flowchart LR
    B["Brand"] -->|"mandate: scope and agency fee terms, no money moves"| A["Agency"]
    A -->|"finds and puts forward"| C["Creator"]
    B ==>|"contract and protected payment"| C
    A -. "named on the contract with the fee" .- C
```

| Question | Answer in v1 |
|---|---|
| Contract parties | Brand and creator, one deal per creator |
| Payee | The creator |
| Agency's role on the deal | Named as source, with fee terms |
| Fee payer | Declared per mandate: brand, creator, both or none |
| Fee disclosure | The creator sees every fee connected to their deal, including what the brand pays the agency. The brand sees the same |
| Fee payment | Outside the platform. The platform keeps the record |
| Agency signs? | No |

**Alternative not chosen:** the brand contracts the agency, which subcontracts creators. That needs a second contract layer, agency-held money, payouts to creators, licensing, tax handling and three-party disputes. Choose it only if agencies must receive the money. **This is the one decision to confirm before building (D18).**

### 15A.3 What agencies see of brand opportunities

| Brief or event setting | Creators | Agencies |
|---|---|---|
| `open` (default) | Find Work | Opportunities: all verified agencies |
| `invited_only` | Invited creators | Only invited agencies |
| `creators_only` | Find Work | Not shown |

An agency sees exactly the fields a creator sees: title, description, deliverables, budget as shown to creators, deadline and requirements. It never sees the budget cap, applicants, other pitches or internal notes. A brand can block a specific agency, which hides its briefs from it.

Mandates attach to **briefs** only. Agencies see events so they can plan, and an agency manager joins or accepts them for a creator through the creator's role.

Only **verified** agencies get Opportunities and Brands, because a fake agency could otherwise harvest briefs.

### 15A.4 Route A from start to finish

```mermaid
sequenceDiagram
    autonumber
    actor L as Agency account lead
    participant S as CollaboNet
    actor B as Brand owner of the brief
    actor C as Creator
    actor M as Agency campaign manager
    L->>S: Open Opportunities, choose a brief
    L->>S: Submit pitch: approach, fee terms, timeline
    S->>B: New agency pitch
    B->>S: Open discussion (creates the brand-agency link and thread)
    B->>L: Talk in that thread
    B->>S: Award the mandate
    M->>S: Find creators: our roster, or open to campaign invites
    M->>S: Invite creator, showing brief, rate and every fee
    S->>C: Campaign invite
    C->>S: Agree (creator only, step-up)
    M->>S: Propose creator to the brand
    S->>S: Check brief route (R11), agency (R12), outreach owner (R13)
    S->>B: Proposed creator with media kit
    alt Brand approves
        B->>S: Approve
        S->>S: Claim creator, open brand-creator thread, create deal, source agency
        S-->>M: Approved
        B->>C: Negotiate contract in the thread
        Note over B,C: Then the normal flow: sign, fund, deliver, release, review
    else Brand rejects
        B->>S: Reject with reason
        S-->>M: Rejected
        S-->>C: Not selected
    end
```

**Reserving the brand (R9):** the agency's first pitch or approach to a brand creates the brand-agency link as `requested` and makes that staffer the account lead. Later pitches to the same brand go through the lead, or a colleague the lead delegates to. No chat opens yet. The link becomes `linked`, with its thread, when the brand opens discussion or awards a mandate. If the brand declines and no other pitch is live, the link closes and the brand is free again after the cooldown.

A proposal does not open a brand-creator chat. Chat opens only on approval, so the "no cold messages" rule still holds.

### 15A.5 Routes B and C

```mermaid
flowchart TD
    subgraph B_ROUTE["B: agency approaches a brand"]
        B1["Agency picks a brand that accepts approaches"] --> B2["Sends one message and agency profile"]
        B2 --> B3{"Brand decides"}
        B3 -->|decline| BX["30 day cooldown"]
        B3 -->|accept| B4["Brand-agency link and thread, one owner each side"]
        B4 --> B5["Brand creates or chooses a brief and invites the agency"]
    end
    subgraph C_ROUTE["C: brand invites an agency"]
        C1["Brand invites agency to a brief"] --> C2{"Agency accepts?"}
        C2 -->|no| CX["Closed"]
    end
    B5 --> P["Pitch and fee terms"]
    C2 -->|yes| P
    P --> AW{"Brand awards?"}
    AW -->|no| PX["Declined"]
    AW -->|yes| MD["Mandate active: continue as route A"]
```

An approach on its own gives the agency nothing except a conversation with the brand's owner for that relationship.

### 15A.6 What the agency sees of its creators

Set by the creator when accepting representation, and changeable at any time.

| Switch | Shows the agency | Never includes |
|---|---|---|
| Opportunities | Invites received, applications sent | Message text |
| Deal status | Brand, title, status, due dates | Terms, amounts |
| Deal terms | Contract terms and deliverables | Files, amounts |
| Amounts | Deal values and release status | Payout account, tax, earnings outside these deals |

All start off. Turning one off takes effect at once.

```text
agency_can_read(staff, item)
  item is not chat, payout, tax, identity or private notes
  AND at least one of
    SOURCED  item belongs to a deal from this agency's mandate
             AND staff holds org.campaigns.deals.view in scope
             (after the mandate or representation ends: status and fee only)
    SHARED   staff holds the matching org.talent.* key in scope
             AND representation is active
             AND the creator's switch for that kind of item is on
             AND the contract is not confidential (terms and amounts)
```

Sharing a brand's deal with a third party may breach a confidentiality clause. A brand can mark a contract **confidential**, which hides its terms and amounts from agencies that did not source it, whatever the creator's switches say. The creator is told why.

### 15A.7 States

```mermaid
stateDiagram-v2
    [*] --> requested: approach or invite
    requested --> linked: accepted
    requested --> declined
    linked --> ended: either side ends
    linked --> blocked: brand blocks
    declined --> requested: after 30 days
    ended --> requested: new approach
```

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> submitted
    submitted --> active: brand awards
    submitted --> declined
    submitted --> withdrawn
    active --> completed: all deals closed
    active --> ended: brand or agency ends
```

```mermaid
stateDiagram-v2
    [*] --> invited: agency asks creator
    invited --> consented: creator agrees
    invited --> declined
    invited --> expired: 7 days
    consented --> proposed: agency sends to brand
    consented --> withdrawn
    proposed --> approved: brand approves, deal created
    proposed --> rejected
    proposed --> withdrawn
```

### 15A.8 Eligibility and collision rules

| Situation | Result | What the agency is told |
|---|---|---|
| Creator is represented by this agency | Can be invited. Consent still needed for each campaign | |
| Creator has no agency and allows campaign invites | Can be invited for this campaign only | |
| Creator has no agency and has not allowed invites | Not listed | |
| Creator is with another agency | Not listed | |
| Creator already applied or was invited to this brief | Blocked (R11) | "Not available for this brief" |
| Two agencies invite one creator for one brief | First consent wins, the other invite closes | "Not available for this brief" |
| A brand colleague already owns this creator | Approval waits until handoff or delegation | "Awaiting brand review". Internal conflicts are never exposed |
| Manager contact lock applies | Same as above | "Awaiting brand review" |
| The account lead is also a creator's manager | The brand's owner of the agency link counts as that person's contact for R3 | "Awaiting brand review" |
| Two agency staff approach one brand | Second is refused (R9) | Name of the colleague who owns it |
| Brief reaches its creator count | No more approvals | "Brief filled" |

### 15A.9 Conflict of interest

In a campaign the agency works with the brand and may also manage the creator.

| Risk | Safeguard |
|---|---|
| Agency agrees on the creator's behalf | Only the creator can agree to be put forward (D21) |
| Hidden fee on both sides | All fees shown to creator and brand before consent. A change needs both to accept again |
| Manager favours the brand | Banner on the deal: "Your agency is also working for the brand". The creator can negotiate directly |
| Manager binds the creator | Delegated signing is off on agency-sourced deals |
| Agency steers creators away from direct offers | It cannot hide or decline brand invites unless the creator's role allows it, and every action is logged |
| Agency learns other creators' rates | Proposed rates are visible only per creator to the agency that proposed them |

### 15A.10 Endings

| Event | Unsigned creators | Signed deals | Agency access afterwards |
|---|---|---|---|
| Brand ends the mandate | Cancelled, creators told | Continue | Read-only status and fee for signed deals |
| Agency leaves the campaign | Cancelled | Continue | Same |
| Creator withdraws | That slot closes | Contract terms apply | |
| Representation ends | That creator's slot is withdrawn | Continue with the creator | Switches off at once. Sourced signed deals: read-only status and fee only |
| Brand blocks the agency | Cancelled | Continue | Fee record only |
| Account lead offboarded | Work moves to the reassignment queue | Unaffected | |
| Agency closes | Cancelled | Continue | None |

The creator is told about the read-only fee record when agreeing to the campaign.

### 15A.11 Not in v1

Agency-held funds, split payouts, agency invoices to brands, agency signing, reviews of agencies, and contractual non-circumvention enforcement.

---

## 16. Creator team

| | Personal manager | Agency manager |
|---|---|---|
| Added by | Creator emails an invite | Agency requests, creator accepts |
| Account | Self-serve | Agency staff account |
| Role | Creator's custom role | Creator's custom role |
| How many | Any number | One per creator |
| Removed by | Creator | Creator or agency |

| Rule | Detail |
|---|---|
| Creator roles | Built by the creator only, from section 11, with the same summary and preview |
| Changing a role | Applies immediately. Queued actions are re-checked |
| Ask me first | Binding actions queue with approve or reject. No queue endpoint exists yet |
| Delegated signing | Off by default, capped, step-up by the manager |
| Activity | Every action reads "Max, on behalf of Creator" |
| Overlap | When one person applies for several creators to one brief, the brand sees it |

---

## 17. Navigation driven by permissions

An item appears if the user holds its key in any scope. Creator managers see locked items as 🔒. Company staff do not see modules they have no key for, to keep the menu short.

| Company item | Key |
|---|---|
| Dashboard | `org.dashboard.home.view` |
| Discover Creators | `org.discover.search.run` |
| Briefs | `org.briefs.list.view` |
| Events | `org.events.list.view` |
| Roster | `org.roster.list.view` |
| Inbox | `org.inbox.threads.view` |
| Deals | `org.deals.list.view` |
| Calendar | `org.calendar.entries.view` |
| Approvals | `org.approvals.queue.view` |
| Portfolio | `org.portfolio.draft.view` |
| Team & Access | `org.team.members.view` or `org.team.roles.view` |
| Passwords tab | `org.passwords.status.view` |
| Audit | `org.audit.activity.view` |
| Settings | `org.settings.general.view` |
| Talent (agency) | `org.talent.roster.view` |
| Find Creators, Requests (agency) | `org.talent.creators.search`, `org.talent.requests.view` |
| Opportunities (agency) | `org.opportunities.briefs.view` or `org.opportunities.events.view` |
| Brands (agency) | `org.brands.directory.view` |
| Pitches & Campaigns (agency) | `org.pitches.list.view` or `org.campaigns.list.view` |
| Inbox (agency, brand threads only) | `org.inbox.threads.view` |
| Agencies (brand) | `org.agencies.directory.view` |

| Creator item | Key |
|---|---|
| Find Work | `creator.findwork.briefs.view` or `creator.findwork.events.view` |
| Invites & Applications | `creator.invites.list.view` |
| Network | `creator.network.directory.view` |
| Inbox | `creator.inbox.threads.view` |
| Deals | `creator.deals.list.view` |
| Calendar | `creator.calendar.entries.view` |
| Profile | `creator.profile.mediakit.view` |
| Team and Agency | Creator only |
| Activity | `creator.activity.own.view` |

A member with no role sees one screen: "Your administrator has not given you access yet."

---

## 18. Master flow and module map

```mermaid
flowchart TD
    subgraph S0["0 Onboard"]
        O1["Self-serve or staff sign-in"] --> O2["Workspace with owner or custom role"]
    end
    subgraph S1["1 Discover"]
        D1["Brand: Discover"]
        D2["Creator: Find Work"]
        D3["Creator: Network"]
        D4["Agency: Find Creators"]
        D5["Agency: Opportunities and Brands"]
    end
    subgraph S2["2 Engage"]
        CL{"Outreach check"}
        INV["Invite"]
        APP["Apply or join"]
        ACC{"Accepted?"}
    end
    CHAT["3 Converse"]
    CON["4 Contract"]
    FUND["5 Fund"]
    EXE["6 Execute"]
    CLOSE["7 Close and review"]
    DSP["Dispute"]
    REP["Representation request"]
    O2 --> D1 & D2 & D3 & D4 & D5
    D4 --> REP
    D5 --> MAN["Pitch and mandate"] --> SLOT["Creator agrees, brand approves"] --> CHAT
    REP -.->|"staffer joins the creator's threads"| CHAT
    D1 --> CL --> INV --> ACC
    D2 --> APP --> ACC
    D3 --> ACC
    ACC -->|yes| CHAT --> CON --> FUND --> EXE --> CLOSE
    EXE -.-> DSP -.-> CLOSE
```

### 18.1 Module dependencies

| Module | Takes from | Feeds |
|---|---|---|
| Team & Access | Branches, catalog | Every module |
| Discover | Creator media kits | Outreach, shortlists |
| Outreach | Discover, Briefs, Events | Invitations, Roster, Inbox |
| Briefs and Events | Budgets | Applications, Invitations, Deals |
| Inbox | Accepted invites and applications | Contracts, Disputes |
| Deals | Inbox, Briefs, Events | Contracts, Deliverables, Payments, Reviews |
| Contracts | Deal, Approvals | Deliverables, Payments, Calendar |
| Deliverables | Signed contract | Payments, Disputes |
| Payments | Contract, approved work | Dashboard, Audit |
| Disputes | Contract, Deliverables, Chat, Audit | Payments |
| Reviews | Completed deals | Discover |
| Calendar | Events, deliverable dates | Dashboard, Notifications |
| Notifications and Audit | Every module | Dashboard, dispute evidence |
| Representation | Agency staff, creator roles | Creator workspace, campaigns |
| Opportunities and Brands | Published briefs and events | Pitches |
| Pitches and Campaigns | Brand award, creator consent | Outreach claims, Inbox, Deals |
| Agency visibility | Creator switches, sourced deals | Agency dashboard |

---

## 19. Module flows

### 19.1 Three ways in, one gate

| Action | Brand side needs | Creator side needs |
|---|---|---|
| Post a brief | `org.briefs.draft.create` and publish | ❌ |
| Apply | ❌ | Creator or `creator.findwork.briefs.apply` |
| Invite | Claim + `org.outreach.invite.send` | ❌ |
| Join walk-in | ❌ | Creator or `creator.findwork.events.join` |
| Accept or decline invite | ❌ | Creator or `creator.invites.invite.accept` / `decline` |
| Collaboration request | ❌ | Creator only |
| Start chat | Only after acceptance | Only after acceptance |

```mermaid
stateDiagram-v2
    [*] --> invited: owner sends
    [*] --> applied: creator applies
    invited --> accepted
    invited --> declined
    invited --> expired
    invited --> withdrawn
    applied --> accepted
    applied --> rejected
    applied --> withdrawn
    accepted --> chat_open
```

### 19.2 Events

| | Walk-in | Invite-only |
|---|---|---|
| Who joins | Verified creators who meet criteria | Invited creators |
| Found in | Find Work | Invites |
| Entry | Join (instant or approved) | Accept |
| Capacity | Attendees | Accepted invites |
| Chat opens | Spot confirmed | Accepted |
| Paid | Optional deal | Optional deal |

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> published
    published --> full
    full --> published
    published --> live
    full --> live
    live --> ended
    published --> cancelled
    full --> cancelled
    ended --> reviewed
```

### 19.3 Briefs

A brief has a title, description, deliverables, budget, cap, deadline, platforms, genre, owner and branch. Creators apply and the brand invites at the same time. Accepting creates the thread and offers a prefilled deal room. Closing rejects open applications and expires invites.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> open
    open --> filled
    open --> closed
    filled --> open: creator drops out
    filled --> closed
```

### 19.4 Chat

| Rule | Detail |
|---|---|
| Unlock | Accepted invite, application or confirmed spot |
| Agency threads | A separate thread per brand and agency, opened when the link is accepted. Creators are not in it |
| One thread | Per company and creator, reused by every deal |
| Content | Text, links, documents, media, voice (each a separate permission), AI summary |
| Labels | Company, branch and name. "Manager for Creator" |
| Notes | Each side has private notes the other never sees |
| Routing | Creator picks manager first or either. The creator's binding answer wins |
| Source banner | Brief, event or collaboration |
| Export | Permission-controlled, logged. In a dispute both sides can download the dispute pack |
| Transport | HTTP polling today. Keep it until volume justifies SSE or WebSocket |

### 19.5 Deal workspace

| Tab | Contents | Key to open |
|---|---|---|
| Overview | Status, parties, source, next action | overview view |
| Chat | Existing thread | inbox view |
| Contract | Versions, diff, change requests, signatures | contracts terms view |
| Deliverables | Submit, review, approve | deliverables list view |
| Payments | Hold, milestones, releases, refunds | payments status view |
| Activity | Audit trail | activity view |
| Dispute | Only if raised | disputes status view |
| Reviews | After completion | reviews |
| People & Access | Owner, backup, signers, managers, payee | people view |

On an agency-sourced deal, People & Access also shows the agency, its contact and the fee. The agency company sees the deal through its campaign screen, without the Chat tab.

### 19.6 Contract and activation

```mermaid
flowchart TD
    A["Draft prefilled from source and chat"] --> B{"Within approval limit?"}
    B -->|no| C["Internal approval"]
    C -->|approved| D
    C -->|rejected| A
    B -->|yes| D["Send version"]
    D --> E{"Response"}
    E -->|changes| F["Edit and resolve"] --> D
    E -->|accept| G["Creator or delegate signs"]
    G --> H["Company signatory signs, second above limit"]
    H --> I["Locked snapshot"]
    I --> J["pending_funding"]
    J --> K{"Funder places hold"}
    K -->|held| L["ACTIVE"]
    K -->|not yet| J
```

| Required term | Why |
|---|---|
| Deliverables and due dates | Drive the tab and calendar |
| Milestones and split | Each approval releases one |
| Revision rounds | Stops endless loops |
| Acceptance criteria | Used in disputes |
| Dispute clause | Consent to mediation in advance |
| Parties, authority, payee | Who signed, in what capacity, where money goes |
| Usage rights and licence period | Where and how long the brand may use the content |
| Exclusivity | Which competitors the creator avoids, and for how long |
| Disclosure | The creator must label the post as paid |
| Cancellation and kill fee | What happens if either side stops |
| Agency and fee (agency-sourced deals) | Who sourced it, who pays what, and whether the contract is confidential |

Usage rights, exclusivity, disclosure, cancellation and the agency clause are additions in this revision. Have a lawyer review them.

Say "protected payment hold" and "released on approval". Do not say "escrow" unless the provider and legal structure support it.

### 19.7 Execution and payment

```mermaid
sequenceDiagram
    autonumber
    actor C as Creator side
    participant D as Deliverables
    participant P as Payments
    actor B as Brand reviewer
    actor S as Second approver
    C->>D: Submit
    D->>B: Notify
    alt Approve
        B->>D: Approve
        opt Above release limit
            D->>S: Second approval
            S->>D: Approve
        end
        D->>P: Release milestone
        P-->>C: Funds released
    else Changes within rounds
        B->>D: Request changes
        D->>C: Notify
    else Rounds used or deadline missed
        B->>D: Raise dispute, funds frozen
    end
```

```mermaid
stateDiagram-v2
    [*] --> not_started
    not_started --> in_progress
    in_progress --> submitted
    submitted --> under_review
    under_review --> changes_requested
    changes_requested --> in_progress
    under_review --> approved
    under_review --> disputed
    changes_requested --> disputed
    disputed --> approved
    disputed --> rejected
```

```mermaid
stateDiagram-v2
    [*] --> unfunded
    unfunded --> pending_authorization
    pending_authorization --> held
    pending_authorization --> unfunded: failed
    held --> partially_released
    partially_released --> released
    held --> released
    held --> frozen
    partially_released --> frozen
    frozen --> held
    frozen --> partially_released
    frozen --> released
    frozen --> refunded
    held --> refunded
    partially_released --> refunded
```

### 19.8 Disputes

Raise when revision rounds are used up, a deadline is missed or a party goes silent past the response window.

| Step | Brand side | Creator side |
|---|---|---|
| Raise | `org.disputes.dispute.raise`. Others request | Creator only. Manager may prepare |
| Evidence | Holders of evidence upload | Creator or manager with prepare |
| Decide AI outcome | `org.disputes.outcome.decide` within limit | Creator only |
| Panel | Final | Final |

```mermaid
flowchart TD
    A["Raise"] --> B["Funds frozen"]
    B --> C["Evidence window"]
    C --> D["AI mediator reads contract, submissions, chat, evidence, audit"]
    D --> E{"High confidence and under amount limit?"}
    E -->|no| P["Human panel"]
    E -->|yes| F["Both see the recommendation"]
    F --> G{"Both accept?"}
    G -->|no| P
    G -->|yes| H["Outcome applied"]
    P --> H
    H --> I["Reviews open"]
```

The mediator in the current app is rule-based scoring, not a language model reading evidence. Do not market it as AI until it is, and keep a human able to overrule it.

### 19.9 Reviews

Opens when a deal or paid event ends. Both sides have 14 days. Reviews are revealed together or when the window closes. A company review belongs to company and branch and never names the employee publicly. Creator review submission is creator-only. Either side can report abuse.

### 19.10 Calendar

One calendar per workspace: events, deliverable due dates, contract expiry, dispute windows, manual entries. Filtered by the viewer's permissions, so an entry never reveals a deal the viewer cannot open. Store UTC, show in the branch or user timezone.

### 19.11 Company and agency portfolio

Public page: logo, cover, tagline, description, industry, website, locations, gallery, case studies, verified badge, reviews. Branches may own a section. An agency lists a creator only with that creator's consent.

### 19.12 Notifications

| Event | Goes to |
|---|---|
| Invite, application, message | The owner or participant, not the whole team |
| Approval needed | People holding the decide permission in that branch and limit |
| Handoff or delegation request | Current owner, then escalation |
| Password reset, role change, new admin | The member and the company owner |
| Representation request | The creator |
| Agency approach or pitch | Brand owner of the relationship or brief |
| Award, decline, proposal decision | Agency account lead and campaign manager |
| Campaign invite, fee change | The creator |
| Deadlines | Deal owner, then backup |

Channels: in-app always, email (Gmail for staff) for important ones. Never put amounts or message text in an email subject.

### 19.13 Audit and export

Every write records actor, role that allowed it, "on behalf of", branch, IP, time and before/after. Append-only. Exports are permission-gated, rate-limited and themselves audited.


---

## 20. RBAC flaws and safeguards

### 20.1 Company side

| # | Flaw | Safeguard |
|---|---|---|
| B1 | Two employees contact one creator | R1, R2, R3 |
| B2 | Cross-branch leakage | Branch scope. Status chip only across branches. Request access with expiry |
| B3 | One person does everything | SD1–SD5, second approvals |
| B4 | Wrong person binds the company | Signatory flag, signing limit, second signature |
| B5 | Self-promotion or privilege escalation | Subset rule, no self role changes, owner is a field |
| B6 | Leaver takes relationships | Company owns engagements. Offboarding queue |
| B7 | Approver away | Backup owner, escalation |
| B8 | Shared logins | One account per person, own authenticator, session log |
| B9 | Reviews turn personal | Company-level reviews, private conduct reports |
| B10 | Role sprawl | Templates, duplicate detection, "unused role" and "unused for 90 days" reports |

### 20.2 Staff accounts

| # | Flaw | Safeguard |
|---|---|---|
| S1 | Admin knows the password and acts as the employee | Own authenticator for binding actions. Alerts on reset. 24 h hold after authenticator reset |
| S2 | Password Admin takes over a senior account | Subset rule on reset, explicit flag to widen it |
| S3 | Admin creates a ghost account | SD6 warning, owner notified of every new account with R3 access |
| S4 | Password guessing | Lockout, rate limit, strong minimum, uniform errors |
| S5 | Password sent over chat or email | Shown once, never emailed |
| S6 | Ex-employee still signed in | Server-side session check on every request |
| S7 | Staff account used to open a creator or brand profile | Onboarding refuses staff tokens |

### 20.3 Agency

| # | Flaw | Safeguard |
|---|---|---|
| A1 | Agency claims a creator it does not represent | Creator must accept. No agency-made profiles |
| A2 | Agency takes over money or identity | Creator-only permissions |
| A3 | Agency sees all clients' data together | Access is per creator. Agency staff see only shared items and sourced deals (15A.6) |
| A4 | Departed staffer keeps access | Access check joins live agency membership |
| A5 | Request spam | Creator opt-in, one pending request, 30 day cooldown, rate limit |
| A6 | One manager, competing clients | Separate workspaces, Acting-as banner, overlap tag |
| A7 | Agency switches staffer silently | Swap needs creator acceptance |
| A8 | Fake agency harvests briefs | Opportunities only for verified agencies. Brands can block |
| A9 | Undisclosed double fee | Fees shown to creator and brand before consent |
| A10 | Agency puts forward creators without permission | Creator-only consent per campaign |
| A11 | Agency sees more of a creator than agreed | Switches off by default, checked on every read |
| A12 | Same creator enters a brief twice | R11 |
| A13 | Agencies spam brands | One approach per pair, 30 day cooldown, brand can turn approaches off |
| A14 | Agency uses one brand's terms with another | Confidential flag, access logged |

### 20.4 Creator side

| # | Flaw | Safeguard |
|---|---|---|
| C1 | Fake manager | Only the creator adds managers. Verified badge |
| C2 | Manager diverts money | Payout creator-only, 48 h cooling-off, payee in contract |
| C3 | Too much or too little access | Custom role, per-deal toggles, preview, 🔒 request |
| C4 | Brand bypasses manager | One thread, routing setting |
| C5 | Acting for the wrong creator | Persistent banner, separation |
| C6 | Messy break-up | Creator keeps everything |
| C7 | Non-delegable delegated | Database constraint on `is_delegable` |

### 20.5 Cross-cutting

| # | Flaw | Safeguard |
|---|---|---|
| X1 | No accountability | Immutable audit log |
| X2 | UI-only checks | Server deny-by-default |
| X3 | Role changes mid-deal | Authority checked and recorded at signing |
| X4 | Notification leakage | Route by ownership |
| X5 | Too heavy for a solo brand | Owner can do everything. Approvals off until a second member |
| X6 | One missed query filter leaks another company | Tenant tests per endpoint, later row-level security |

---

## 21. UI and UX specification

### 21.1 Team & Access

```text
Team & Access      [ Members ] [ Roles ] [ Branches ] [ Passwords ] [ Activity ]
Branch [All ▾]   Search [________]                              [+ Add employee]
Name          Username       Branch    Roles                 Status     ⋯
Riya Sharma   riya.lumen     Mumbai    Campaign Executive    Active     ⋯
Aman Verma    aman.lumen     Delhi     Chat Only, Viewer     Locked     ⋯
```

### 21.2 Add employee

```text
1 Person     Full name · Job title · Gmail
2 Sign-in    Username (suggested) · Password [Generate] · Show once
3 Access     Branch · Role(s) [+ Create a role]
             Preview: "Riya will be able to ..."
4 Confirm    Authenticator code → Create
Result       Username and password with [Copy] and "You will not see this again"
```

### 21.3 Sign-in

```text
[ Creator / Company owner ]  [ Employee ]
Employee:  Username ____   Password ____   [Sign in]
           Forgot password? Ask your company administrator.
```

### 21.4 Agency request card (creator view)

```text
Talent Desk wants Max Rao to manage you            expires in 12 days
Agency profile ▸   Max's profile ▸
"We work with food creators in Mumbai."
Give Max access as: [Negotiator template ▾]  [Customise]
☑ Ask me first     ☐ Delegated signing (cap ____)
[Decline]                                         [Accept ⚡]
```

### 21.5A Agency campaign screens

```text
Campaign: Lumen Summer Launch · brand mandate active · 2 of 3 creators
Creator        Relationship     Stage               Fee
Cara           Represented      Approved, signing   Creator pays 10%
Dev            Campaign only    Waiting for Dev     Brand pays 5%
Isha           Represented      Proposed to brand   Creator pays 10%
[Find creators]                                     [Message brand]
```

```text
Creator view: Talent Desk wants to put you forward
Brand: Lumen Beverages   Brief: Summer Launch   Your rate: 40,000 INR
Talent Desk fee: you pay 10% · Lumen pays them nothing
Talent Desk will see this deal's terms, status, deliverables and amounts. Not your chat.
After a signed deal they keep a read-only record of status and fee.
[Decline]                                          [Agree to be put forward]
```

### 21.5 States every screen needs

| State | Example |
|---|---|
| Empty | "No roles yet. Create your first role or start from a template" |
| No access | 🔒 "Your role cannot send documents. Ask your administrator" |
| Loading | Skeleton rows |
| Error | What failed and a retry |
| Conflict | "Riya in Mumbai is already talking to this creator" with actions |
| Expired session | "Your session ended. Sign in again" and keep the draft |

### 21.6 UX rules

| Rule | Reason |
|---|---|
| Show a role in sentences, not only checkboxes | Admins do not read 200 rows |
| Module-level "View only / Work / Manage" shortcuts above the detailed rows | Granular when needed, fast by default |
| Search permissions by plain words ("send file") | Keys are not user language |
| Disabled controls say why and whom to ask | Avoids support tickets |
| Never let a user build a role with no visible effect | Show preview |
| Keyboard and screen-reader support in the permission tree | Accessibility |
| Mobile: chat, approvals and deliverable review work well. Role builder may be desktop-first | Matches usage |

---

## 22. Data model changes

Applied migrations are checksummed, so every change is a new file in `apps/api/db/migrations/`.

| Migration | Contents |
|---|---|
| `0005_permission_catalog.sql` | New catalog, dependencies, conflicts, conditions |
| `0006_custom_roles_only.sql` | Owner field, company kind, remove system roles and presets, approvals by permission |
| `0007_staff_auth.sql` | Staff accounts, lockout, sessions, TOTP |
| `0008_agency.sql` | Representations, `via_org_id`, manager lock setting |
| `0009_agency_campaigns.sql` | Brand-agency links, mandates, creator slots, visibility switches, agency threads |

```sql
-- 0005 (shape, not final)
ALTER TYPE perm_side RENAME VALUE 'brand' TO 'org';
ALTER TABLE permissions
  ADD COLUMN module text, ADD COLUMN feature text, ADD COLUMN action text,
  ADD COLUMN risk smallint NOT NULL DEFAULT 0 CHECK (risk BETWEEN 0 AND 4),
  ADD COLUMN owner_only boolean NOT NULL DEFAULT false,
  ADD COLUMN org_kinds text[] NOT NULL DEFAULT '{brand}',
  ADD COLUMN allowed_scopes text[] NOT NULL DEFAULT '{organization}';
CREATE TABLE permission_dependencies (
  permission_id int REFERENCES permissions(id) ON DELETE CASCADE,
  requires_id   int REFERENCES permissions(id) ON DELETE CASCADE,
  PRIMARY KEY (permission_id, requires_id), CHECK (permission_id <> requires_id));
CREATE TABLE permission_conflicts (
  permission_a int REFERENCES permissions(id), permission_b int REFERENCES permissions(id),
  level text NOT NULL CHECK (level IN ('warn','block')), PRIMARY KEY (permission_a, permission_b));
CREATE TABLE permission_conditions (key text PRIMARY KEY, description text NOT NULL);

-- 0006 (delete demo approval requests before adding NOT NULL columns)
ALTER TYPE signup_persona ADD VALUE 'agency';
CREATE TYPE org_kind AS ENUM ('brand','agency');
ALTER TABLE organizations ADD COLUMN kind org_kind NOT NULL DEFAULT 'brand',
                          ADD COLUMN owner_user_id uuid REFERENCES users(id);
-- backfill owner_user_id from created_by_user_id, then SET NOT NULL
-- drop views that select system_key, drop owner and role triggers,
-- delete demo assignments, grants, overrides and system roles, then:
ALTER TABLE org_roles DROP COLUMN system_key, DROP COLUMN rank, DROP COLUMN is_system,
                      ADD COLUMN branch_id uuid, ALTER COLUMN org_id SET NOT NULL;
ALTER TABLE creator_roles DROP COLUMN system_key, DROP COLUMN is_system,
                          ALTER COLUMN creator_id SET NOT NULL;
ALTER TABLE creator_managers DROP COLUMN preset, DROP COLUMN agency_name;
ALTER TABLE approval_requests DROP COLUMN required_role_keys,
                              ADD COLUMN required_permission text NOT NULL;
-- recreate views and triggers

-- 0007
ALTER TABLE users ALTER COLUMN email DROP NOT NULL,
  ADD COLUMN account_kind text NOT NULL DEFAULT 'self_serve',
  ADD COLUMN username citext UNIQUE, ADD COLUMN contact_email citext,
  ADD COLUMN managed_by_org_id uuid REFERENCES organizations(id),
  ADD COLUMN failed_login_count int NOT NULL DEFAULT 0, ADD COLUMN locked_until timestamptz,
  ADD CONSTRAINT users_identity CHECK (
    (account_kind = 'self_serve'    AND email IS NOT NULL) OR
    (account_kind = 'company_staff' AND username IS NOT NULL
       AND contact_email IS NOT NULL AND managed_by_org_id IS NOT NULL));

-- 0008
ALTER TABLE org_settings ADD COLUMN manager_contact_lock text NOT NULL DEFAULT 'strict'
  CHECK (manager_contact_lock IN ('strict','warn','off'));
CREATE TABLE agency_representations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  agency_org_id uuid NOT NULL REFERENCES organizations(id),
  creator_id uuid NOT NULL REFERENCES creators(id),
  proposed_member_id uuid NOT NULL REFERENCES org_members(id),
  status text NOT NULL CHECK (status IN ('pending','active','declined','withdrawn','expired','ended')),
  message text, expires_at timestamptz, decided_at timestamptz, ended_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now());
CREATE UNIQUE INDEX uq_one_agency_per_creator ON agency_representations(creator_id) WHERE status = 'active';
CREATE UNIQUE INDEX uq_one_pending_request ON agency_representations(agency_org_id, creator_id) WHERE status = 'pending';
ALTER TABLE creator_managers ADD COLUMN via_org_id uuid REFERENCES organizations(id);
CREATE UNIQUE INDEX uq_one_agency_manager ON creator_managers(creator_id)
  WHERE via_org_id IS NOT NULL AND revoked_at IS NULL;

-- 0009 (shape, not final)
ALTER TYPE party_side ADD VALUE 'agency';
ALTER TYPE thread_type ADD VALUE 'brand_agency';
ALTER TYPE deal_source ADD VALUE 'agency';
ALTER TYPE thread_origin_type ADD VALUE 'campaign_approval';
ALTER TABLE agency_representations
  ADD COLUMN share_opportunities boolean NOT NULL DEFAULT false,
  ADD COLUMN share_deal_status   boolean NOT NULL DEFAULT false,
  ADD COLUMN share_deal_terms    boolean NOT NULL DEFAULT false,
  ADD COLUMN share_amounts       boolean NOT NULL DEFAULT false;
ALTER TABLE creators ADD COLUMN open_to_campaign_invites boolean NOT NULL DEFAULT false;
ALTER TABLE briefs ADD COLUMN audience text NOT NULL DEFAULT 'open'
  CHECK (audience IN ('open','invited_only','creators_only'));
CREATE TABLE brand_agency_links (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  brand_org_id uuid NOT NULL REFERENCES organizations(id),
  agency_org_id uuid NOT NULL REFERENCES organizations(id),
  brand_owner_member_id uuid REFERENCES org_members(id),
  agency_lead_member_id uuid REFERENCES org_members(id),
  status text NOT NULL CHECK (status IN ('requested','linked','declined','ended','blocked')),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand_org_id, agency_org_id), CHECK (brand_org_id <> agency_org_id));
CREATE TABLE agency_mandates (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  link_id uuid REFERENCES brand_agency_links(id),
  brand_org_id uuid NOT NULL, agency_org_id uuid NOT NULL REFERENCES organizations(id),
  brief_id uuid NOT NULL,
  status text NOT NULL CHECK (status IN ('draft','submitted','active','declined','withdrawn','completed','ended')),
  fee_payer text NOT NULL CHECK (fee_payer IN ('brand','creator','both','none')),
  brand_fee_terms text, creator_fee_percent numeric(5,2) CHECK (creator_fee_percent BETWEEN 0 AND 100),
  FOREIGN KEY (brand_org_id, brief_id) REFERENCES briefs(org_id, id));
CREATE UNIQUE INDEX uq_live_mandate ON agency_mandates(brief_id, agency_org_id)
  WHERE status IN ('draft','submitted','active');
CREATE TABLE mandate_creators (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  mandate_id uuid NOT NULL REFERENCES agency_mandates(id),
  brief_id uuid NOT NULL, creator_id uuid NOT NULL REFERENCES creators(id),
  relationship text NOT NULL CHECK (relationship IN ('represented','campaign_only')),
  status text NOT NULL CHECK (status IN ('invited','consented','proposed','approved','declined','rejected','withdrawn','expired')),
  consented_by_user_id uuid REFERENCES users(id), consented_terms jsonb,
  proposed_rate numeric(14,2), currency char(3));
CREATE UNIQUE INDEX uq_one_agency_route ON mandate_creators(brief_id, creator_id)
  WHERE status IN ('consented','proposed','approved');
ALTER TABLE chat_threads ALTER COLUMN creator_id DROP NOT NULL,
  ADD COLUMN agency_org_id uuid REFERENCES organizations(id);
-- replace the thread CHECK: brand_agency needs org_id and agency_org_id and no creator
CREATE UNIQUE INDEX uq_thread_brand_agency ON chat_threads(org_id, agency_org_id)
  WHERE thread_type = 'brand_agency';
ALTER TABLE deals ADD COLUMN source_mandate_id uuid REFERENCES agency_mandates(id),
  ADD COLUMN confidential boolean NOT NULL DEFAULT false;
```

Check before writing `0006`: a database trigger must reject a staff user as `owner_user_id`, and `outreach` and messaging SQL that filters `side='brand'` on **participants** is a different enum (`party_side`) and must stay.

---

## 23. API contract

All under `/api/v1`. `{org}` is a company id.

| Endpoint | Guard |
|---|---|
| `POST /staff/login`, `POST /staff/logout` | Public, rate-limited |
| `POST /security/totp/enrol`, `/verify`, `POST /security/step-up` | Signed in |
| `GET /permissions?side=&kind=` | Signed in |
| `GET /role-templates?kind=` | Signed in |
| `GET /me/permissions?workspace=` | Signed in |
| `GET, POST /organizations/{org}/roles` | roles view, create |
| `GET, PATCH, DELETE /organizations/{org}/roles/{id}` | view, edit, archive |
| `POST /organizations/{org}/roles/preview` | roles view |
| `POST /organizations/{org}/staff` | `org.team.staff.create` |
| `PATCH /organizations/{org}/staff/{member}` | staff edit |
| `PUT /organizations/{org}/members/{member}/roles` | assign_role |
| `POST /organizations/{org}/members/{member}/password` | password reset |
| `POST /organizations/{org}/members/{member}/sessions/revoke` | sessions revoke |
| `POST /organizations/{org}/members/{member}/unlock`, `/mfa-reset` | unlock, mfa reset |
| `POST /organizations/{org}/members/{member}/suspend`, `/reactivate`, `/offboard` | matching keys |
| `PUT /organizations/{org}/members/{member}/authority` | flags, limits |
| `GET /organizations/{org}/members/{member}/effective` | effective view |
| `POST, PATCH /organizations/{org}/branches`, `POST .../{id}/archive` | branch keys |
| `GET, POST, PATCH, DELETE /creators/{id}/roles` | Creator only |
| `POST /creators/{id}/managers`, `POST /manager-invites/{token}/accept` | Creator, invitee |
| `GET /organizations/{org}/talent/creators` | talent search |
| `POST /organizations/{org}/talent/requests`, `/{id}/withdraw` | talent send, withdraw |
| `GET /creators/{id}/agency-requests`, `POST .../{rid}/accept`, `/decline` | Creator only |
| `POST /representations/{id}/end` | Creator or agency |
| `POST /representations/{id}/swap`, `/swap/{sid}/accept` | Agency, creator |
| `GET /organizations/{org}/opportunities` | opportunities view, verified agency |
| `GET /organizations/{org}/brands`, `POST .../approaches`, `/{id}/withdraw` | brands keys |
| `POST /organizations/{org}/agency-requests/{id}/decision` | Brand: requests decide |
| `POST /organizations/{org}/briefs/{id}/agency-invites` | Brand: brief invite |
| `POST, PATCH /organizations/{org}/pitches`, `/{id}/submit`, `/withdraw` | pitch keys |
| `POST /organizations/{org}/pitches/{id}/decision` | Brand: pitches decide |
| `GET /organizations/{org}/campaigns/{id}/creator-search` | campaigns search |
| `POST .../campaigns/{id}/creators`, `/{slot}/propose`, `/remove` | invite, propose, remove |
| `POST /organizations/{org}/proposals/{slot}/decision` | Brand: creators decide |
| `GET /creators/{id}/campaign-invites`, `POST .../{slot}/agree`, `/decline`, `/withdraw` | Creator only |
| `PUT /creators/{id}/agency-visibility` | Creator only |
| `GET /organizations/{org}/talent/{creator}/opportunities`, `/deals` | talent keys plus creator switch |
| `POST /mandates/{id}/end` | Brand or agency |

Agency reads go through their own endpoints and response shapes. Never reuse the creator or brand deal endpoint with fields hidden in the UI.

**Response conventions:** 401 not signed in, 403 account problem, 404 for no access (hides existence), 409 conflict with a plain sentence, 422 invalid input, 202 queued for Ask me first.

---

## 24. Removing the hard-coded roles

### 24.1 Method

1. Add one constants module (`modules/rbac/keys.py`) with every key.
2. Add the new keys **next to** the old ones, and switch one module at a time.
3. Replace "which role?" with "which permission?".
4. When no code reads `system_key` or `preset`, run `0006`.
5. A test fails the build if code uses a key missing from the catalog.

### 24.2 File by file

| File | What is hard-coded | Change |
|---|---|---|
| `api/modules/workspace/campaigns.py` | `MANAGERS` tuple, `required_role_keys` | Require the approval decide permission |
| `api/modules/workspace/contracts.py` | Role-key approval list and check, signer capacity from `system_key` | Permission check. Store the role name or "owner" |
| `api/modules/workspace/team_admin.py` | `SystemRole`, `BRANCH_MANAGER_ROLES`, ranks, `COPY_GRANTS` | Subset rule, role CRUD, delete invites |
| `api/modules/workspace/team.py` | `MANAGE_RULES`, `role_key` | Permission keys, role names |
| `api/modules/workspace/creator_admin.py` | Preset literal, `agency_name` | `role_id` |
| `api/modules/workspace/network.py` | Preset literal and update | `role_id` |
| `api/modules/messaging/repository.py` | `cm.preset` | Role name |
| `api/modules/messaging/permissions.py` | Two chat keys | Key per message type |
| `api/modules/messaging/attachments.py` | Upload tied to participate | Document, media and voice keys |
| `api/modules/accounts/router.py` | Owner role insert | Set `owner_user_id`, add agency persona, refuse staff |
| `api/db/seed.py`, `seed_team.py`, `seed_creator_admin.py` | System roles and presets | Custom roles |
| `api/tests/*` | Expect system roles | Rewrite against custom-role fixtures |
| `web/src/lib/perms.js` | Matrix, presets, allow by default | `can(key)`, deny by default |
| `web/src/lib/data.js` | `ROLE_LABEL` | Remove |
| `web/src/App.jsx`, `components/Gate.jsx` | Role lists, preset rank | Permission keys |
| `web/src/pages/brand/Team.jsx` | Static matrix table | Server roles and builder |
| `web/src/pages/creator/Team.jsx` | Preset select | Creator roles |
| `web/src/pages/brand/Discover.jsx` and others | `role ===` checks | `can(key)` |
| `web/src/features/workspace/actions.js`, `adapters.js`, `store.jsx` | Preset and role fields | New shapes |
| `docs/design/sql/*` | Seeds, triggers, views | Do **not** edit. Change them through new migrations |

### 24.3 Old key to new key (main ones)

| Old | New |
|---|---|
| `brand.members.manage` | `org.team.staff.*`, `org.team.members.*`, `org.team.roles.*` |
| `brand.creators.discover` | `org.discover.*` |
| `brand.outreach.claim_invite` | `org.outreach.claim.take`, `invite.send`, `send_bulk`, `withdraw` |
| `brand.briefs.draft` | `org.briefs.draft.*` |
| `brand.briefs.publish` | `org.briefs.brief.publish`, `close` |
| `brand.applications.decide` | `org.briefs.applicants.accept`, `reject`, `org.events.walkins.decide` |
| `brand.chat.participate` | `org.inbox.messages.send_*`, `notes.write` |
| `brand.chat.view` | `org.inbox.threads.view`, `messages.read` |
| `brand.contracts.draft_send` | `org.contracts.draft.*`, `version.send` |
| `brand.contracts.sign` | `org.contracts.signature.sign`, `countersign` |
| `brand.payments.*` | `org.payments.*` |
| `brand.approvals.decide` | `org.approvals.*.decide` |
| `creator.chat.send` | `creator.inbox.messages.send_*` |
| `creator.deliverables.submit` | `creator.deliverables.draft.upload`, `work.submit`, `work.resubmit` |
| `creator.mediakit.edit` | `creator.profile.mediakit.edit_*` |

---

## 25. Test plan

| Area | Must prove |
|---|---|
| Catalog | Unique keys, no dependency cycles, every code key exists, creator-only not delegable |
| Zero roles | New brand, agency and creator have no roles and the owner can still do everything |
| Subset rule | Nobody grants or manages above themselves, including through overrides and role edits |
| Sub-permissions | Text allowed and document refused, at the API |
| Branch isolation | Mumbai scope cannot read Delhi items on every list and detail endpoint |
| Company isolation | Company A cannot read company B with guessed ids |
| Collisions | Two parallel claims: one wins. Manager lock. Two parallel accepts: one agency |
| Staff auth | Lockout, reset ends sessions, suspended refused, staff cannot onboard, no self change |
| Step-up | Every R3 action refused without proof, proof single-use |
| Agency | Offboarded staffer loses creator access immediately |
| Agency visibility | Each switch off returns nothing. Chat and payout never returned. Confidential deals hide terms from non-source agencies |
| Campaigns | Parallel consent from two agencies: one wins. Applied creator cannot be proposed. Other agency's creator cannot be invited. Manager cannot consent |
| Campaign fees | Fee change after consent forces new consent |
| Endings | Each row of 15A.10 |
| Money | Concurrent releases cannot exceed the hold |
| Web | `can()` denies unknown keys |
| End to end | Owner → role → employee → sign-in → allowed and refused action. Agency → request → accept → chat |

---

## 26. Build checklist

### 26.1 Include

- [ ] Zero roles at sign-up for all three workspace types
- [ ] Owner as a field
- [ ] Module → feature → action catalog with dependencies and risk
- [ ] Multiple roles per member, per branch, with end dates
- [ ] Subset rule
- [ ] Role create, edit, archive, preview, "who has this"
- [ ] Branch create, edit, archive
- [ ] Staff accounts, password permissions, lockout, session revocation
- [ ] Authenticator-based step-up
- [ ] Agency companies, representation, swap and end
- [ ] Manager contact lock
- [ ] Agency Opportunities, brand approaches, pitches and mandates
- [ ] Per-campaign creator consent and fee disclosure
- [ ] Creator switches for what the agency sees
- [ ] Creator custom roles and manager invite acceptance
- [ ] Audit entry for every permission, password and representation change

### 26.2 Do not include (v1)

- [ ] A third role system for agencies
- [ ] Pre-assigned or system roles
- [ ] Invite-and-accept between company employees
- [ ] Staff password self-service
- [ ] Agency-created creator profiles
- [ ] Agency access to creator chats or payout details, or to deals the creator has not shared
- [ ] Agency-held money, split payouts or agency as contracting party
- [ ] Per-record custom ACLs beyond scope and overrides
- [ ] Microservices or a separate policy engine
- [ ] A permission in the UI that the API does not check

### 26.3 Remove

- [ ] System brand roles and creator presets
- [ ] `system_key`, `rank`, `is_system`, `required_role_keys`, `preset`, `agency_name`
- [ ] `org_member_invites` and `POST /team/invites`
- [ ] `BRAND_MATRIX`, `PRESET_*`, `ROLE_LABEL`, default-allow branches
- [ ] Unused `testUsers.js` and `LiveCreators.jsx` (confirm no imports first)

### 26.4 Do not remove

- [ ] `permissions` table and the two-side split
- [ ] Creator-only constraint (`is_delegable`)
- [ ] `uq_one_live_claim`, `uq_thread_brand_creator`, `uq_creator_manager_live`
- [ ] Outreach claims, handoffs, cooldowns
- [ ] Contract immutability, payment guards, state machines
- [ ] Audit log, "nobody approves own request" constraint
- [ ] Applied migration files and `docs/design/sql` (history)
- [ ] Demo mode, rebuilt on custom roles and still blocked in production

### 26.5 Build order

Each step ends with something you can demonstrate. Do one at a time.

| # | Step | Demo |
|---|---|---|
| 0 | **Fix first:** block custom roles from granting permissions the author lacks | A Brand Manager cannot create a role with owner-only chat export |
| 1 | Connect a development database (26.6) | Migrations and tests pass |
| 2 | Step-up with authenticator app | A real account changes a role outside demo mode |
| 3 | `0005` catalog, and update every `side='brand'` query in the same change | Catalog API returns the tree |
| 4 | New check function and key constants, module by module | Existing tests stay green |
| 5 | Role CRUD, preview, subset rule | Mumbai Chat Only: text yes, document no |
| 6 | `0006` custom roles only, new seed | System roles are gone |
| 7 | `0007` staff accounts and passwords | Admin creates an employee who signs in |
| 8 | Branch APIs | Add Africa and a branch role |
| 9 | Onboarding with agency persona, zero roles | Empty agency workspace |
| 10 | Creator roles and invite acceptance | Personal manager joins |
| 11 | `0008` representation | Request, accept, Max chats as Manager |
| 12 | Manager contact lock | Delhi blocked, delegation works |
| 13 | `0009` visibility switches and agency read endpoints | Creator turns on deal status and the agency sees only that |
| 14 | Opportunities, approaches, pitches, mandates, creator slots | Talent Desk wins a Lumen brief, Cara agrees, Lumen approves, a deal is created |
| 15 | Web permission layer and navigation | Menu follows the role |
| 16 | Team & Access screens | Full staff flow in the browser |
| 17 | Creator, agency and brand-agency screens | Full agency and campaign flow in separate browsers |
| 18 | Cleanup, docs, CI runs all web tests | Green pipeline |

### 26.6 Connect the database (Windows PowerShell)

Use a **separate Neon branch** for this work, never production.

```powershell
# 1. In the Neon console create a branch named rbac-dev. Copy both connection strings.
# 2. Put them in .env.local (already gitignored). Never commit them.
#      DATABASE_URL=<pooled string of rbac-dev>
#      DATABASE_URL_DIRECT=<direct string of rbac-dev>
# 3. Install and check
cd apps\api
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m db.migrate status
.venv\Scripts\python -m db.migrate up
.venv\Scripts\python -m db.seed
# 4. Tests use TEST_DATABASE_URL, a second throwaway database
.venv\Scripts\python -m pytest
# 5. Run
.venv\Scripts\python -m uvicorn main:app --reload --port 8000
# in another terminal at the repo root:  npm install ; npm run dev:web
```

If the branch was copied from a database set up with `install.sql`, `up` stops with "Tables already exist". Check the table count, run `db.migrate baseline` once, then `up`.

### 26.7 Checklist for adding any new feature later

- [ ] Which module, feature and actions? Add rows to sections 10 or 11
- [ ] Risk tier, scopes, dependencies, conflicts, owner-only or creator-only
- [ ] New migration that inserts the keys (never edit an old one)
- [ ] Constant in `keys.py`
- [ ] Server check on **every** endpoint, including lists, files and exports
- [ ] Branch and company filter in every query
- [ ] Audit entry for writes, step-up for R3
- [ ] Collision rule needed? Add a database constraint
- [ ] UI uses `can(key)`, with locked, empty, loading and error states
- [ ] Notification recipients chosen by permission, not role name
- [ ] Tests: allowed, denied, other branch, other company
- [ ] Templates updated if useful (existing roles stay unchanged)
- [ ] Decide whether existing roles should get the new key. Default: no
- [ ] Update this document

---

## 27. Open questions and assumptions

| # | Question | Assumed |
|---|---|---|
| Q1 | May brands see the agency's name outside a campaign? | No |
| Q2 | Staff sign-in by our API rather than Neon Auth? | Yes (5.3) |
| Q3 | Creator-only list complete? | Yes (D13) |
| Q4 | Manager contact lock strict by default? | Yes |
| Q5 | May a Password Admin reset more senior members? | Only with the explicit flag (14.3) |
| Q6 | One owner enough? | Yes for v1 |
| Q7 | Which payment provider and in which countries? | Undecided. Blocks real money |
| Q8 | Should the platform pay agency fees by splitting payments? | Later |
| Q9 | Personal manager alongside an agency manager? | Allowed |
| Q10 | Brand signs with the creator, not the agency? | Yes (D18). Confirm first |
| Q11 | May agencies invite creators they do not represent? | Yes, per campaign (D20) |
| Q12 | Should a brand be barred from approaching an agency-sourced creator directly for a period? | No. Needs a legal clause if wanted |
| Q13 | Does the platform charge agencies? | Undecided |

---

## 28. Glossary

| Term | Meaning |
|---|---|
| Claim | Short lock on a (company, creator) pair before outreach |
| Step-up | Fresh proof for a sensitive action |
| Scope | How far a grant reaches: own, branch, company |
| Override | A per-person allow or deny on top of roles |
| Protected hold | Funds reserved with the payment provider until release |
| TOTP | Six-digit authenticator app code |
| RLS | Row-level security: database rules limiting which rows a connection sees |
| Mandate | A brand's permission for an agency to bring creators to one brief |
| Account lead | The one agency staffer who speaks to a given brand |
| Campaign-only creator | A creator who agreed to one campaign without representation |
| Agency-sourced deal | A deal created from a mandate |
