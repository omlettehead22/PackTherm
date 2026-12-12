/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API server (packtherm serve) serves the built app at /, so every API
// call is same-origin. In development, `npm run dev` proxies the API paths to
// a local server on port 8000.
const API = ["/health", "/limits", "/schema", "/template", "/cells", "/studies", "/docs", "/openapi.json"];

export default defineConfig({
  plugins: [react()],
  // The in-browser engine's workers are ES modules (they import Pyodide).
  worker: { format: "es" },
  build: {
    outDir: "../src/packtherm/web_static",
    emptyOutDir: true,
    // three.js (v0.10, the 3D module view) is one chunk of about 580 kB (143 kB gzipped), loaded only when a pick's
    // 3D view is shown; the page's own chunk stays about 340 kB.
    chunkSizeWarningLimit: 650,
  },
  server: {
    proxy: Object.fromEntries(API.map((p) => [p, "http://127.0.0.1:8000"])),
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test-setup.ts"],
  },
});
