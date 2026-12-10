# real real flow

# **🧭 CollaboNet: Final Application Flow & Design**

<aside> 🎯 **What this is:** the target design for CollaboNet. One continuous pipeline where every module is a stage, and the **Deal** is the single source of truth.

**Two personas:** 🏢 Brand (an **organization** with branches and a team) and 🎬 Creator (an **individual** who may work with a manager). Both can network, but only brands host events, post briefs and fund deals.

**Who acts:** people sign in, but the **parties to a deal are the Brand organization and the Creator**. Every action is done by a named person in a role and is logged (sections 3 to 6). </aside>

<aside> 🆕 **Revision 2 adds:** the organization model with branches and roles (sections 3 and 4), the **outreach ownership rule** so one brand never contacts the same creator twice (section 5), the RBAC flaws and their safeguards (section 6), and approval gates carried through the contract, payment, dispute and review flows. </aside>

---

## **1️⃣ Design Principles**

| **#** | **Principle** | **What it means in the product** |
| --- | --- | --- |
| 1 | **One spine** | Every module is a step on one pipeline. Each step has one primary action that carries context forward. |
| 2 | **Invite or apply, then talk** | Chat with a creator opens **only after an invite is accepted** (or an application is accepted). No cold messages. |
| 3 | **One Deal record** | Chat, contract, deliverables, payments, activity and reviews all live in one Deal workspace. |
| 4 | **Money follows proof** | A deal goes active only after both signatures **and** a protected payment hold. Funds release only on an approved deliverable. |
| 5 | **No dead ends** | Every state has a way forward, including disputes (AI mediator, then human review). |
| 6 | **Two-way trust** | Brands and creators review each other when a deal or event ends. Reviews are revealed together. |
| 7 | **Context is never re-typed** | Brief, event, chat and invite details prefill the contract. |
| 8 | **Organizations act, people are accountable** | A deal's parties are the Brand organization and the Creator. Every action is done by a named person with a role and is logged, including "on behalf of" actions |
| 9 | **One brand, one voice** | A creator hears from a brand through one relationship owner at a time. Never two employees, never two branches, never two parallel threads. It means one creator talks to only one employee from one company not multiple employees from same company |
| 10 | **Least privilege, split duties** | People see and do only what their role needs. No single person can draft, sign, fund, approve and release the same deal |
| 11 | **The creator holds the keys** | A manager works inside limits the creator sets. Identity, payout destination, security and dispute decisions stay with the creator. |
| 12 | Customizable RBAC | Organisaations and creators can both assign different roles and custom features/ perms to different roles as per their cocnvenience. |
| 13 | Use biometric signs | Use biometric signs for authentications when important changes/ stages in contract. |
| 14 | Data exporting option for dispute cases. | In a dispute, the brands and organisation both can download their deal contracts and chats in a pdf format. 
Also, the time and connection and application request sent. |

---

## **3️⃣ Organizations, Roles and Access (RBAC)**

<aside> 🧱 **Core rule:** a **person** has an account. A **Brand** is an organization and a **Creator** is an individual business. **Deals belong to the organization or the creator, never to one employee.** People act on their behalf, inside the limits of a role. </aside>

### **Brand organization**

```
flowchart TD
    ORG["🏢 Brand organization"]
    ORG --> OWN["👑 Owners"]
    ORG --> BMG["🧭 Brand Managers: all branches"]
    ORG --> FIN["💳 Finance: org-wide or one branch"]
    ORG --> BR1["📍 Branch: Mumbai"]
    ORG --> BR2["📍 Branch: Delhi"]
    BR1 --> BM1["Branch Manager"]
    BR1 --> ME1["📣 Marketing employees"]
    BR2 --> BM2["Branch Manager"]
    BR2 --> ME2["📣 Marketing employees"]
    Custom Role(any name) --> custom permissions
```

| **Role** | **Scope** | **What they do** | **What they cannot do** |
| --- | --- | --- | --- |
| 👑 **Owner** | Whole organization | Legal owner of the account. Billing, verification, appoints Brand Managers, closes the organization. Keep **at least two** | Cannot be removed by anyone except another Owner |
| 🧭 **Brand Manager** | All branches | Runs the brand's presence: branches, members, budgets, limits, outreach reassignment. Sees every deal | Cannot remove or demote an Owner. Cannot grant a role above their own |
| 📍 **Branch Manager** | One branch | Runs one branch: its team, briefs, events and deals. Approves inside the branch budget and their own limits | Cannot see other branches' rates, chats or deals |
| 📣 **Marketing Employee** | One branch, own work | Discovers creators, drafts briefs, claims creators and sends invites, chats, drafts contracts, reviews deliverables | Cannot sign, fund, raise disputes or change the team. Releases only up to their own limit |
| 💳 **Finance** | Organization or one branch | Places protected holds, second-approves releases, handles refunds, sees payment data | Cannot contact creators or edit briefs |
| 👁️ **Viewer** | Organization or one branch | Read-only access for legal, audit or leadership | Cannot act |
| Custom Role |  | Organisaations and creators can both assign different roles and custom features/ perms to different roles as per their cocnvenience. |  |

A person can hold different roles in different branches (for example Marketing in Mumbai and Viewer in Delhi). Members join by invite from an Owner, a Brand Manager, or a Branch Manager (own branch, lower roles only).

### **Permission flags and limits**

Roles say what a person can do. Flags and limits say **how much**. They are set per person by a Brand Manager or Owner.

### **Who sees what inside a brand**

| **Data** | **Who sees it** |
| --- | --- |
| Creator's public Media Kit | Every brand member |
| Outreach status chip (who owns the creator, which branch) | Every brand member. Shows the owner and branch only, never rates or terms |
| Chat, rates, contract terms and amounts of a deal | Deal participants, their Branch Manager, Owners, Brand Managers. Finance sees amounts |
| Branch data (briefs, events, budgets) | Members of that branch and org-level roles |
| Audit log | Owners and Brand Managers. Branch Managers see their own branch |
| Creator contact details (email, phone) | Nobody. All contact happens through platform chat |

### **Creator side**

```
flowchart TD
    CR["🎬 Creator: identity, audience, money"]
    CR -->|"invites and sets scope"| MG["🧑💼 Manager"]
    MG -->|"acts on behalf of, inside scope"| WORK["Invites, chat, contracts, deliverables"]
    CR -->|"only the creator"| KEYS["🔑 Payout account, identity, security, dispute decisions, reviews"]
```

| **Role** | **Who they are** | **Default access** |
| --- | --- | --- |
| 🎬 **Creator (owner)** | The person whose name, audience and money this is | Everything. The only role that can change payout details, security settings, rates, or add and remove a manager |
| 🧑💼 **Creator Manager (delegate)** | Agent, agency staff or personal manager, invited by the creator and verified | **Less transparency by design.** Sees and does only what the creator's scope grants. Every action is labeled "by Manager, on behalf of Creator" |

### **Manager scope presets**

The creator picks a preset, then can adjust it per item and per deal. A creator can have more than one manager, each with their own scope.

| **Preset** | **Can see** | **Can do** |
| --- | --- | --- |
| 🗓️ **Scheduler** | Calendar, invites and applications (titles, dates), deliverable due dates | Nothing binding. Can suggest replies and add manual calendar events |
| 💬 **Negotiator** | Scheduler, plus briefs, chat, contract terms and amounts | Chat, apply to briefs, propose and counter contract versions. Cannot accept, sign or submit |
| 🧑💼 **Operator** | Negotiator, plus deliverables and payment **status** | Respond to invites, join events, submit deliverables, edit Media Kit content, prepare dispute evidence |

Optional toggles the creator can add: **Payment amounts**, **Earnings history**, **Dispute details**, **Delegated signing** (with a per-deal cap), and **Ask me first** (every binding manager action waits for the creator's confirmation).

**Never visible to a manager, not toggleable:** payout account and bank or tax details, identity and verification documents, password and 2FA settings, private platform feedback, the creator's private notes and minimum-rate floor.

Hidden items show as 🔒 rather than disappearing, so a manager knows something exists and can ask for access.

---

## **4️⃣ Permission Matrix**

**How to read:** ✅ allowed · 🟡 allowed with a condition (see notes) · 👁️ view only · ❌ not allowed. Every check runs on the server and anything not listed is denied.

### **Brand side**

| **Action** | **👑 Owner** | **🧭 Brand Mgr** | **📍 Branch Mgr** | **📣 Marketing** | **💳 Finance** | **👁️ Viewer** |
| --- | --- | --- | --- | --- | --- | --- |
| Manage members, roles, branches | ✅ | 🟡 1 | 🟡 2 | ❌ | ❌ | ❌ |
| Set budgets, approval and release limits | ✅ | ✅ | 🟡 3 | ❌ | ❌ | ❌ |
| Edit Company Portfolio | ✅ | ✅ | 🟡 own branch section | ❌ | ❌ | ❌ |
| Discover creators, open Media Kits | ✅ | ✅ | ✅ | ✅ | ❌ | 👁️ |
| Claim a creator and send invites | 🟡 4 | 🟡 4 | 🟡 4 | 🟡 4 | ❌ | ❌ |
| Draft briefs and events | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ |
| Publish briefs and events | ✅ | ✅ | ✅ | 🟡 5 | ❌ | ❌ |
| Accept or reject applications | ✅ | ✅ | ✅ | 🟡 own briefs | ❌ | ❌ |
| Chat with creators | ✅ | ✅ | ✅ | 🟡 own engagements | ❌ | 👁️ |
| Draft and send contracts | ✅ | ✅ | ✅ | 🟡 6 | ❌ | ❌ |
| Sign contracts for the brand | ✅ | 🟡 7 | 🟡 7 | ❌ | ❌ | ❌ |
| Place protected hold (fund) | ✅ | 🟡 8 | ❌ | ❌ | ✅ | ❌ |
| Approve deliverables | ✅ | ✅ | ✅ | 🟡 own deals | ❌ | ❌ |
| Release funds on an approved deliverable | ✅ | ✅ | 🟡 9 | 🟡 9 | ✅ second approver | ❌ |
| Raise a dispute | ✅ | ✅ | 🟡 request, then confirm | 🟡 request only | ❌ | ❌ |
| Accept or reject the AI dispute outcome | ✅ | ✅ | 🟡 within branch limit | ❌ | ❌ | ❌ |
| Write the brand's review | ✅ | ✅ | ✅ | 🟡 if deal owner | ❌ | ❌ |
| View payment amounts | ✅ | ✅ | 🟡 own branch | 🟡 own deals | ✅ | 👁️ summary |
| Export roster or creator data | ✅ | 🟡 logged and rate limited | ❌ | ❌ | ❌ | ❌ |
| View audit log | ✅ | ✅ | 🟡 own branch | ❌ | 🟡 payments only | 👁️ |

**Notes**

1. A Brand Manager cannot touch Owners and cannot grant a role above their own.
2. A Branch Manager manages Marketing and Viewer members of their own branch only.
3. Inside the branch budget the Brand Manager assigned.
4. Everyone, including Owners, goes through the **outreach check** (section 5). The check is the same for all roles.
5. Within the brief's budget cap. Above it, a Branch or Brand Manager approves.
6. Up to the person's **approval limit**. Above it, the contract goes to internal approval before it reaches the creator.
7. Needs the **Authorized Signatory** flag and stays within the signing limit. Above it, a second signatory signs.
8. Needs the **Funder** flag.
9. Up to the person's **release limit**. Above it, a second approver (Finance or Brand Manager) releases.

### **Creator side**

| **Action** | **🎬 Creator** | **🧑💼 Manager** |
| --- | --- | --- |
| View invites, applications, calendar | ✅ | ✅ Scheduler and above |
| Read chat, contract terms and amounts | ✅ | ✅ Negotiator and above |
| Chat with the brand | ✅ | ✅ Negotiator and above, labeled **Manager** |
| Apply to briefs | ✅ | ✅ Negotiator and above |
| Propose or counter contract versions | ✅ | ✅ Negotiator and above |
| Accept or decline invites, join walk-in events | ✅ | 🟡 Operator. Creator can require **Ask me first** |
| Accept a contract version and sign | ✅ | 🟡 Only with **Delegated signing**, within the per-deal cap |
| Submit deliverables | ✅ | ✅ Operator |
| Edit Media Kit content (bio, portfolio) | ✅ | ✅ Operator |
| Edit rates and the private rate floor | ✅ | ❌ Can suggest only |
| View payment status | ✅ | ✅ Operator |
| View payment amounts and earnings | ✅ | 🟡 Only if the creator turns it on |
| Change payout account, tax or identity details | ✅ | ❌ Never |
| Raise a dispute, accept or reject the AI outcome | ✅ | ❌ Can prepare evidence at Operator scope |
| Submit the creator's review | ✅ | ❌ Can draft |
| Add or remove managers, change scopes, security settings | ✅ | ❌ Never |
| See the manager activity log | ✅ | ✅ Own actions only |

---

## **5️⃣ Outreach Ownership: One Brand, One Voice**

<aside> 🧯 **The problem this solves:** Brand X has Riya in Mumbai and Aman in Delhi. Both open Discover, find the same creator and both press **Invite**. The creator gets two invites, two chats and maybe two different prices from one brand. **The brand must speak to a creator with one voice.** </aside>

### **The rule**

> **For each pair of (Brand organization, Creator) there is one relationship owner at a time, and only the owner can send outreach.** Everyone else can ask, request a handoff, or be given delegation. The lock belongs to the brand, not to a person or a branch.
> 

### **Claim lifecycle**

```
stateDiagram-v2
    [*] --> available
    available --> claimed: member opens Invite
    claimed --> available: draft abandoned or lock expires
    claimed --> invited: owner sends invite
    invited --> engaged: creator accepts or application accepted
    invited --> available: expired, withdrawn or rejected
    invited --> cooldown: creator declined
    cooldown --> available: cooldown ends
    engaged --> available: deal completed or relationship ended
```

### **What happens when two people reach for the same creator**

```
sequenceDiagram
    autonumber
    actor Riya as Marketing Mumbai
    actor Aman as Marketing Delhi
    participant Check as Outreach check
    actor BM as Branch or Brand Manager
    actor Creator

    Riya->>Check: Open Invite for the creator
    Aman->>Check: Open Invite for the same creator a moment later
    Check-->>Riya: Claim granted, 30 minute lock
    Check-->>Aman: Refused, owner is Riya in Mumbai
    Aman->>Riya: Request handoff or delegation, with a reason
    alt Riya approves
        Riya-->>Check: Transfer ownership or delegate one brief to Aman
        Check-->>Aman: You can now send outreach for that brief
    else No reply in 24 hours
        Check->>BM: Escalate to Branch Manager, then Brand Manager
        BM-->>Check: Decide and log the decision
    end
    Riya->>Check: Send invite
    Check->>Creator: One invite from the brand, with a named contact
```

### **Rules**

| **#** | **Rule** | **Detail** |
| --- | --- | --- |
| 1 | **The lock is per Brand and Creator** | Not per employee, not per branch. One active outreach owner at a time |
| 2 | **Claim before you write** | Opening Invite, single or bulk, takes a **soft claim** for 30 minutes. It becomes an **engagement** when the invite is sent. Sending without a claim is impossible |
| 3 | **First valid claim wins** | The server decides in one atomic step. The second person is refused with a clear message and is never silently queued |
| 4 | **One creator, one thread, one named contact** | The creator sees the brand and a contact label such as "Brand X, contact Riya". Colleagues join the same thread as labeled participants. No parallel threads |
| 5 | **Others can ask, not send** | Blocked colleagues get: **Ask owner**, **Request handoff**, **Ask for delegation**, **Notify me when free** |
| 6 | **Handoff needs consent** | The owner approves. No reply in 24 hours escalates to the Branch Manager, then the Brand Manager. A Brand Manager can force a reassignment. All of it is logged |
| 7 | **Delegation per campaign** | The owner can delegate one brief or event's outreach to a colleague, for example Delhi's Aman for Delhi's brief, without giving up the relationship. The creator still sees one brand and one thread, and each brief becomes its own deal |
| 8 | **Release triggers** | Invite expired, withdrawn or rejected. Owner inactive for 7 days (warning on day 5). Owner suspended, removed or moved. Deal completed or relationship ended (the previous owner stays as preferred contact for 90 days, as a soft hint only) |
| 9 | **Cooldown after a decline** | The whole brand waits (default 30 days) before inviting that creator to the same brief again. The creator's own application is never blocked |
| 10 | **Inbound is never blocked** | If the creator applies or joins on their own, the brief or event owner handles it. An existing relationship owner is added as a watcher so the creator still hears one voice |
| 11 | **Bulk invites check everyone** | Selecting 50 creators for an event runs the check on each. Conflicts are listed and must be resolved first. The free creators go out |
| 12 | **The conflict stays internal** | Claims, conflicts and handoffs are brand-internal. The creator only sees the one final invite |

All times and limits above are defaults the Brand Manager can tune.

### **What a Discover card shows (brand-internal)**

| **Chip** | **Meaning** | **What the viewer can do** |
| --- | --- | --- |
| 🟢 **Available** | No active outreach | Claim and invite |
| 🟡 **Being contacted by [Name, Branch]** | A colleague holds a claim or an unanswered invite | Ask owner, request handoff, notify me |
| 🔵 **Engaged with [Name, Branch]** | Accepted, chat or deal in progress | Ask owner, request handoff or delegation |
| ⚪ **Worked with [Branch] before** | Past relationship, no active lock | Claim. The previous owner gets a courtesy notice |
| ⏳ **Declined us, cooling down until [date]** | The creator declined | Wait. The creator can still apply |

Across branches the chip shows only the owner's name and branch. It never shows rates, terms or message content.

### **Where it connects**

- **Briefs and events:** every invite goes through the check (sections 10 and 11).
- **Chat:** one thread per Brand and Creator with labeled participants (section 12).
- **Notifications:** conflicts and handoffs go to the owner first, then escalate (section 19).
- **Roster:** every saved creator shows its relationship owner (section 7).

---

## **6️⃣ RBAC Flaws and Safeguards**

RBAC is where marketplaces usually leak money, data and trust. These are the failure modes we can see coming, and the rule that closes each one.

### **Brand side**

| **#** | **Flaw** | **How it breaks** | **Safeguard** |
| --- | --- | --- | --- |
| B1 | **Duplicate outreach** from two employees or branches | Creator gets two invites, two chats, two prices. The brand looks disorganized | One relationship owner per Brand and Creator, claim before contact, handoff and delegation (section 5) |
| B2 | **Cross-branch leakage** | A Mumbai employee reads Delhi's creator rates, budgets and negotiations | Branch-scoped data. Cross-branch view shows only the status chip. Rates, chat and amounts limited to deal participants and managers. **Request access** flow with approval and expiry |
| B3 | **One person does everything** | The same employee drafts, signs, funds, approves and releases. Easy route to fraud, kickbacks or a collusive creator | Split duties: drafter, signer, funder and releaser are different permissions. Release above a limit needs a second approver. Alert on repeat pairs (same employee and creator, rising amounts) |
| B4 | **The wrong person binds the company** | A marketing intern signs a very large contract | **Authorized Signatory** flag with a signing limit. The contract records who signed and in what capacity. Above the limit a second signatory is required |
| B5 | **Role escalation and lockout** | A manager promotes themselves, removes an Owner, or the last Owner leaves | Nobody grants above their own role. Only Owners change Owners. Minimum two Owners. Role changes need 2FA, alert the Owners and are logged. Elevated access can be time-boxed |
| B6 | **Employee leaves with the relationships** | Chats, claims and deals orphaned, or contacts taken out of the platform | The organization owns every engagement. Offboarding suspends the person, ends sessions, releases claims and puts their engagements in a reassignment queue for the Branch Manager. Creator contact details are never shown. Exports are limited and logged |
| B7 | **Deals stall because an approver is away** | Deliverables sit unreviewed, creators wait, money stays held | Every deal has an owner and a named backup. Reminders escalate to the Branch Manager, then the Brand Manager. Past the contract's response window the creator can raise a dispute (section 15) |
| B8 | **Shared logins** | Five people use one account. Nobody is accountable | Named seats only, work-email verification, 2FA for Owners, Signatories, Funders and Finance, device and session log |
| B9 | **Reviews turn personal** | An employee retaliates in a review, or a creator names and shames an employee | Reviews belong to the **Brand and branch**, written by the deal owner and visible to Owners and Brand Managers. Employee names are never public. Creators can report staff conduct privately to the Brand Manager and the platform |

### **Creator side**

| **#** | **Flaw** | **How it breaks** | **Safeguard** |
| --- | --- | --- | --- |
| C1 | **Fake or unverified manager** | Someone claims to represent a creator, negotiates and collects money | Only the creator can invite a manager. Managers are verified individuals. Brands see an **Authorized by creator** badge and cannot add managers. The creator can revoke at any moment, which ends sessions and freezes pending actions |
| C2 | **Manager diverts money or signs bad deals** | Payout changed to a manager's account, or terms accepted without the creator's knowledge | Payout account is creator-only with step-up auth and a 48 hour cooling-off after any change, plus an alert. The payee is written into the contract. **Delegated signing** is off by default and capped. **Ask me first** mode holds binding actions for the creator. Every manager action appears in the creator's activity feed |
| C3 | **Transparency set wrong** | Too little: the manager cannot do the job. Too much: the creator's private data leaks | Presets plus per-item and per-deal toggles. Hidden items show as 🔒 with **Request access**. A negotiating manager always sees the terms they negotiate. Bank, tax and identity data stay hidden always |
| C4 | **Brand bypasses the manager, or two voices conflict** | The brand messages the creator directly while the manager negotiates, and answers differ | One shared thread with labeled participants. The creator picks **Manager first** or **Either of us**. On binding decisions the creator's own action wins. The brand sees who said what |
| C5 | **One manager, many creators** | Acting for the wrong creator, or two clients of one manager compete for the same brief | Explicit **Acting as** switcher with a persistent banner. Strict data separation between creators. The platform tags applications from the same manager so the brand sees the overlap |
| C6 | **The manager relationship ends badly** |  | The creator owns the workspace, chats and deals. Revoking a manager keeps the history, and running deals continue with the creator. The brand is told the contact changed |
| C7 | **Non-delegable actions get delegated** | A manager accepts a dispute split, submits a public review or edits KYC | Payout, identity, security, dispute decisions and review submission are creator-only. A manager can only draft or prepare |

### **Cross-cutting**

| **#** | **Flaw** | **How it breaks** | **Safeguard** |
| --- | --- | --- | --- |
| X1 | **No clear accountability** | Nobody can say who did what, or on whose behalf | Every action logs actor, role, "on behalf of", time and device in an immutable audit log. Brand admins and the creator can see it. The AI mediator and the human panel can use it as evidence |
| X2 | **Permissions enforced only in the UI** | A hidden button is bypassed through a direct request | Every check runs on the server, deny by default. The UI only reflects it |
| X3 | **Roles change in the middle of a deal** | A signer or approver is demoted while a deal is live | A signed deal is not changed by later role changes. Authority is checked and recorded at the moment of signing. Removed owners trigger an explicit reassignment |
| X4 | **Notification overload and leakage** | Everyone on the team hears about everything, including private deal details | Route by ownership and approval duty, not by team  |
| X5 | **Too heavy for a small brand** | A solo founder is forced through approvals and roles | A solo brand is an organization with one Owner who holds every flag. Roles and approvals stay optional until a second member is added. Owners switch approvals on when ready |

<aside> 🛡️ **Four principles behind every safeguard:** (1) the organization owns, the person acts; (2) no single person completes a money flow alone; (3) creator-only actions are never delegable; (4) every action is attributable. </aside>

---

## **7️⃣ Navigation by Role**

Nav items appear only if the member's role grants them. Org-level roles get a **branch switcher** (All branches, or one branch). Branch-level roles are fixed to their own branch.

### **🏢 Brand**

| **Nav item** | **What it is** |
| --- | --- |
| **Home** | Dashboard scoped to the member's role and branch: pending actions, applications to review, invites awaiting reply, deals needing funding, approvals waiting, upcoming events |
| **Discover Creators** | Search with filters, open **Media Kit**, **Invite** to a brief or event. Every creator card shows an internal **outreach status** (section 5) |
| **Briefs** | Create and manage campaign briefs. Review applicants and sent invites |
| **Events** | Host events (**Walk-in** or **Invite-only**), manage attendees |
| **Roster** | Accepted creators the brand has worked with or saved, each with its **relationship owner** |
| **Inbox** | All chat threads (only with accepted counterparts) |
| **Deals** | Deal workspace for every contract |
| **Calendar** | One unified calendar (see section 17) |
| **Company Portfolio** | Public brand profile (see section 18) |
| **Approvals** | *Branch Manager, Brand Manager, Finance, Owner.* Queue of spend, publish, signing, release and handoff requests |
| **Team & Access** | *Owner, Brand Manager, and Branch Manager for their own branch.* Branches, members, roles, limits, audit log |

### **🎬 Creator**

| **Nav item** | **What it is** |
| --- | --- |
| **Home** | Dashboard: invites, application statuses, deliverables due, payments |
| **Find Work** | Open briefs and open (walk-in) events |
| **Invites & Applications** | Invites received (briefs, events, collabs) and applications sent |
| **Network** | Creator-to-creator: Discover · Connections · Requests · Collaborations |
| **Inbox** | Chat threads (only with accepted counterparts) |
| **Deals** | Deal workspace for every contract |
| **Calendar** | One unified calendar |
| **Profile** | Media Kit, platforms, rates, portfolio, verification badges |
| **Team & Manager** | *Creator only.* Invite or remove a manager, set their scope, review every action they took, payout and security settings |
| Activity | where applied, and show activity of what manager and all are doing |

<aside> 💡 The label **Explore** is gone. Brands use **Discover Creators**; creators use **Find Work**. Each name says what it does. </aside>

<aside> 👤 **Managers** use the creator's navigation behind an **Acting as** banner. Items outside their scope show as 🔒 instead of disappearing, so they know what exists and can request access. </aside>

---

## **8️⃣ Master Flow**

```mermaid
flowchart TD
    subgraph S0["0 · Onboard (once)"]
        O1["Sign in"] --> O1b{"Joined through an invite?"}
        O1b -->|"no"| O2["Pick role"]
        O1b -->|"yes: brand staff or creator manager"| O1c["Join the workspace with the assigned role and scope"]
        O2 --> O3["Profile setup: genre, platforms, rates, portfolio or company details"]
        O3 --> O3b["Brand: set up organization, branches, team roles and limits. Creator: optionally invite a manager"]
        O3b --> O4["Verification: start now or skip for now"]
    end

    subgraph S1["1 · Discover"]
        D1{"Persona"}
        D1 -->|Brand| B1["Discover Creators: filters + Media Kit"]
        D1 -->|Creator| C1["Find Work: open briefs + walk-in events"]
        D1 -->|"Creator networking"| C2["Network: other creators"]
    end

    subgraph S2["2 · Engage"]
        CL{"Outreach check: is this creator free for the brand?"}
        CX["Ask owner or request handoff"]
        B2["Relationship owner invites creator to brief or event"]
        B3["Brand posts brief or hosts event"]
        C3["Creator, or manager with scope, applies to brief or joins walk-in event"]
        C4["Creator sends collaboration request"]
        ACC{"Accepted?"}
        CL -->|"free: claim taken"| B2
        CL -->|"owned by a colleague"| CX
        CX -->|"handoff approved"| B2
        B2 --> ACC
        C3 --> ACC
        C4 --> ACC
    end

    subgraph S3["3 · Converse"]
        M0["Chat unlocks only after acceptance"]
        M1["Thread: negotiate scope"]
        M2["Propose contract button in thread"]
        M0 --> M1 --> M2
    end

    subgraph S4["4 · Contract"]
        K1["Deal room prefilled from brief, event and chat"]
        K0{"Within drafter approval limit?"}
        K0a["Internal approval: Branch or Brand Manager"]
        K2["Send version, counterpart reviews"]
        K3["Signed snapshot locked, records who signed and in what capacity"]
        K1 --> K0
        K0 -->|yes| K2
        K0 -->|no| K0a
        K0a -->|approved| K2
        K2 -->|"request changes"| K2
        K2 -->|"authorized signatory and creator sign"| K3
    end

    subgraph S5["5 · Fund"]
        P1["Finance or authorized funder places hold: 100% or per milestone"]
        A1["Deal ACTIVE"]
        P1 -->|"payment held"| A1
        P1 -->|"not funded"| P1
    end

    subgraph S6["6 · Execute"]
        W1["Deliverables workspace"]
        W2["Creator submits file or link"]
        W3{"Brand reviews"}
        W4["Approved: release that milestone, second approver if over limit"]
        W1 --> W2 --> W3
        W3 -->|"changes requested"| W2
        W3 -->|approves| W4
    end

    subgraph S7["7 · Close and trust"]
        R1["All deliverables and payments resolved"]
        R2["Mark complete"]
        R3["Both give feedback and review"]
        R4["Reviews revealed together"]
        R1 --> R2 --> R3 --> R4
    end

    subgraph SD["Dispute path"]
        X1["Funds frozen, evidence collected"]
        X2["AI mediator scores both sides"]
        X3{"Both accept?"}
        X4["Human review panel"]
        X5["Outcome applied"]
        X1 --> X2 --> X3
        X3 -->|yes| X5
        X3 -->|no| X4 --> X5
    end

    O4 --> D1
    O1c --> D1
    B1 --> CL
    B1 --> B3
    C1 --> C3
    C2 --> C4
    ACC -->|yes| M0
    ACC -->|no| D1
    M2 --> K1
    K3 --> P1
    A1 --> W1
    W4 --> R1

    A1 -. "dispute raised" .-> X1
    W3 -. "dispute raised" .-> X1
    X5 --> R1
```

---

## **9️⃣ Engage: Three Ways In, One Gate**

All entry paths end at the same gate: **nothing opens a chat until the other side accepts.** Outbound brand invites also pass an **outreach check** first, so a creator never receives two invites from two people at the same brand (section 5).

```mermaid
flowchart TD
    subgraph BRIEF["Brief"]
        BR1["Brand posts brief"]
        BR2["Creators apply"]
        BR3["Brand invites creators directly"]
        BR1 --> BR2
        BR1 --> BR3
    end

    subgraph EVENT["Event"]
        EV1["Brand hosts event"]
        EV2["Walk-in: creators join directly"]
        EV3["Invite-only: brand invites selected creators"]
        EV1 --> EV2
        EV1 --> EV3
    end

    subgraph NET["Network"]
        NT1["Creator sends collaboration request"]
    end

    BR3 --> CLAIM{{"🔒 Outreach check: one sender per brand and creator"}}
    EV3 --> CLAIM
    BR2 -->|"brand accepts application"| GATE
    CLAIM -->|"owner sends invite, creator accepts"| GATE
    EV2 -->|"spot confirmed"| GATE
    NT1 -->|"creator accepts request"| GATE

    GATE{{"✅ Acceptance gate"}}
    GATE --> CHAT["💬 Chat thread created"]
    CHAT --> DEALCTA["Open deal room: prefilled from source"]
```

### **Who can start what**

| **Action** | **Brand side (member with permission)** | **Creator side** |
| --- | --- | --- |
| Post a brief | ✅ Marketing and above. Over the budget cap needs approval | ❌ |
| Apply to a brief | ❌ | ✅ Creator, or manager with Negotiator scope or higher |
| **Invite creators to a brief** (directly from Discover, no prior connection needed) | ✅ Marketing and above, **only after the outreach check** (section 5) | ❌ |
| Host an event | ✅ Branch Manager and above. Marketing drafts | ❌ |
| Join a walk-in event | ❌ | ✅ Creator, or manager with Operator scope |
| **Invite creators to an invite-only event** | ✅ Event owner, after the outreach check on every invitee | ❌ |
| Accept or decline an invite | ❌ | ✅ Creator, or manager with Operator scope (the creator can require "Ask me first") |
| Send a collaboration request to another creator | ❌ | ✅ Creator. A manager can draft it |
| **Start a chat** | Only after the creator **accepts an invite**, or the brand **accepts an application** | Only after acceptance, same rules |

### **Invite and application lifecycle**

```mermaid
stateDiagram-v2
    [*] --> invited: relationship owner sends invite
    [*] --> applied: creator applies
    invited --> accepted: creator accepts
    invited --> declined: creator declines
    invited --> expired: no reply by deadline
    invited --> withdrawn: owner or manager withdraws
    applied --> accepted: brand accepts
    applied --> rejected: brand rejects
    applied --> withdrawn: creator withdraws
    accepted --> chat_open: thread created
    declined --> [*]
    expired --> [*]
    rejected --> [*]
    withdrawn --> [*]
    chat_open --> [*]
```

---

## **🔟 Events: Walk-in and Invite-only**

Brands host events in one of two modes. Every event has an **owner** and a **branch** (or is org-wide). Only the owner, the Branch Manager or higher can change capacity, approve walk-ins or edit the invite list.

|  | **🚶 Walk-in (open)** | **🔒 Invite-only** |
| --- | --- | --- |
| **Who can join** | Any verified creator who meets the event's criteria | Only creators the brand invited |
| **How creators find it** | Listed in **Find Work** | Not listed. Appears only in the invitee's **Invites & Applications** |
| **How a creator gets in** | Taps **Join** (instant until capacity, or brand-approved if the host turns on approval) | Taps **Accept invite** |
| **Capacity** | Brand sets max attendees | Brand sets max invites accepted |
| **Chat with the brand** | Opens after the creator's spot is confirmed | Opens after the creator accepts |
| **Paid participation** | Optional: attach a deal to the event | Optional: attach a deal to the event |

```mermaid
flowchart TD
    E0["Brand creates event: title, date, venue, deliverables, capacity"]
    E1{"Event mode"}
    E0 --> E1

    E1 -->|"🚶 Walk-in"| W1["Event published in Find Work"]
    W1 --> W2["Creator taps Join"]
    W2 --> W3{"Host approval required?"}
    W3 -->|no| W4["Spot confirmed"]
    W3 -->|yes| W5["Brand approves or rejects"]
    W5 -->|approved| W4
    W5 -->|rejected| WX["Creator notified"]

    E1 -->|"🔒 Invite-only"| I1["Event owner selects creators from Discover or Roster, outreach check runs on each"]
    I1 --> I2["Invites sent"]
    I2 --> I3{"Creator response"}
    I3 -->|accept| W4
    I3 -->|decline| IX["Slot released, brand notified"]

    W4 --> C1["Chat thread opens"]
    C1 --> P{"Paid participation?"}
    P -->|yes| D1["Deal room prefilled from event"]
    P -->|no| A1["Attendance record only"]
    D1 --> T1["Event day: added to Calendar"]
    A1 --> T1
    T1 --> END1["Event ends"]
    END1 --> RV["Feedback and reviews both ways"]
```

### **Event status**

```
stateDiagram-v2
    [*] --> draft
    draft --> published: brand publishes
    published --> full: capacity reached
    full --> published: a spot frees up
    published --> live: event starts
    full --> live: event starts
    live --> ended: event ends
    published --> cancelled: brand cancels
    full --> cancelled: brand cancels
    ended --> reviewed: both sides reviewed or window closes
    cancelled --> [*]
    reviewed --> [*]
```

---

## **1️⃣1️⃣ Briefs (Campaigns)**

A brief supports **both directions at the same time**: creators can apply, and the brand can invite more creators.

| **Brief feature** | **Behavior** |
| --- | --- |
| **Create** | Title, description, deliverables, budget, deadline, required platforms and genre |
| **Owner, branch, budget cap** | Every brief has an owner, a branch (or org-wide) and a budget cap. Marketing can draft. Publishing above the cap needs Branch or Brand Manager approval |
| **Open applications** | Visible in Find Work. Creators apply with a short pitch and rates |
| **Direct invites** | From a brief or from Discover Creators, the brand can invite **any** creator, with no prior connection needed. Every invite passes the **outreach check**: if a colleague already owns the relationship with that creator, the invite is held until handoff or approval (section 5). Invites sit in the brief's **Invited** tab |
| **Applicants and invitees view** | One list with status chips: Applied · Invited · Accepted · Declined |
| **Accept** | Accepting an application, or the creator accepting an invite, creates the chat thread and shows **Open deal room** prefilled with the brief's title, deliverables, budget and deadline |
| **Close brief** | Confirm dialog. Open applications are rejected and pending invites expire |

### **Brief status**

```
stateDiagram-v2
    [*] --> draft
    draft --> open: published
    open --> filled: required creators accepted
    open --> closed: brand closes
    filled --> closed: brand closes
    filled --> open: a creator drops out
    closed --> [*]
```

---

## **1️⃣2️⃣ Chat (Inbox)**

| **Rule** | **Detail** |
| --- | --- |
| **Unlock** | Only after an invite is accepted, an application is accepted, or a walk-in spot is confirmed |
| **One thread per relationship** | One thread per Brand organization and Creator, reused as the **Chat tab** of every deal between them. Brand colleagues and the creator's manager join as labeled participants, never as separate threads |
| **Content** | Text, attachments, voice notes, AI summarize |
| **Primary action** | **Propose contract** button pinned in the thread. It opens the deal room prefilled from the source (brief, event, or collab) and the chat so far |
| **Context banner** | Top of the thread shows where it came from: brief, event or collab request |
| **Notifications** | Open the exact thread |
| **Participants and labels** | Brand side: the relationship owner plus colleagues the owner adds, each labeled with role and branch. Creator side: the creator, plus their manager if the creator allows it, labeled **Manager**. Nobody reads a thread they were not added to, except Owners and Brand Managers through a logged access |
| **Internal notes** | Each side has a private note area the other side never sees: brand-internal notes for colleagues, and a creator-manager side channel |
| **Routing** | The creator picks **Manager first** or **Either of us** for who answers the brand. If both answer, both replies show with labels, and the creator's own action always wins on binding decisions |
| Download /Export Chat | Only owners can export the chat. |

---

## **1️⃣3️⃣ Deal Workspace (Single Source of Truth)**

One Deal record replaces the old split across contracts, messages, board and calendar entries.

```mermaid
flowchart LR
    DEAL(("🗂️ DEAL"))
    DEAL --- T1["Overview"]
    DEAL --- T2["Chat"]
    DEAL --- T3["Contract"]
    DEAL --- T4["Deliverables"]
    DEAL --- T5["Payments"]
    DEAL --- T6["Activity"]
    DEAL --- T7["Dispute"]
    DEAL --- T8["Feedback and Reviews"]
    DEAL --- T9["People and Access"]
```

| **Tab** | **Contents** |
| --- | --- |
| **Overview** | Status, parties (Brand organization and branch, creator, and their named contacts), source (brief / event / collab), next action, key dates |
| **Chat** | The existing thread |
| **Contract** | Versions, field-level diff, change requests with resolve, signature pad, locked signed snapshot |
| **Deliverables** | Per-deliverable status, submit, review, approve, request changes, due dates |
| **Payments** | Protected payment hold, milestones, releases, refunds |
| **Activity** | Full audit log |
| **Dispute** | Visible only when a dispute is raised (see section 15) |
| **Feedback and Reviews** | Unlocks when the deal ends (see section 16) |
| **People and Access** | Deal owner and backup, named approvers, brand participants, the creator's manager and their scope on this deal, signatories, and the payee (read-only) |

### **Contract and activation**

```mermaid
flowchart TD
    A["Draft prefilled from brief, event and chat"] --> A2{"Brand side: within drafter approval limit?"}
    A2 -->|yes| B["Version sent to counterpart"]
    A2 -->|no| A3["Internal approval: Branch or Brand Manager"]
    A3 -->|approved| B
    A3 -->|rejected| A
    B --> C{"Counterpart response"}
    C -->|"request changes"| D["Change request with field-level diff"]
    D --> E["Author edits and resolves request"]
    E --> B
    C -->|accept| F["Creator signs, or manager only if signing is delegated"]
    F --> G["Brand authorized signatory signs, second signatory above signing limit"]
    G --> H["Signed snapshot locked, records who signed and in what capacity"]
    H --> I["pending_funding"]
    I --> J{"Finance or authorized funder places protected hold"}
    J -->|"funded"| K["Deal ACTIVE"]
    J -->|"not yet"| I
```

<aside> 🔐 **Activation rule:** a deal becomes **Active** only when both parties have signed **and** the payment hold is in place. Until then it is `pending_funding`. Calendar events, deliverable due dates and chat-to-deliverable features switch on at Active. Signatures must come from people with authority: the creator (or a manager the creator gave delegated signing) and an authorized signatory of the brand. A brand-side revision that raises the total above the drafter's limit goes back to internal approval. </aside>

### **Contract terms that make later steps work**

| **Term** | **Why it exists** |
| --- | --- |
| Deliverables list with due dates | Drives the Deliverables tab and Calendar |
| Milestones and payment split | Each approval releases the linked milestone |
| **Included revision rounds** | A deliverable cannot loop forever, and a dispute can only be raised after rounds are used or a deadline is missed |
| Acceptance criteria per deliverable | Used by the AI mediator if a dispute happens |
| Dispute resolution clause | Agrees in advance to AI mediation, then human review |
| **Parties and authority** | Brand organization and branch, the person who signed and their capacity, the creator, the creator's manager if any, and the **payee**: the creator's own verified payout account unless the creator explicitly names another payee in the contract |

### **Wording**

Use **"protected payment hold"** and **"released on approval"**. Avoid promising "escrow" or "payouts" beyond what the payment provider and legal structure support.

---

## **1️⃣4️⃣ Execution, Approval and Payment**

```mermaid
sequenceDiagram
    autonumber
    actor Creator
    participant Deliv as Deliverables tab
    participant Pay as Payments tab
    actor Brand
    actor Finance as Finance or Brand Manager

    Creator->>Deliv: Submit file or link with note, by creator or manager with Operator scope
    Deliv->>Brand: Notify, deep link to deliverable
    Brand->>Deliv: Open review
    alt Brand approves
        Brand->>Deliv: Approve
        opt Milestone above the approver release limit
            Deliv->>Finance: Second approval needed
            Finance->>Deliv: Approve release
        end
        Deliv->>Pay: Release linked milestone
        Pay-->>Creator: Funds released to the creator payout account
    else Brand requests changes within included rounds
        Brand->>Deliv: Request changes with comments
        Deliv->>Creator: Notify
        Creator->>Deliv: Resubmit
    else Rounds used up or deadline missed
        Brand->>Deliv: Raise dispute
        Note over Deliv,Pay: Funds frozen, see Dispute flow
    end
```

**Rules**

- Only the creator side can **Submit deliverables**: the creator, or a manager with Operator scope. Only the brand side can **Approve**: the deal owner or a named approver.
- **Approve and Release are separate permissions.** Approval confirms the work. Release moves money, and above the approver's release limit it needs a second approver (Finance or Brand Manager).
- No single click ever releases funds without an approved deliverable, and the person who approved a high-value milestone cannot be its only releaser.
- Funds go only to the payee named in the signed contract. A manager can never redirect them.
- Every destructive action (dispute, close brief, decline, cancel) asks for confirmation.

### **Deliverable status**

```
stateDiagram-v2
    [*] --> not_started
    not_started --> in_progress: creator starts
    in_progress --> submitted: file or link submitted
    submitted --> under_review: brand opens review
    under_review --> changes_requested: brand requests changes
    changes_requested --> in_progress: creator revises
    under_review --> approved: brand approves
    under_review --> disputed: dispute raised
    changes_requested --> disputed: dispute raised
    disputed --> approved: resolved in creator favor
    disputed --> rejected: resolved in brand favor
    approved --> [*]
    rejected --> [*]
```

### **Funding status**

```
stateDiagram-v2
    [*] --> unfunded
    unfunded --> pending_authorization: brand starts payment
    pending_authorization --> held: payment authorized
    pending_authorization --> unfunded: payment fails or cancelled
    held --> partially_released: milestone approved
    partially_released --> partially_released: next milestone approved
    partially_released --> released: final milestone approved
    held --> released: single deliverable approved
    held --> frozen: dispute raised
    partially_released --> frozen: dispute raised
    frozen --> held: resolved, work continues
    frozen --> partially_released: resolved with split
    frozen --> released: resolved to creator
    frozen --> refunded: resolved to brand
    held --> refunded: deal cancelled
    partially_released --> refunded: remaining balance returned
    released --> [*]
    refunded --> [*]
```

---

## **1️⃣5️⃣ Dispute Resolution: AI as the Man in the Middle**

When a deal cannot be resolved by the two parties, an **AI mediator** reviews the evidence and **scores both sides**. If either party disagrees, a **human review panel** makes the final call.

### **When a dispute can be raised**

- Included revision rounds are used up and the parties still disagree, **or**
- A deliverable or payment deadline is missed, **or**
- A party stops responding past the contract's response window.

### **Who can act in a dispute**

Raising a dispute freezes money and accepting an outcome is binding, so both are limited to people with authority.

| **Step** | **Brand side** | **Creator side** |
| --- | --- | --- |
| Raise a dispute | Brand Manager or Owner. The deal owner can request it, and the Branch Manager confirms | The creator. A manager can prepare it, the creator confirms |
| Upload evidence and statements | Deal participants | The creator, and a manager with Operator scope |
| Accept or reject the AI recommendation | Brand Manager or Owner (Branch Manager within the branch limit) | The creator only |
| Panel decision | Final for both sides | Final for both sides |

### **Flow**

```mermaid
flowchart TD
    A["Party taps Raise dispute, confirm dialog"] --> B["Deal status = disputed, funds frozen"]
    B --> C["Both parties notified, evidence window opens"]
    C --> D["Each party uploads evidence and statement"]
    D --> E["Evidence window closes"]
    E --> F["AI mediator reads contract snapshot, deliverables, chat and evidence"]
    F --> G["Compliance score for each party plus recommended outcome"]
    G --> H{"Confidence high and amount under limit?"}
    H -->|no| L["Human review panel"]
    H -->|yes| I["Both parties see scores and recommendation"]
    I --> J{"Both accept?"}
    J -->|yes| K["Outcome applied automatically"]
    J -->|"either rejects"| L
    L --> M["Panel decision, final"]
    M --> K
    K --> N["Funds moved, deal resolved"]
    N --> O["Both parties can leave feedback and review"]
```

### **What the AI mediator looks at**

| **Input** | **Source** |
| --- | --- |
| Signed contract snapshot | Contract tab (clauses, deliverables, acceptance criteria, deadlines) |
| Submission history and timestamps | Deliverables tab |
| Change requests and responses | Contract and Deliverables tabs |
| Chat transcript | Chat tab |
| Evidence and statements | Dispute tab |
| Audit log | Activity tab: who acted, when, in what role and on whose behal |