// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { API } from "./support/engineer";
import { ADMIN, enterAs, emptyBaseMap } from "./support/screens";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · visual regression of the key screens (toHaveScreenshot), in the CI.
//
// Determinism: empty base map (CARTO is external), reduced motion, masked clock and dates, Cereté
// network with the TEST telemetry seeded right before (scripts.seed_test_telemetry). The references
// live next to this specification (visual.spec.ts-snapshots/) and are regenerated with `npx
// playwright test e2e/visual.spec.ts --update-snapshots` when a visual change is intentional (and
// they are reviewed in the diff of the PR).
// ─────────────────────────────────────────────────────────────────────────────

test.use({ contextOptions: { reducedMotion: "reduce" }, viewport: { width: 1440, height: 900 } });

type Network = { id: number; code: string };

async function prepare(page: Page, theme: "dark" | "light") {
  await page.addInitScript((t) => localStorage.setItem("aq-theme", t), theme);
  await emptyBaseMap(page);
}

async function chooseCerete(page: Page) {
  const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as Network[];
  const network = networks.find((r) => r.code === "cerete");
  test.skip(!network, "El backend no tiene la red de Cereté");
  await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), network!.id);
}

async function ready(page: Page) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 20_000 });
  await page.waitForTimeout(800);
}

/** What changes with the time or the data of the day (it is not a visual regression). */
const variable = (page: Page) => [
  page.getByTestId("reloj"),
  page.locator("time"),
  page.locator("[data-variable-visual]"),
  // The timeline of the map opens at the current time
  page.getByRole("region", { name: "Línea de tiempo" }).or(page.locator('[aria-label="Línea de tiempo"]')),
];

const OPTIONS = { maxDiffPixelRatio: 0.02, animations: "disabled" as const };

/** Waits for the map (MapLibre) to finish loading its style and its tiles. */
async function mapReady(page: Page) {
  await page.waitForFunction(() => {
    const m = (window as unknown as { __aqMap?: { isMoving: () => boolean; areTilesLoaded: () => boolean } }).__aqMap;
    return !!m && !m.isMoving() && m.areTilesLoaded();
  }, undefined, { timeout: 30_000 });
  await page.waitForTimeout(1500);
}

// Fixed state of the shift board: the look is compared here; modules.spec.ts tests the real data.
const ATTENTION = {
  network_id: null,
  items: [
    { module: "map", level: "alarm", count: 2, message: "2 alertas sin atender", details: [
      { title: "Presión baja · nodo J-12", note: "3,3 mca. Por debajo de 15,0 mca", network: "Cereté", since: null },
      { title: "Presión alta · nodo J-20", note: "52,6 mca. Por encima de 50,0 mca", network: "Cereté", since: null },
    ] },
    { module: "telemetry", level: "warning", count: 1, message: "1 sensor sin conexión", details: [{ title: "Presión · nodo J-3", note: "Sin lecturas recientes", network: "Cereté", since: null }] },
    { module: "remote-control", level: "notice", count: 1, message: "1 orden por decidir", details: [] },
    { module: "quality", level: "no_data", count: null, message: "Sin datos de cloro residual", details: [] },
  ],
  unavailable: [],
};

for (const theme of ["dark", "light"] as const) {
  test.describe(`regresión visual · ${theme === "dark" ? "oscuro" : "claro"}`, () => {
    test("login", async ({ page }) => {
      await prepare(page, theme);
      await page.goto("/login");
      await ready(page);
      await expect(page).toHaveScreenshot(`login-${theme}.png`, OPTIONS);
    });

    test("telemetría, lanzador abierto, mapa y cierre", async ({ page }) => {
      test.setTimeout(180_000);
      await prepare(page, theme);
      await page.route("**/api/v1/modules/attention*", (r) => r.fulfill({ json: ATTENTION }));
      await enterAs(page, ADMIN, "/overview");
      await chooseCerete(page);

      await page.goto("/telemetry");
      await ready(page);
      await expect(page).toHaveScreenshot(`telemetria-${theme}.png`, { ...OPTIONS, mask: variable(page) });

      await page.keyboard.press("Control+k");
      await expect(page.getByRole("menu", { name: "Módulos" })).toBeVisible();
      await page.waitForTimeout(300);
      await expect(page.getByTestId("attention-panel").getByRole("listitem")).toHaveCount(ATTENTION.items.length);
      // The first card is captured unfolded: both states are compared at once
      await page.getByRole("button", { name: /2 alertas sin atender/ }).click();
      await expect(page).toHaveScreenshot(`lanzador-${theme}.png`, {
        ...OPTIONS,
        // Only what is seen: the variable parts of the screen behind would cover cards of the board
        mask: [page.getByTestId("reloj"), page.getByTestId("shift-heading")],
      });
      await page.keyboard.press("Escape");

      await page.goto("/map");
      await ready(page);
      await mapReady(page);
      await expect(page).toHaveScreenshot(`mapa-${theme}.png`, { ...OPTIONS, mask: variable(page) });

      // Reports also shows the map on the right: its tiles are awaited all the same
      await page.goto("/reports");
      await ready(page);
      await mapReady(page);
      await expect(page).toHaveScreenshot(`reportes-${theme}.png`, {
        ...OPTIONS,
        mask: variable(page),
        // The list depends on how many reports the database has: fixed height and hidden content
        stylePath: path.join(__dirname, "support", "visual.css"),

      });
    });
  });
}
