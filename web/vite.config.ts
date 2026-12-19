/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The Studio talks to the API through Vite's proxy, so the browser only ever sees one
// loopback origin. The API itself also refuses non-loopback binds (ADR-0010).
// MEDIAFORGE_API_URL overrides the API address when it does not run on the default port.
const api = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env
  .MEDIAFORGE_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5173, proxy: { "/api": api } },
  test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"] },
});
