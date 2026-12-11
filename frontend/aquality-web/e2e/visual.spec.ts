// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { API } from "./apoyo/ingeniero";
import { ADMIN, entrarComo, mapaBaseVacio } from "./apoyo/pantallas";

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

type Red = { id: number; codigo: string };

async function preparar(page: Page, tema: "dark" | "light") {
  await page.addInitScript((t) => localStorage.setItem("aq-theme", t), tema);
  await mapaBaseVacio(page);
}

async function elegirCerete(page: Page) {
  const redes = (await (await page.request.get(`${API}/api/v1/redes/`)).json()) as Red[];
  const red = redes.find((r) => r.codigo === "cerete");
  test.skip(!red, "El backend no tiene la red de Cereté");
  await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), red!.id);
}

async function listo(page: Page) {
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

const OPCIONES = { maxDiffPixelRatio: 0.02, animations: "disabled" as const };

/** Espera a que el mapa (MapLibre) termine de cargar su estilo y sus teselas. */
async function mapaListo(page: Page) {
  await page.waitForFunction(() => {
    const m = (window as unknown as { __aqMapa?: { loaded: () => boolean; areTilesLoaded: () => boolean } }).__aqMapa;
    return !!m && m.loaded() && m.areTilesLoaded();
  }, undefined, { timeout: 30_000 });
  await page.waitForTimeout(1500);
}

for (const tema of ["dark", "light"] as const) {
  test.describe(`regresión visual · ${tema === "dark" ? "oscuro" : "claro"}`, () => {
    test("login", async ({ page }) => {
      await preparar(page, tema);
      await page.goto("/login");
      await listo(page);
      await expect(page).toHaveScreenshot(`login-${tema}.png`, OPCIONES);
    });

    test("telemetría, lanzador abierto, mapa y cierre", async ({ page }) => {
      test.setTimeout(180_000);
      await preparar(page, tema);
      await entrarComo(page, ADMIN, "/overview");
      await elegirCerete(page);

      await page.goto("/telemetria");
      await listo(page);
      await expect(page).toHaveScreenshot(`telemetria-${tema}.png`, { ...OPCIONES, mask: variable(page) });

      await page.keyboard.press("Control+k");
      await expect(page.getByRole("menu", { name: "Módulos" })).toBeVisible();
      await page.waitForTimeout(300);
      // Solo la barra y el lanzador (debajo queda la pantalla atenuada, que ya se comparó)
      const caja = (await page.getByRole("menu", { name: "Módulos" }).boundingBox())!;
      await expect(page).toHaveScreenshot(`lanzador-${tema}.png`, {
        ...OPCIONES,
        clip: { x: 0, y: 0, width: 1440, height: Math.ceil(caja.y + caja.height) },
      });
      await page.keyboard.press("Escape");

      await page.goto("/mapa");
      await listo(page);
      await mapaListo(page);
      await expect(page).toHaveScreenshot(`mapa-${tema}.png`, { ...OPCIONES, mask: variable(page) });

      // Reportes también muestra el mapa a la derecha: se espera igual a sus teselas
      await page.goto("/reportes");
      await listo(page);
      await mapaListo(page);
      await expect(page).toHaveScreenshot(`reportes-${tema}.png`, {
        ...OPCIONES,
        mask: variable(page),
        // La lista depende de cuántos reportes tenga la base: alto fijo y contenido oculto
        stylePath: path.join(__dirname, "apoyo", "visual.css"),

      });
    });
  });
}
