// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Tests unitarios del frontend (F10a): hooks y lógica, con Testing Library y jsdom.
// Los E2E siguen en Playwright (e2e/).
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
