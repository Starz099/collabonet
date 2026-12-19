import { createAuthClient } from "@neon/auth";

// Neon Managed Better Auth. The URL is public; Neon hosts the auth server.
export const authClient = import.meta.env.VITE_NEON_AUTH_URL ? createAuthClient(import.meta.env.VITE_NEON_AUTH_URL) : null;
