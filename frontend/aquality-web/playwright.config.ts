import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  /* Maximum run time of each individual test (60 seconds because of the Celery tasks) */
  timeout: 60 * 1000,
  expect: {
    timeout: 10 * 1000,
  },
  /* Sequential test execution to prevent conflicts between canvases in the GIS plane of the map */
  fullyParallel: false,
  /* Fail the build on CI if you accidentally left test.only in the source code. */
  forbidOnly: !!process.env.CI,
  /* One retry for transient network delays (the phase verifications run with --retries=0) */
  retries: 1,
  /* Opt out of parallel tests on local and CI. */
  workers: 1,
  /* Reporter to use. See https://playwright.dev/docs/reporters */
  reporter: [["list"], ["html", { open: "never" }]],
  /* Shared settings for all the projects below. See https://playwright.dev/docs/api/class-testoptions. */
  use: {
    /* Base URL to use in actions like `await page.goto('/')`. */
    // E2E_BASE_URL lets the suite run against a deployment (e.g. https://localhost behind Caddy,
    // with E2E_API_URL equal to the same origin).
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3002",
    ignoreHTTPSErrors: !!process.env.E2E_BASE_URL,
    /* Collect trace when retrying a failed test. See https://playwright.dev/docs/trace-viewer */
    trace: "on-first-retry",
    /* Viewport size suited for SCADA widescreen layouts */
    viewport: { width: 1280, height: 720 },
    /* System Chromium when it does not match the version of @playwright/test */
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
