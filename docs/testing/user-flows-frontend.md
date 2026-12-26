# Frontend user flows (manual test script)

Scope: brand, creator, agency. AI and payment features are excluded (known not working). Log in with the demo accounts on the landing/login page (`features/account/demo-session.js`).

## Common to all roles
1. **Demo login**: pick a demo account for the role, land on that role's dashboard. Wrong/expired session returns to login.
2. **Notifications**: bell in the header shows unread count; open, click an item (marks read and navigates), "Mark all read" clears the count.
3. **Inbox / chat** (`/<role>/inbox`): list threads, search threads and within a thread, open a thread, send text, attach a file (wait for scan), download an attachment, add a participant (ThreadTools), react/reply where offered.
4. **Connections / network**: view connections, open the directory with filters, send/accept a request.
5. **Account / settings**: view profile, edit fields, save, reload to confirm persistence; onboarding page for new accounts.
6. **Deal room** (`/<role>/deals/:id`): open a deal, read the timeline, view contract versions and PDF, request changes / accept / sign, submit or review deliverables, request/decide extensions, view activity. (Funding/release/payout steps excluded.)

## Brand
1. Dashboard: tiles load real counts.
2. Discover creators (`/brand/discover`): type a query, apply filters, open a creator kit, save/shortlist, confirm history chips update.
3. Briefs: create a brief, edit, publish, view applicants, change applicant status, attach a file.
4. Events and calendar: create an event, edit, see it on calendar.
5. Roster: add a creator, open them, remove.
6. Team: add an employee (username shown, copy button), build a custom role, assign it, branch selection.
7. Approvals and disputes: open a dispute, add evidence, respond.
8. Settings and audit log: view org settings, filter audit entries.

## Creator
1. Dashboard and Activity: feed loads, items link to the right deal.
2. Find Work (`/creator/find-work`): search, filters, save a search, alerts, recent searches, open a brief, apply with a template, undo toast.
3. Network directory: search with filters, connect.
4. Team (managers): invite a manager, pick a role from the catalog, set overrides, revoke; accept an invite via the invite link.
5. Calendar, Inbox, Earnings page (read-only listing only).
6. Profile: edit, upload media, preview public profile.

## Agency
1. Dashboard and branches.
2. Find creators / talent list: open talent, add to a campaign.
3. Campaigns and opportunities: list, open, apply, per-brand inbox (`/agency/inbox/:id`).
4. Portfolio and team: add employee, roles.
5. Account onboarding (`/account/onboard`).

---

# Audit result (apps/web/src)

Greps run: empty handlers, `TODO`, "coming soon", `alert(`, `console.log`, `href="#"`, `setTimeout`, mock/fake/dummy, swallowed `catch`. Frontend API paths were cross-checked against `apps/api/modules/**`.

| Location | Issue | Status |
|---|---|---|
| `components/ui.jsx:118` `Biometric` | Simulated scan with `setTimeout`. Used only by payment/payout/dispute step-up flows. | Skipped (payment-related) |
| `components/inbox/Voice.jsx:31` | `a.play().catch(() => {})`, autoplay rejection is harmless | Skipped (intentional) |
| `pages/creator/FindWork.jsx:254-278`, `pages/creator/Earnings.jsx:18`, `features/inbox-live/ThreadTools.jsx:15`, `features/team/RoleBuilder.jsx:32-33` | Best-effort loads swallow errors and fall back to empty state | Skipped (non-critical, UI stays usable; changing would alter UX) |
| `src/components/magicui/dot-pattern.jsx` | Unreferenced component | Deleted |
| `src/features/creators/LiveCreators.jsx` | Unreferenced component | Deleted |
| `src/testUsers.js` | Unreferenced (no import in src or tests) | Deleted |

No found instances of: no-op `onClick`, `href="#"`, `alert`-only handlers, `console.log`, "coming soon" text, or frontend calls to non-existent backend routes. Spot-checked routes (activity, network directory, creator roles, extensions, contract PDF/change-requests, disputes, earnings, invoices) all exist in the backend.

Needs backend: none identified.

Limitations: the endpoint cross-check was a pattern-based comparison (the backend composes router prefixes and sub-paths), not a full route-table diff, and no browser run was done. Treat the flows above as the manual check for anything that static analysis cannot confirm.
