import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  /* Tiempo máximo de ejecución para cada test individual (60 segundos por las tareas de Celery) */
  timeout: 60 * 1000,
  expect: {
    timeout: 10 * 1000,
  },
  /* Ejecución de tests secuencial para prevenir conflictos de canvases en el plano GIS del mapa */
  fullyParallel: false,
  /* Fail the build on CI if you accidentally left test.only in the source code. */
  forbidOnly: !!process.env.CI,
  /* Un reintento ante demoras transitorias de red (en las verificaciones de fase se corre con --retries=0) */
  retries: 1,
  /* Opt out of parallel tests on local and CI. */
  workers: 1,
  /* Reporter to use. See https://playwright.dev/docs/reporters */
  reporter: [["list"], ["html", { open: "never" }]],
  /* Shared settings for all the projects below. See https://playwright.dev/docs/api/class-testoptions. */
  use: {
    /* Base URL to use in actions like `await page.goto('/')`. */
    // E2E_BASE_URL permite correr contra un despliegue (p. ej. https://localhost
    // detrás de Caddy, con E2E_API_URL igual al mismo origen).
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3002",
    ignoreHTTPSErrors: !!process.env.E2E_BASE_URL,
    /* Collect trace when retrying a failed test. See https://playwright.dev/docs/trace-viewer */
    trace: "on-first-retry",
    /* Viewport size suited for SCADA widescreen layouts */
    viewport: { width: 1280, height: 720 },
    /* Chromium del sistema cuando no coincide con la versión de @playwright/test */
    ...(process.env.PW_CHROMIUM_PATH
      ? { launchOptions: { executablePath: process.env.PW_CHROMIUM_PATH } }
      : {}),
  },

  /* Configure projects for major browsers */
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
});
