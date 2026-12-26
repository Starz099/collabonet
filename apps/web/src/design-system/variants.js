import { clsx } from "clsx";

// shadcn-style variant helpers without adding a runtime dependency.
// Use clsx rather than tailwind-merge here: this Tailwind v4 setup does not yet
// know the custom type/color utilities, so twMerge can incorrectly drop them.
const cx = (...inputs) => clsx(inputs);

const buttonBase = "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-md border border-transparent font-body transition-colors duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/30 focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50";

const buttonVariantsByName = {
  primary: "bg-primary text-on-primary hover:bg-primary/90",
  secondary: "bg-secondary text-on-secondary hover:bg-secondary/90",
  lime: "bg-accent-lime text-on-accent-lime hover:bg-accent-lime/85",
  outline: "border-card-border bg-surface text-on-surface hover:bg-surface-container",
  ghost: "text-on-surface hover:bg-surface-container",
  destructive: "bg-error text-on-error hover:bg-error/90",
  link: "h-auto border-transparent bg-transparent px-0 text-primary underline-offset-4 hover:underline",
};

const buttonSizes = {
  xs: "h-7 rounded-sm px-2.5 text-label-md",
  sm: "h-8 rounded-sm px-3 text-label-md",
  md: "h-9 px-4 text-label-lg",
  lg: "h-11 px-5 text-title-md",
  icon: "size-9 p-0",
  "icon-sm": "size-8 rounded-sm p-0",
};

export function buttonVariants({ variant = "primary", size = "md", className } = {}) {
  return cx(buttonBase, buttonVariantsByName[variant], buttonSizes[size], className);
}

const badgeBase = "inline-flex items-center gap-1 rounded-full border font-body whitespace-nowrap";

const badgeVariantsByName = {
  neutral: "border-card-border bg-surface-container text-on-surface-variant",
  primary: "border-primary bg-primary text-on-primary",
  lime: "border-secondary-container bg-secondary-container text-on-secondary-container",
  periwinkle: "border-tertiary-container bg-tertiary-container text-on-tertiary-container",
  info: "border-info-container bg-info-container text-on-info-container",
  unread: "border-unread-container bg-unread-container text-on-unread-container",
  outline: "border-outline bg-transparent text-on-surface",
};

const badgeSizes = {
  sm: "px-1.5 py-0 text-label-sm",
  md: "px-2 py-0.5 text-label-md",
};

export function badgeVariants({ variant = "neutral", size = "md", className } = {}) {
  return cx(badgeBase, badgeVariantsByName[variant], badgeSizes[size], className);
}

const cardBase = "rounded-lg border border-card-border bg-card text-on-surface";

const cardVariantsByName = {
  elevated: "border-transparent shadow-card",
  action: "bg-surface",
  interactive: "shadow-card transition-[transform,box-shadow] duration-state-change ease-state-change hover:-translate-y-0.5 hover:shadow-card-hover",
};

export function cardVariants({ variant = "elevated", className } = {}) {
  return cx(cardBase, cardVariantsByName[variant], className);
}

const inputBase = "flex w-full rounded-md border bg-surface-container-lowest px-3 font-body text-on-surface outline-none transition-colors duration-state-change placeholder:text-on-surface-variant/70 focus-visible:border-primary focus-visible:ring-2 focus-visible:ring-ring/15 disabled:cursor-not-allowed disabled:bg-surface-container";

const inputVariantsByName = {
  default: "border-card-border",
  error: "border-error focus-visible:border-error focus-visible:ring-error/15",
};

const inputSizes = {
  sm: "h-8 text-body-sm",
  md: "h-9 text-body-md",
  lg: "h-11 text-body-md",
};

export function inputVariants({ variant = "default", size = "md", className } = {}) {
  return cx(inputBase, inputVariantsByName[variant], inputSizes[size], className);
}

export const variantConfig = {
  button: buttonVariantsByName,
  badge: badgeVariantsByName,
  card: cardVariantsByName,
  input: inputVariantsByName,
};

export default {
  buttonVariants,
  badgeVariants,
  cardVariants,
  inputVariants,
  variantConfig,
};