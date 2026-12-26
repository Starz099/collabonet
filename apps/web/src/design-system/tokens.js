// JavaScript access to the CSS custom properties in tokens.css.
// Keep values in CSS so utilities, inline styles and future themes share one source.

export const colors = {
  accentLime: "var(--ds-color-accent-lime)",
  onAccentLime: "var(--ds-color-on-accent-lime)",
  periwinkleContainer: "var(--ds-color-periwinkle-container)",
  onPeriwinkleContainer: "var(--ds-color-on-periwinkle-container)",
  infoContainer: "var(--ds-color-info-container)",
  onInfoContainer: "var(--ds-color-on-info-container)",
  unreadContainer: "var(--ds-color-unread-container)",
  onUnreadContainer: "var(--ds-color-on-unread-container)",
  shellCanvas: "var(--ds-color-shell-canvas)",
  cardBorder: "var(--ds-color-card-border)",
  primary: "var(--ds-color-primary)",
  onPrimary: "var(--ds-color-on-primary)",
  primaryContainer: "var(--ds-color-primary-container)",
  onPrimaryContainer: "var(--ds-color-on-primary-container)",
  secondary: "var(--ds-color-secondary)",
  onSecondary: "var(--ds-color-on-secondary)",
  secondaryContainer: "var(--ds-color-secondary-container)",
  onSecondaryContainer: "var(--ds-color-on-secondary-container)",
  tertiary: "var(--ds-color-tertiary)",
  onTertiary: "var(--ds-color-on-tertiary)",
  tertiaryContainer: "var(--ds-color-tertiary-container)",
  onTertiaryContainer: "var(--ds-color-on-tertiary-container)",
  error: "var(--ds-color-error)",
  onError: "var(--ds-color-on-error)",
  errorContainer: "var(--ds-color-error-container)",
  onErrorContainer: "var(--ds-color-on-error-container)",
  background: "var(--ds-color-background)",
  onBackground: "var(--ds-color-on-background)",
  surface: "var(--ds-color-surface)",
  surfaceDim: "var(--ds-color-surface-dim)",
  surfaceBright: "var(--ds-color-surface-bright)",
  surfaceContainerLowest: "var(--ds-color-surface-container-lowest)",
  surfaceContainerLow: "var(--ds-color-surface-container-low)",
  surfaceContainer: "var(--ds-color-surface-container)",
  surfaceContainerHigh: "var(--ds-color-surface-container-high)",
  surfaceContainerHighest: "var(--ds-color-surface-container-highest)",
  onSurface: "var(--ds-color-on-surface)",
  surfaceVariant: "var(--ds-color-surface-variant)",
  onSurfaceVariant: "var(--ds-color-on-surface-variant)",
  outline: "var(--ds-color-outline)",
  outlineVariant: "var(--ds-color-outline-variant)",
  inverseSurface: "var(--ds-color-inverse-surface)",
  inverseOnSurface: "var(--ds-color-inverse-on-surface)",
  inversePrimary: "var(--ds-color-inverse-primary)",
  shadow: "var(--ds-color-shadow)",
  scrim: "var(--ds-color-scrim)",
};

export const fonts = {
  display: "var(--ds-font-display)",
  body: "var(--ds-font-body)",
  mono: "var(--ds-font-mono)",
};

// These names map to the `type-*` utilities in theme.css.
export const typography = {
  displayLg: "type-display-lg",
  displayLgMobile: "type-display-lg-mobile",
  headlineLg: "type-headline-lg",
  headlineMd: "type-headline-md",
  titleLg: "type-title-lg",
  titleMd: "type-title-md",
  bodyMd: "type-body-md",
  bodySm: "type-body-sm",
  labelLg: "type-label-lg",
  labelMd: "type-label-md",
  labelSm: "type-label-sm",
  monoSm: "type-mono-sm",
};

export const spacing = {
  gutterXs: "var(--ds-spacing-gutter-xs)",
  gutterSm: "var(--ds-spacing-gutter-sm)",
  gutterMd: "var(--ds-spacing-gutter-md)",
  gutterLg: "var(--ds-spacing-gutter-lg)",
  gutterXl: "var(--ds-spacing-gutter-xl)",
  gutter2xl: "var(--ds-spacing-gutter-2xl)",
  shellInset: "var(--ds-spacing-shell-inset)",
  panelPad: "var(--ds-spacing-panel-pad)",
};

export const radii = {
  sm: "var(--ds-radius-sm)",
  default: "var(--ds-radius-default)",
  md: "var(--ds-radius-md)",
  lg: "var(--ds-radius-lg)",
  xl: "var(--ds-radius-xl)",
  "2xl": "var(--ds-radius-2xl)",
  full: "var(--ds-radius-full)",
};

export const motion = {
  stateChange: {
    duration: "var(--ds-duration-state-change)",
    easing: "var(--ds-ease-state-change)",
  },
  surfaceEnter: {
    duration: "var(--ds-duration-surface-enter)",
    easing: "var(--ds-ease-surface-enter)",
  },
};

export const shadows = {
  card: "var(--ds-shadow-card)",
  cardHover: "var(--ds-shadow-card-hover)",
};

export const tokens = { colors, fonts, typography, spacing, radii, motion, shadows };
export default tokens;