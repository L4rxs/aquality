// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Frontend unit tests (F10a): hooks and logic, with Testing Library and jsdom. The E2E stay in
// Playwright (e2e/).
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  esbuild: { jsx: "automatic" },
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./vitest.setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    coverage: { provider: "v8", include: ["src/hooks/**", "src/lib/**"], reporter: ["text-summary"] },
  },
});
