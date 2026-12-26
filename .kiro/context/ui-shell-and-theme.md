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
`variants.js`). It captures the supplied Collabonet reference palette,
Red Hat Text / Instrument Sans / Red Hat Mono type scale, spacing, radii,
motion and component variants. It is intentionally not imported by `index.css`
or used by the running app yet.

## Shell

`components/Shell.jsx` renders the 240px sidebar (wordmark, workspace context
card, persona primary action, grouped nav, RECENT trail, account footer), a slim
top bar (page title, branch view, notification bell) and the routed page through
`<Outlet />`. Nav comes from `navFor()` in `lib/perms.js`; items carry `group`
for the sidebar captions and `badge` for counts. `groupNav()` collapses the list
into sections.

Routes live in `App.jsx` under `RequirePersona`. The inbox is a child route of
each persona (`/brand/inbox`, `/agency/inbox`, `/creator/inbox`) so the sidebar
stays visible. `/messages` is the one standalone inbox route.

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
- `RECENT` records module-level visits only, not individual records.
