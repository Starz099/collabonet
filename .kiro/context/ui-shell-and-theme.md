# UI shell and theme

The web app follows one design reference: a workspace shell with a tabbed
content area, applied to every module. Read this before changing anything in
`apps/web/src/components/` or adding a page.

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

The teal `#0f6b5c` that `accent` used to hold is retired. Do not reintroduce it.
`highlight` measures about 1.1:1 against white, so it must never be a text,
border or focus-ring colour.

## Shell

`components/Shell.jsx` renders the 240px sidebar (wordmark, workspace context
card, persona primary action, grouped nav, RECENT trail, account footer) and the
tab strip. Nav comes from `navFor()` in `lib/perms.js`; items carry `group` for
the sidebar captions and `badge` for counts. `groupNav()` collapses the list into
sections.

Workspace-level controls (branch view, notification bell) are published through
`components/ShellSlots.jsx` and rendered by whichever header a page uses, so they
appear on the page header row rather than in the chrome.

## Tabs

The content area is a real multi-tab workspace. See
`components/tabs/TabsContext.jsx`, `TabHost.jsx`, `TabStrip.jsx` and the pure
transformations in `tabsModel.js`.

- Each tab owns a `MemoryRouter`, so back and home in the strip act on that
  tab's history. The browser's own back button is not used for in-tab
  navigation, and the address bar is kept in sync with `replace`.
- Tabs stay mounted inside `<Activity mode="hidden">` (React 19.3 ships
  `Activity` as a stable export). Hidden tabs keep DOM, scroll and state while
  their effects unmount, so a hidden inbox stops polling and resumes on return.
- **The `+` control saves the current view.** It hands the new tab the source
  tab's `treeKey` so React *moves* the mounted tree instead of rebuilding it:
  filters, sub-tab selection and half-filled forms survive. The source tab takes
  a fresh `treeKey` and remounts at its dashboard. Focus follows the saved view.
  Flip that last behaviour by changing what `saveActiveAsTab` passes to
  `setActiveId`.
- Limit is 8 tabs. The first tab is pinned and cannot be closed.
- Persistence is routes only. A reload reopens the same tabs at the same paths;
  live component state cannot survive it. A page that needs more should use
  `useTabTitle` plus its own storage.
- Pages name their own tab with `useTabTitle(title, icon)`; otherwise the title
  is the longest matching nav entry.

Routes live in `routes/PersonaRoutes.jsx` with absolute paths, because a tab's
router is seeded with a full application path. `App.jsx` matches `/brand/*`,
`/agency/*` and `/creator/*` so the shell stays mounted across in-tab
navigation. The inbox is inside the persona shell now, not a top-level route.

Run the tab tests with:

    node --test apps/web/src/components/tabs/tabsModel.test.mjs

## Pages

Use `PageLayout` (`components/PageLayout.jsx`) for a page with a right rail, or
`PageHeader` from `ui.jsx` for one without. Both render the shell utilities.
The rail collapses with a container query on the content area, not a viewport
breakpoint, because available width depends on the sidebar. Content is capped at
1360px by the tab frame, which is the only width authority.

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
- `RECENT` records module-level visits. Entity titles need pages to call
  `useTabTitle`.
