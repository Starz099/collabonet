import { createAuthClient } from "@neon/auth";

export const demoMode = import.meta.env.DEV && import.meta.env.VITE_DEMO_MODE === "true";

export const authClient = import.meta.env.VITE_NEON_AUTH_URL
  ? createAuthClient(import.meta.env.VITE_NEON_AUTH_URL)
  : null;
