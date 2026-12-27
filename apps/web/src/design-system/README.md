# Collabonet design system

An isolated Tailwind v4 / shadcn-style foundation built from the Stitch export
(`collabonet_design_system.md` and the `tailwind.config` inside each screen's
`code.html`). Nothing in the running app imports this folder yet.

## Files

| File | What it holds |
|---|---|
| `tokens.css` | Source of truth. CSS custom properties (`--ds-*`) for colour, font families, spacing, radii, motion and elevation. Loads the three variable fonts. |
| `theme.css` | Tailwind v4 `@theme` mapping, so tokens become utilities. Full type scale, `type-*` utilities, motion utilities. |
| `tokens.js` | JS references to the same CSS variables, for inline styles, charts and tests. |
| `cn.js` | shadcn-style `cn()` (clsx + tailwind-merge) taught the token names, so `text-label-md` and `text-on-primary` both survive and `p-gutter-md` overrides `p-4`. |
| `variants.js` | cva-style helpers: `buttonVariants`, `badgeVariants`, `badgeDotVariants`, `cardVariants`, `inputVariants`, `avatarVariants`, `avatarGroupVariants`. |
| `index.js` | Public exports. |

## Activate later

Add this import after Tailwind in `apps/web/src/index.css`:

```css
@import "tailwindcss";
@import "./design-system/theme.css";
```

On import, `--font-sans` switches the app body font to Instrument Sans, and
`--radius-sm`/`md`/`lg`/`xl`/`2xl` take the design's values (8/14/16/22/28px),
which changes existing `rounded-*` classes. Check the shell after enabling it.
New components should import `cn` from `design-system/cn.js` rather than
`lib/cn.js`, which doesn't know the token names.

## Usage

```jsx
import { buttonVariants, badgeVariants, cardVariants, cn } from "../design-system/index.js";

<button className={buttonVariants({ variant: "primary" })}>Approve walk-in</button>
<button className={buttonVariants({ variant: "secondary" })}>View event</button>
<button className={buttonVariants({ variant: "lime", size: "icon" })}><SendIcon /></button>
<span className={badgeVariants({ variant: "info" })}>Negotiating</span>
<span className={badgeVariants({ variant: "neutral", size: "numeric" })}>5</span>
<section className={cardVariants({ variant: "hero", padding: "md" })}>…</section>
<h1 className="type-headline-lg text-on-surface">Good day, Aman</h1>
```

## Token reference

- **Colour**: `bg-primary`, `text-on-primary`, `bg-accent-lime`, `bg-periwinkle-container`, `bg-info-container`, `bg-unread-container`, `bg-shell-canvas`, `bg-surface-container-*`, `text-on-surface-variant`, `border-card-border`. Every colour has an `on-*` pair for text on that fill.
- **shadcn aliases**: `foreground`, `primary-foreground`, `secondary-foreground`, `card`, `card-foreground`, `popover`, `popover-foreground`, `muted-foreground`, `border`, `input`, `ring`, `destructive`. `muted` and `accent` are left out because the current app already uses those names. `secondary` is the palette's olive, not shadcn grey; use the `secondary` *button variant* for the white pill.
- **Typography**: `type-display-lg`, `type-display-lg-mobile`, `type-headline-lg`, `type-headline-md`, `type-title-lg`, `type-title-md`, `type-body-md`, `type-body-sm`, `type-label-lg`, `type-label-md`, `type-label-sm`, `type-mono-sm`. A `type-*` class sets family, size, line-height, weight and tracking. `text-*` with the same names sets everything except family. Families: `font-display`, `font-body`, `font-mono` (plus Stitch aliases `font-headline`, `font-title`, `font-label`).
- **Spacing**: `gutter-xs` 4, `gutter-sm` 8, `gutter-md` 12, `gutter-lg` 16, `gutter-xl` 20, `gutter-2xl` 24, `shell-inset` 16, `panel-pad` 24 (px). Works with any spacing utility: `p-panel-pad`, `gap-gutter-md`, `mt-gutter-xl`.
- **Radius**: `rounded` 12, `rounded-sm` 8, `rounded-md` 14, `rounded-lg` 16, `rounded-xl` 22, `rounded-2xl` 28, `rounded-full`. `rounded-card` is an alias of the 12px default.
- **Elevation and motion**: `shadow-card`, `shadow-card-hover`, `duration-state-change` (120ms) with `ease-state-change`, `duration-surface-enter` (220ms) with `ease-surface-enter`.

## Rules

- Use tokens, never raw hex values.
- Lime (`accent-lime`) is a fill only, always with `text-on-accent-lime`. It is about 1.1:1 against white, so never use it for text, borders or focus rings.
- Porting Stitch markup: its colours carry a `light-` prefix (`text-light-on-background`). Drop the prefix; everything else (`p-gutter-lg`, `text-body-md`, `font-display`, `rounded-xl`) already matches.
