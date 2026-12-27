import { createAuthClient } from "@neon/auth";

// VITE_DEMO_MODE=true replaces Neon sign-in with the seeded persona picker, in dev and in a deployed build.
// The API must also allow demo tokens (DEMO_AUTH=true, DEMO_AUTH_SECRET set, APP_ENV not production).
export const demoMode = import.meta.env.VITE_DEMO_MODE === "true";

export const authClient = import.meta.env.VITE_NEON_AUTH_URL
  ? createAuthClient(import.meta.env.VITE_NEON_AUTH_URL)
  : null;
