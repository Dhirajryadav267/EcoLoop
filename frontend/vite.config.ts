/// <reference types="vitest/config" />
import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "src") },
  },
  server: {
    // When running the API from a terminal (uvicorn on :8000), forward /api
    // to it so the browser sees one origin, exactly as on Vercel.
    proxy: { "/api": "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    restoreMocks: true,
    testTimeout: 30_000,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
