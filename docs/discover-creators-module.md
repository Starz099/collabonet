# Discover Creators: Module Guide

Brand-side module. It implements the "Final Filter Specification and Page Design" and sits on top of the outreach-ownership rules from the Final Application Flow.

## 1. Purpose

The page does three jobs at once:

1. **Find** the right creator.
2. **Explain** why they fit.
3. **Route** the brand to the safe next action: Invite, Contact owner, or Wait.

## 2. Who can use it

| Capability | Owner | Brand Manager | Branch Manager | Marketing | Finance | Viewer |
|---|---|---|---|---|---|---|
| Open Discover and Media Kits | Yes | Yes | Yes | Yes | No access | Read-only |
| Use filters, compare | Yes | Yes | Yes | Yes | No | Yes |
| Saved searches | Create and share | Create and share | Create and share | Create and share | No | Open shared ones only |
| Create and share lists | Yes | Yes | Yes | Yes | No | No |
| See public rate band and rate filters | Yes | Yes | Yes | Yes | No | No (locked, with reason) |
| See exact rates shared after acceptance | Yes | Yes | Own branch deals | Own deals | No | No |
| Invite (after outreach check) | Conditional | Conditional | Conditional | Conditional | No | No |
| Contact owner, handoff, delegation | Yes | Yes | Yes | Yes | No | No |
| Export a list | Yes | Yes, logged and rate limited | No | No | No | No |

Unavailable actions are hidden. A reason is shown only where it helps (cooldown, claim held by a colleague, locked filter).

## 3. Page layout

1. **Header:** title, Saved searches menu, Lists button.
2. **Searching for:** selector of the member's open briefs and published events, or "No campaign". Marketing and Branch Managers see their own branch. Org roles see all, or the branch chosen in the branch select.
3. **Search row:** keyword box with a **Smart** toggle, and the branch select (org roles) or branch chip (branch roles).
4. **Quick filter bar:** Genre, Platform, Location, Audience size, Availability, Relationship, and **All filters (n)**. Each opens a popover. On phones the bar scrolls sideways and popovers become bottom sheets.
5. **Collection tabs:** Recommended, Available, New, Saved, Worked with. Each shows a count.
6. **Active chips:** every applied filter. Click a chip to toggle Mandatory (solid) or Preferred (outlined). A Strict/Flexible switch, Clear, and Save search sit beside them.
7. **Results header:** count, state breakdown (available, engaged or contacted, other), scope label (for example "Mumbai branch"), Hide unavailable, Sort, Grid/List.
8. **Results:** creator cards, 12 per page.
9. **Sticky bulk bar:** appears when creators are selected. Docks to the bottom on mobile.

## 4. Searching for (campaign context)

Picking a brief or event:
- Loads its requirements as visible **Preferred** chips marked "brief": genre, platforms, city, start-by date, and budget compatibility (briefs only).
- Switches the default sort to **Best fit** and turns on the fit checklist on each card.
- Presets the invite target in the invite dialog and in Review invites.

Chips can be edited or removed. Switching campaign replaces only the chips that came from the old campaign. Chips you added yourself stay.

## 5. Search and filter behaviour

**Combination.** OR inside one filter, AND across filters. The Advanced tab adds nested All of / Any of groups (two levels of nesting).

**Mandatory vs Preferred.** Mandatory removes non-matching creators. Preferred only affects ranking.

**Strict vs Flexible.**
- Strict returns only creators who meet every Mandatory filter.
- Flexible also returns creators who miss exactly one Mandatory filter (labelled "Missing: X") and creators whose data is not shared (labelled "Data not shared: X").

**Smart search.** A sentence is parsed into dashed chips for review. Nothing is applied until you press Apply. Phrases that cannot be mapped are listed as "Not understood, so not applied".

**Presets.** First visit shows industry presets (Food and beverage is highlighted for Lumen). They add Preferred chips and can be dismissed.

**Sorting.** Best fit (campaign only), Most relevant, Engagement rate, Average views, Audience size, Fastest growth, Most completed collaborations, Lowest shared rate (hidden for roles that cannot see rates), Recently active, Recently joined, Available soonest.

### Filter catalogue

Each filter has a **phase** (P1 core, P2 performance and commercial, P3 trust, P4 intelligent) and a **source** (D creator-declared, C platform-connected, V verified, E estimated, S CollaboNet system).

| Group | Filters |
|---|---|
| Quick | Genre (industry and niche tree), Platform, Location, Audience size, Availability, Relationship |
| Identity | Professional role, Content language, Verification, Representation, Operating region, Joined |
| Platforms and channels | Account status, Posting frequency |
| Audience | Audience location (20%+ share), Audience age bracket (40%+ share), Audience language, Audience authenticity (estimated) |
| Engagement | Engagement rate, Average views, YouTube watch-time retention (appears only when YouTube is selected), Consistency, Trend |
| Growth | Follower growth over 90 days, Segment |
| Content | Formats, On camera / faceless / voice-over, Capabilities |
| Experience | Collaborations completed, Brand categories, Similar products |
| Preferences | Open to, Free to start by, Does not avoid my category |
| Pricing | Starting-from rate (public band), Budget compatibility (campaign only), Commercial models, Negotiable |
| Logistics | Travel willingness, On-site or remote, Event capabilities |
| Skills | Skills and services |
| Trust | On-time delivery, Response time, Brand testimonials |
| Brand safety | Content tone, Category exclusivity |
| Relationship (internal) | Ownership, Saved, Deals, Handoff |
| Exclude | Already in a list, Already invited, Active engagement or conflict, Cooling down, Category-exclusivity conflict, Brand-safety mismatch, Insufficient verified data |

**Exposure rules.**
- `LIVE_PHASE` (in `lib/discover.js`) controls which phases show. It is currently 4.
- A filter is hidden when fewer than 30% of creators have the data. Below 80% coverage, the coverage is shown next to the filter ("71% have shared this").
- Platform-specific and campaign-specific filters appear only when their platform or campaign is selected.

## 6. Creator card

Five lines of substance:

1. **Who:** name, verified tick or quiet "Not verified" label, handle, city, "Independent" or "Has manager (Authorized by creator)".
2. **Fit:** "6 of 8 criteria met" with an expandable checklist (genre, geography, platform, format, audience, experience, availability, commercial fit). Each row is Met, Not met or Not shared. There is no single score. Without a campaign the line reads "Meets X of Y filters".
3. **Reach and engagement:** only the platforms in the filter, otherwise the creator's top two. Source and last-updated date shown.
4. **Audience:** top location and top age bracket, labelled as audience data, with source and date.
5. **Availability, rate, restrictions:** status and free-from date, public starting-from rate, and "Category restriction: X" when declared.

At the bottom: the **relationship chip** and **one action**.

| Relationship | Action shown |
|---|---|
| Available, Worked with before | Invite |
| Engaged or contacted by you | Invite (to another brief or event) |
| Engaged or contacted by a colleague | Contact owner menu: Ask owner, Request handoff, Request delegation, Notify me when free. If you hold delegation for the selected brief, Invite appears instead |
| Cooling down for the selected brief | Inline text: "Cooling down for this brief until [date]". No button |
| Cooling down for a different brief | Invite, with a warning in the invite dialog |
| Brand-wide cooldown | Inline text, no button |
| Unassigned | "In the reassignment queue" |

A card also shows a banner when your 30-minute claim has expired.

## 7. Media Kit drawer

Opens from the right so the search stays in view. Tabs: Overview, Platforms, Audience, Portfolio, Collaboration, Availability, Verification. The footer repeats the card's action.

- **Public:** bio, genres, languages, formats, public starting-from rates, category restriction.
- **Shared after acceptance:** exact rates. Shown only when the creator is engaged with your brand and your role allows it (Owner, Brand Manager, Branch Manager of that branch, or the owning Marketing member). Otherwise a lock note is shown.
- **Never shown:** email, phone, the private rate floor, dispute history. Contact preference shows only as "Via platform chat" or "Via manager".
- **Reliability:** on-time delivery, response time and testimonials, with their basis. Below 3 completed deals it reads "Not enough history".

## 8. Outreach, claims and cooldown

**Selecting claims nothing.** The sticky bar shows counts per state (for example "4 selected · 3 available · 1 cooling down") with Save to list, Compare (2 to 4 creators) and **Review invites**.

**Review invites:**
1. On open, each creator is checked on its own. Free creators get a 30-minute claim.
2. Blocked creators are listed with the reason and a Resolve action (ask, handoff, delegation, notify).
3. Choose a brief or event. Creators who declined that brief show as blocked for it. Creators who declined a different brief show a warning.
4. Send goes to the free creators only. Cancel releases every claim. Blocked creators stay selected as the "resolve" list.

**Cooldown is per brief or event.**
- A decline starts a 30-day cooldown on that brief or event only. The chip reads "Declined [brief], cooling down until [date]".
- Inviting the same creator to a different brief is allowed, with a warning.
- If the creator ticks "Not interested in this brand" when declining, the cooldown applies to every brief and event of the brand.
- The store enforces this on claim and send, not just in the UI.

## 9. Lists, saved searches and compare

- **Lists** are planning tools. Saving to a list never claims a creator. Visibility: Private, Branch, Organization.
- **Export** is available only from a list, for Owners and Brand Managers. It contains names, handles, cities and genres. It never contains contact details or rates. Brand Managers are limited to 3 exports per hour. Every export is logged.
- **Saved searches** belong to a person. They can be reopened, renamed, duplicated and deleted. **Alerts go only to the owner of the search.** The last 20 searches are kept as history.
- **Compare** shows 2 to 4 creators in one table. Each cell carries source and freshness. Rates appear only where shared and permitted. Unlike metrics are not combined.

## 10. Safeguards

| Risk | Safeguard |
|---|---|
| Duplicate outreach to one creator | One relationship owner per creator. Soft claim per creator at Review invites. Server-side checks in the store on claim and send |
| Hidden values inferred by elimination | Users filter only on fields their role may see. Rate filters use the public band only. Creators with missing data are not matched in Strict mode and show "Data not shared" in Flexible mode |
| Private rate floor | Never read by discovery, never shown, never filterable |
| Harvesting the creator base | Page depth capped at 5 pages. More than 40 searches in a minute limits results to page one, shows a warning and writes an audit entry |
| Protected attributes | No filter on a creator's age, gender, religion, caste, ethnicity, disability, health or marital status. Audience breakdowns are allowed and labelled as audience data |
| Unfair reliability signals | No dispute filter or display. Indicators need 3 or more completed deals, show their basis, and can be appealed |
| Contact leakage | Email and phone are never shown to brands |
| Misleading numbers | Every metric shows its source (Platform-connected, Creator-declared, Verified, Estimated) and last-updated date. Missing data is "Not shared", never zero. Views from different platforms are not combined |
| Cross-branch leakage | Briefs and events are branch-scoped. Chips show owner name and branch only |
| Third-party deal leakage | Category restriction shows only the category, never the third-party brand or terms |
| Silent AI inference | Smart search results are shown as chips for review before they apply |
| Abuse review | Opening a Media Kit and exporting a list are written to the audit log. The creator is not told unless they opt in |
| Over-broad export | No export-results button. Export only from a list, by permitted roles, with rate limits |
| Role overreach | Viewers are read-only. Finance has no access. Server checks deny by default |

## 11. States

| State | Behaviour |
|---|---|
| Loading | Skeleton cards. Filters stay usable |
| No match | Names the mandatory filter that removed the most creators, with "Relax this filter", "Switch to Flexible" and "Clear filters" |
| Insufficient data | "N creators match but have not shared [field]" with "Include as Data not shared" |
| Error | Retry button. Filters are kept |
| Access limited | Locked filters stay visible with the reason "This filter needs permission", never a silent absence |
| Claim expired | Banner on the card |
| First visit | Dismissible industry presets |

## 12. Responsive behaviour

- **Desktop:** three-column grid. Filters and Media Kit open as right-side panels.
- **Tablet:** two columns.
- **Mobile:** single column, quick filters scroll sideways, popovers become bottom sheets, All filters is full screen, the bulk bar docks to the bottom.

## 13. Code map

| File | Role |
|---|---|
| `apps/web/src/pages/brand/Discover.jsx` | Page, state, search wiring, bulk bar |
| `apps/web/src/lib/discover.js` | Discovery profiles, filter catalogue, search engine, fit checklist, campaign loading, smart-search parser, sorting |
| `apps/web/src/lib/outreach.js` | Relationship chip, per-brief cooldown (`cooldownBlocks`) |
| `apps/web/src/store.jsx` | Claim, bulk claim, send invites, decline (with `notInterested`), `AUDIT_NOTE` |
| `apps/web/src/lib/perms.js` | Role checks. Viewers may write audit notes only |
| `apps/web/src/components/discover/CreatorCard.jsx` | Card, fit checklist, shared action component |
| `apps/web/src/components/discover/FilterControls.jsx` | Filter editors and popover |
| `apps/web/src/components/discover/FiltersPanel.jsx` | All filters panel and Advanced builder |
| `apps/web/src/components/discover/MediaKitDrawer.jsx` | Media Kit drawer |
| `apps/web/src/components/discover/ReviewInvites.jsx` | Review invites flow |
| `apps/web/src/components/discover/CompareModal.jsx` | Compare table |
| `apps/web/src/components/discover/SavedMenus.jsx` | Saved searches, lists, save to list |
| `apps/web/src/components/discover/States.jsx` | Skeleton, no match, insufficient data, error, presets |
| `apps/web/src/components/discover/storage.js` | Local storage helper and Private/Branch/Organization visibility |
| `apps/web/src/components/InviteFlow.jsx` | Invite dialog (with cooldown warning), Resolve actions |
| `apps/web/src/pages/creator/Invites.jsx` | Creator decline dialog with "Not interested in this brand" |

## 14. Current limits

- Creator data is demo data for 7 creators, held in `lib/discover.js`. Production needs the full data model behind each filter.
- Saved searches, lists and history are stored in browser local storage. They need a backend before real use. Alert delivery is shown in the UI but not sent.
- Search rate limiting and the export limit run in the browser. Production must enforce both on the server.
- "Within X km" for location and per-platform follower ranges are not built.
- Creator-side fields for tone, excluded categories and exclusivity exist in the demo data only. The creator profile screen does not edit them yet.

## 15. Open decisions

1. Cooldown default: per brief, with opt-in brand-wide (implemented).
2. Whether creators see that a brand opened their Media Kit: off, logged only (implemented).
3. Minimum completed deals before reliability shows: 3 (implemented, `MIN_DEALS`).
4. Fit shown as "X of Y criteria" rather than a percentage (implemented).
5. Coverage threshold for hiding a filter: 30% (implemented, `MIN_COVERAGE`).
