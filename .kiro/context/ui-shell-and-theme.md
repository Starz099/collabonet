# UI shell and theme

The web app follows one design reference: a workspace shell with a sidebar,
applied to every module. Read this before changing anything in
`apps/web/src/components/` or adding a page.

There is no tab strip. A multi-tab workspace was built and then removed on
purpose (commits `bdaee66` and `081ad61` hold it if it is ever wanted again).
The app uses one `BrowserRouter` and ordinary routes.

## Theme tokens

Defined in `apps/web/src/index.css` under `@theme`. Use the token, never a hex.

| Token | Use |
|---|---|
| `bg` `#f6f6f4` | Page background |
| `card` `#ffffff` | Card and sidebar surfaces |
| `ink` / `muted` / `faint` | Text, in descending emphasis |
| `line` `#e9e7e4` | Hairline borders |
| `soft` `#f4f3f1` | Inset fills, hover states |
| `accent` `#111113` | Focus rings, links, emphasis. A neutral dark |
| `highlight` `#d6f24b` | Lime attention fill. **Fill only, always with `highlight-ink` text** |
| `hero` `#e4e4fb` | Lavender "up next" surface, with `hero-ink` text |
| `mine` `#eef7d6` | Own-message bubbles in the inbox |

The old teal accent is retired. Do not reintroduce it. `highlight` measures
about 1.1:1 against white, so it must never be a text, border or focus-ring
colour.

An isolated Tailwind v4 design-system seed now lives in
`apps/web/src/design-system/` (`tokens.css`, `theme.css`, `tokens.js`,
`cn.js`, `variants.js`, `README.md`). It captures the Stitch Collabonet palette,
Red Hat Text / Instrument Sans / Red Hat Mono type scale, spacing, radii,
motion and button/badge/card/input/avatar variants. `cn.js` is a token-aware
tailwind-merge; use it, not `lib/cn.js`, with design-system classes. It is
intentionally not imported by `index.css` or used by the running app yet;
the README lists what changes on activation (body font, `rounded-*` sizes).

## Shell

`components/Shell.jsx` renders the 240px sidebar (wordmark, workspace context
card, persona primary action, grouped nav, Pro card, account footer). Header and footer stay fixed; only the nav scrolls, with a blurred fade at the bottom while more items are below (`ScrollFade` in `Shell.jsx`). There is no RECENT section (removed 2026-12-27); `lib/recents.js` is unused, a slim
top bar (page title, branch view, notification bell) and the routed page through
`<Outlet />`. Nav comes from `navFor()` in `lib/perms.js`; items carry `group`
for the sidebar captions and `badge` for counts. `groupNav()` collapses the list
into sections.

Routes live in `App.jsx` under `RequirePersona`. The inbox is a child route of
each persona (`/brand/inbox`, `/agency/inbox`, `/creator/inbox`) so the sidebar
stays visible. `/messages` is the one standalone inbox route.

`Brandmark` uses the supplied transparent `assets/collabonet-logo.png`; `BrandGlyph` uses the symbol-only crop `assets/collabonet-mark.png`. The sidebar, landing header, sign-in mark, and favicon all use those assets.

## Pages

Use `PageLayout` (`components/PageLayout.jsx`) for a page with a right rail, or
`PageHeader` from `ui.jsx` for one without. The rail collapses with a container
query on the content area, not a viewport breakpoint, because available width
depends on the sidebar. Content is capped at 1360px by `Shell`.

Primitives in `ui.jsx`: `Button` (`primary` `accent` `highlight` `secondary`
`ghost` `danger`), `Chip` tones (adds `highlight`, `hero`), `Card` at
`rounded-2xl`, `Tile` for metric tiles, `SectionLabel` for captions.

## Still open

- The assistant composer on the brand dashboard renders disabled: no endpoint
  backs it. Wire it or remove it.
- Agency and creator dashboards use `PageHeader` and have no rail yet; only the
  brand dashboard is built to the full reference layout.
- Inbox unread badges come from `useNavBadges`, which sums `unread` over
  `GET /conversations` once a minute. A dedicated count endpoint would be cheaper.

## Discover Creators (Stitch design, 2026-12-27)

`pages/brand/Discover.jsx`: title and count chip in the shell top row via `ShellTitle`; search row (Smart, branch, Brief select labelled 'Searching for', Saved searches, Lists); inline industry presets; segment tabs plus quick filters (genre, platform, city, followers; relationship lives in All filters); List view by default in one divided card; right rail with Branch guardrails (server group counts), Shortlist focus (loads an open brief's requirements) and Recent scouting (local search history). `CreatorCard` list row keeps the `Select <name>` checkbox, styled as the bookmark button. The sidebar collapses to a 76px icon rail (`collabonet-sidebar-collapsed` in localStorage).

## Find Work layout (2026-12-27)

`pages/creator/FindWork.jsx`: search, tabs/filter bar and both side rails are pinned (sticky) while the feed scrolls; a rail only scrolls inside itself if the window is too short to show it whole. Left rail: Profile boosts, Saved searches, My pipeline. Right rail: Closing soon, Events this week. Genres is no longer a rail card: `genre` is a quick filter (`QUICK` in `features/findwork/model.js`) next to My genres, and also in All filters. The bar no longer hides on scroll. Scrollbars are hidden app-wide (`index.css`).

- Find Work: the sticky tabs/filters bar has a 24px blur-fade strip under it (FindWork.jsx) so cards scrolling beneath it blur out. Global edge blur lives in components/ScrollBlur.jsx.
- Dashboard top row (setup checklist + dark Up next card) is components/SetupNext.jsx, used by brand Home, creator Home and agency Dashboard; each persona passes its own steps and next item.

- Dashboard number tiles: components/MetricTiles.jsx takes plain tile data ({key,label,value,load,to}); a tile with load opens a list dialog. Brand (features/company/StatTiles.jsx), agency (GET /agency/dashboard + /agency/dashboard/{key}/items, queries in modules/workspace/agency.py _ITEM_QUERIES) and creator (creator invitations/applications APIs) all use it. New role = no change; new metric type = one count query plus one _ITEM_QUERIES entry.
- Calendar (pages/shared/Calendar.jsx): day cells are square. `useSquareCells` sizes them from the card width and, in month view, also from the height left in the shell scroll area, so the whole month fits at 100% zoom (grid centered, 56px floor). `chipsThatFit` limits chips per cell and the rest show as "+n more".

## Transitions (21st.dev-style)

Route change: `.page-enter` blur-rise on the shell content (`index.css`; Find Work keeps one key, inbox excluded). The active pill slides (motion `layoutId`) in the sidebar nav and `Tabs`; `Modal` springs in. `MotionConfig reducedMotion="user"` is in `main.jsx`.
Menus and popovers use `.pop-in`; dark primary buttons use `.shine`; `Toast` springs in.
Also: `.lift` cursor spotlight (listener in `main.jsx`), `.nav-item` icon tilt, `.bell` swing, `.badge-pop`, `.drawer-in`/`.fade-in` mobile menu, `.rise-in` empty states, shimmer in team `Skeleton`.
The sidebar Pro button is a conic lime orbit (`.orbit-shell` in `index.css`, periodic `.is-attracting` in `Shell.jsx`), from a user-supplied design.
The Pro button orbit runs even with reduced motion (user choice). The dev machine has Windows animation effects off, so other animations do not show there.
Rows of any `tbody` or `.divide-y` list inside `main` cascade in (`row-in` in `index.css`); reduced motion fades only.
Use `.soft-load` to fade a whole block in at once (portfolio, reviews, settings, creator profile). The user rejected one-by-one staggering there.
Tab switching: shared `Tabs`, Find Work tabs and Discover segments slide the pill (runs even with reduced motion, user choice) and fade the content below via `components/useTabSwitch.js`.
Notification bell rings and its badge pulses on hover only (user choice; runs even with reduced motion).
The sidebar footer name/avatar opens `/{persona}/account` (`features/account/MyProfile.jsx`): Profile and Settings tabs over `GET/PATCH /api/v1/users/me`.
Sidebar sign-out buttons turn red on hover/focus, with no animation (user choice).
The sidebar reload button turns blue on hover/focus, no added animation.
- Metric tiles have no corner badge (no plus or dash); do not add one back.
- The event spotlight's date/capacity card is a plain link: no hover tooltip (user choice). Hover readouts stay on the metric widgets.

- Dashboard motion pack (brand/agency/creator homes): `.dash-fx` scope at end of index.css, plus aurora blobs and pointer tilt (`data-tilt`) in DashboardView.jsx. CSS-only, not gated by reduced motion (user choice).
- Dashboard hover pack: second block at end of index.css (`.dash-fx` hover rules for widgets, spotlight, sections, buttons).

- Dashboard rule: any block/pill grid or progress bar (event tracker, segment bars, future ones) fills from the top and left. Never pin it to the bottom of a stretched card (use justify-start, not justify-between/end), even when the filled count is below the total. Dashes draw in one by one, no fade.
- Event spotlight deck (SpotlightStack in DashboardView.jsx): each card behind peeks DECK_PEEK = 8px (was 14px) above the one in front.
- Deck animation (index.css .deck-card): 21st.dev-style ease cubic-bezier(.32,.72,0,1), 700ms transform, hover lift via translate/scale props, soft shadow on back cards.
