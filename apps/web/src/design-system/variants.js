import { cn } from "./cn.js";

// shadcn-style variant helpers (cva-like) without adding a runtime dependency.
// Every helper takes `{ variant, size, className }` and returns a class string.
// `className` is merged last through the token-aware `cn()`, so callers can
// override any default.

// Spec components (collabonet_design_system.md) and where they live:
//   button-primary / -secondary / -primary-disabled / -icon / -icon-lime / -with-icon
//     -> buttonVariants (disabled is the native `disabled` attribute;
//        with-icon is any size, the base already sets gap and icon sizing)
//   badge-numeric / -status / -lime / -dot -> badgeVariants + badgeDotVariants
//   card-elevated / -action / -interactive -> cardVariants
//   avatar-image / -initials -> avatarVariants

const buttonBase =
  "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-full border border-transparent font-body transition-colors duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/30 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0";

const buttonVariantsByName = {
  // Black pill: "Approve walk-in", "New Brief".
  primary: "bg-primary text-on-primary hover:bg-primary/90",
  // White pill with hairline border: "View event", "Review", "Approve".
  secondary: "border-card-border bg-surface-container-lowest text-on-surface hover:bg-surface-container-low",
  // Lime fill: "Subscribe to Pro", send button. Always dark text.
  lime: "bg-accent-lime text-on-accent-lime hover:bg-accent-lime/85",
  // Periwinkle fill, used for the active nav item and soft emphasis.
  periwinkle: "bg-periwinkle-container text-on-periwinkle-container hover:bg-periwinkle-container/80",
  // Olive brand secondary from the palette, for rare positive actions.
  olive: "bg-secondary text-on-secondary hover:bg-secondary/90",
  outline: "border-outline-variant bg-transparent text-on-surface hover:bg-surface-container",
  ghost: "text-on-surface hover:bg-surface-container",
  destructive: "bg-error text-on-error hover:bg-error/90",
  link: "h-auto rounded-none border-transparent bg-transparent px-0 text-primary underline-offset-4 hover:underline",
};

const buttonSizes = {
  xs: "h-7 px-2.5 type-label-md",
  sm: "h-8 px-3 type-label-md",
  md: "h-9 px-4 type-label-lg",
  lg: "h-11 px-5 type-title-md",
  // Square/circular icon buttons: bell, +/- tile controls, send.
  "icon-sm": "size-7 p-0 [&_svg]:size-3.5",
  icon: "size-9 p-0",
  "icon-lg": "size-11 p-0 [&_svg]:size-5",
};

export function buttonVariants({ variant = "primary", size = "md", className } = {}) {
  return cn(buttonBase, buttonVariantsByName[variant], buttonSizes[size], className);
}

const badgeBase = "inline-flex items-center gap-1 rounded-full border whitespace-nowrap";

const badgeVariantsByName = {
  // "Drafting", "Pending", "2 items".
  neutral: "border-card-border bg-surface-container text-on-surface-variant",
  // "Up next · 13 Jan", "Walk-in" chips on a coloured surface.
  surface: "border-transparent bg-surface-container-lowest text-on-surface",
  primary: "border-primary bg-primary text-on-primary",
  lime: "border-secondary-container bg-secondary-container text-on-secondary-container",
  // "Scheduled".
  periwinkle: "border-tertiary-container bg-tertiary-container text-on-tertiary-container",
  // "Negotiating".
  info: "border-info-container bg-info-container text-on-info-container",
  // Unread counts, alerts.
  unread: "border-unread-container bg-unread-container text-on-unread-container",
  error: "border-error-container bg-error-container text-on-error-container",
  outline: "border-outline-variant bg-transparent text-on-surface",
};

const badgeSizes = {
  sm: "px-1.5 py-0 type-label-sm",
  md: "px-2 py-0.5 type-label-md",
  // Count pill, e.g. the "5" next to Inbox or "7" on pending actions.
  numeric: "h-5 min-w-5 justify-center px-1.5 type-mono-sm tabular-nums",
};

export function badgeVariants({ variant = "neutral", size = "md", className } = {}) {
  return cn(badgeBase, badgeVariantsByName[variant], badgeSizes[size], className);
}

// Status dot, alone or inside a badge.
const badgeDotTones = {
  neutral: "bg-outline",
  lime: "bg-accent-lime",
  info: "bg-on-info-container",
  unread: "bg-on-unread-container",
  error: "bg-error",
  primary: "bg-primary",
};

export function badgeDotVariants({ tone = "neutral", className } = {}) {
  return cn("inline-block size-2 shrink-0 rounded-full", badgeDotTones[tone], className);
}

const cardBase = "rounded-xl border border-card-border bg-card text-on-surface";

const cardVariantsByName = {
  // Default white panel: "Needs your action", "Deals in your view".
  elevated: "shadow-card",
  // Flat panel for nested or secondary blocks.
  flat: "shadow-none",
  // Highlighted action row: the lime "1 application to review" strip.
  action: "border-transparent bg-accent-lime text-on-accent-lime",
  // Periwinkle hero: "Up next" event card.
  hero: "border-transparent bg-periwinkle-container text-on-periwinkle-container",
  // Hoverable card.
  interactive:
    "shadow-card transition-[transform,box-shadow] duration-state-change ease-state-change hover:-translate-y-0.5 hover:shadow-card-hover",
};

const cardPadding = {
  none: "",
  sm: "p-gutter-md",
  md: "p-gutter-lg",
  lg: "p-panel-pad",
};

export function cardVariants({ variant = "elevated", padding = "md", className } = {}) {
  return cn(cardBase, cardVariantsByName[variant], cardPadding[padding], className);
}

const inputBase =
  "flex w-full rounded-full border bg-surface-container-lowest px-4 font-body text-on-surface outline-none transition-colors duration-state-change ease-state-change placeholder:text-on-surface-variant/70 focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-ring/15 disabled:cursor-not-allowed disabled:bg-surface-container";

const inputVariantsByName = {
  default: "border-card-border",
  error: "border-error focus-visible:border-error focus-visible:ring-error/15",
};

const inputSizes = {
  sm: "h-8 type-body-sm",
  md: "h-9 type-body-md",
  lg: "h-11 type-body-md",
};

export function inputVariants({ variant = "default", size = "md", className } = {}) {
  return cn(inputBase, inputVariantsByName[variant], inputSizes[size], className);
}

// Avatar: image (`<img>` inside) or initials ("AD" in the account footer).
const avatarBase =
  "relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full select-none [&>img]:size-full [&>img]:object-cover";

const avatarVariantsByName = {
  image: "bg-surface-container",
  initials: "border border-card-border bg-surface-container-lowest font-body font-medium text-on-surface",
  lime: "bg-accent-lime font-body font-semibold text-on-accent-lime",
  periwinkle: "bg-periwinkle-container font-body font-semibold text-on-periwinkle-container",
};

const avatarSizes = {
  xs: "size-5 text-[10px]",
  sm: "size-6 type-label-sm",
  md: "size-8 type-label-md",
  lg: "size-10 type-title-md",
};

export function avatarVariants({ variant = "image", size = "md", className } = {}) {
  return cn(avatarBase, avatarVariantsByName[variant], avatarSizes[size], className);
}

// Overlapping avatar stack, as on the "Up next" card and action rows.
export function avatarGroupVariants({ className } = {}) {
  return cn("flex items-center -space-x-2 [&>*]:ring-2 [&>*]:ring-surface-container-lowest", className);
}

export const variantConfig = {
  button: { variants: buttonVariantsByName, sizes: buttonSizes },
  badge: { variants: badgeVariantsByName, sizes: badgeSizes, dots: badgeDotTones },
  card: { variants: cardVariantsByName, padding: cardPadding },
  input: { variants: inputVariantsByName, sizes: inputSizes },
  avatar: { variants: avatarVariantsByName, sizes: avatarSizes },
};

export default {
  buttonVariants,
  badgeVariants,
  badgeDotVariants,
  cardVariants,
  inputVariants,
  avatarVariants,
  avatarGroupVariants,
  variantConfig,
};
