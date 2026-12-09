import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Read VITE_* values from the repo-root .env (one env file for the whole monorepo)
export default defineConfig({
  plugins: [react()],
  envDir: "../..",
});
