import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
// Read VITE_* values from the repo-root .env (one env file for the whole monorepo)
export default defineConfig({
  plugins: [react(), tailwindcss()],
  envDir: "../..",
});
