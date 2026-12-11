// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { defineConfig, devices } from "@playwright/test";

// F24b · Grabación del video de demostración (no es una prueba; no corre en CI).
// Guion e instrucciones: docs/marca/video-demo/README.md
//   npx playwright test --config playwright.video.config.ts
export default defineConfig({
  testDir: "./video",
  outputDir: "./videos/salida",
  timeout: 10 * 60 * 1000,
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: {
    ...devices["Desktop Chrome"],
    baseURL: process.env.VIDEO_BASE_URL ?? "http://localhost:3002",
    ignoreHTTPSErrors: !!process.env.VIDEO_BASE_URL,
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
    colorScheme: "dark",
    video: { mode: "on", size: { width: 1920, height: 1080 } },
    headless: process.env.VIDEO_VISIBLE !== "1",
    launchOptions: {
      slowMo: Number(process.env.VIDEO_LENTITUD_MS ?? 60),
      ...(process.env.PW_CHROMIUM_PATH ? { executablePath: process.env.PW_CHROMIUM_PATH } : {}),
    },
  },
});
