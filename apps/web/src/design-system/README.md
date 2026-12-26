# Collabonet design system

An isolated Tailwind v4 / shadcn-style foundation derived from the supplied design-system ZIP. Nothing in the running app imports this folder yet.

## Files

- `tokens.css`: CSS custom properties for color, font families, spacing, shape, motion and elevation.
- `theme.css`: Tailwind v4 `@theme` mappings, the full type scale, `type-*` utilities and motion utilities.
- `tokens.js`: JavaScript references to the CSS variables for inline styles, charts and tests.
- `variants.js`: `buttonVariants`, `badgeVariants`, `cardVariants` and `inputVariants` helpers using the existing `cn()` utility.
- `index.js`: public exports for the JavaScript config.

## Activate later

Add this import after Tailwind in `apps/web/src/index.css`:

```css
@import "tailwindcss";
@import "./design-system/theme.css";
```

`theme.css` loads `tokens.css`, which loads the already-installed Red Hat Text, Instrument Sans and Red Hat Mono variable fonts.

## Usage

```jsx
import { buttonVariants } from "./design-system/variants.js";

<button className={buttonVariants({ variant: "lime", size: "lg" })}>
  Publish brief
</button>
```

Tailwind utilities follow the token names:

- Color: `bg-primary`, `text-on-primary`, `bg-accent-lime`, `bg-tertiary-container`, `border-card-border`.
- Typography: `type-display-lg`, `type-headline-md`, `type-body-md`, `type-label-sm`, `type-mono-sm`.
- Spacing: `p-panel-pad`, `p-shell-inset`, `gap-gutter-md`, `px-gutter-xl`.
- Shape: `rounded-card`, `rounded-xl`, `rounded-full`.
- Elevation and motion: `shadow-card`, `duration-state-change`, `ease-surface-enter`.

Use semantic tokens rather than raw hex values in components. Lime is a fill with `text-on-accent-lime`, not a text or border color. The existing app theme remains untouched until `theme.css` is imported.