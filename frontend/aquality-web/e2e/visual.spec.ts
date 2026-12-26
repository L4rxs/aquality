// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { API } from "./support/engineer";
import { ADMIN, enterAs, emptyBaseMap } from "./support/screens";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · regresión visual de las pantallas clave (toHaveScreenshot), en el CI.
//
// Determinismo: mapa base vacío (CARTO es externo), movimiento reducido, reloj y
// fechas enmascarados, red de Cereté con la telemetría de PRUEBA sembrada justo
// antes (scripts.sembrar_telemetria_prueba). Las referencias viven junto a esta
// especificación (visual.spec.ts-snapshots/) y se regeneran con
// `npx playwright test e2e/visual.spec.ts --update-snapshots` cuando un cambio
// visual es intencional (y se revisan en el diff del PR).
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

/** Lo que cambia con la hora o los datos del día (no es regresión visual). */
const variable = (page: Page) => [
  page.getByTestId("reloj"),
  page.locator("time"),
  page.locator("[data-variable-visual]"),
  // La línea de tiempo del mapa abre en la hora actual
  page.getByRole("region", { name: "Línea de tiempo" }).or(page.locator('[aria-label="Línea de tiempo"]')),
];

const OPTIONS = { maxDiffPixelRatio: 0.02, animations: "disabled" as const };

/** Espera a que el mapa (MapLibre) termine de cargar su estilo y sus teselas. */
async function mapReady(page: Page) {
  await page.waitForFunction(() => {
    const m = (window as unknown as { __aqMap?: { isMoving: () => boolean; areTilesLoaded: () => boolean } }).__aqMap;
    return !!m && !m.isMoving() && m.areTilesLoaded();
  }, undefined, { timeout: 30_000 });
  await page.waitForTimeout(1500);
}

// Estado fijo del tablero de turno: aquí se compara el aspecto; los datos reales los prueba modules.spec.ts.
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
      // La primera tarjeta se captura desplegada: se comparan los dos estados a la vez
      await page.getByRole("button", { name: /2 alertas sin atender/ }).click();
      await expect(page).toHaveScreenshot(`lanzador-${theme}.png`, {
        ...OPTIONS,
        // Solo lo que se ve: lo variable de la pantalla de atrás taparía fichas del tablero
        mask: [page.getByTestId("reloj"), page.getByTestId("shift-heading")],
      });
      await page.keyboard.press("Escape");

      await page.goto("/map");
      await ready(page);
      await mapReady(page);
      await expect(page).toHaveScreenshot(`mapa-${theme}.png`, { ...OPTIONS, mask: variable(page) });

      // Reportes también muestra el mapa a la derecha: se espera igual a sus teselas
      await page.goto("/reports");
      await ready(page);
      await mapReady(page);
      await expect(page).toHaveScreenshot(`reportes-${theme}.png`, {
        ...OPTIONS,
        mask: variable(page),
        // La lista depende de cuántos reportes tenga la base: alto fijo y contenido oculto
        stylePath: path.join(__dirname, "apoyo", "visual.css"),

      });
    });
  });
}
