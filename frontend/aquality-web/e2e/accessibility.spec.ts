// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { API } from "./support/engineer";
import { mapaBaseVacio, entrarComo, ADMIN } from "./support/screens";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · axe-core sin violaciones WCAG 2.2 AA en TODAS las pantallas, en tema
// oscuro y claro, y con el lanzador de módulos abierto.
//
// Se inyecta axe-core (dependencia del proyecto) en la página real contra el
// backend real. El mapa base de CARTO se reemplaza por un estilo vacío: es un
// servicio externo (aquí bloqueado) y su contraste no depende de Aquality.
// Cuenta LOCAL de prueba: E2E_ADMIN_USER / E2E_ADMIN_PASSWORD (ve todas las pantallas).
// ─────────────────────────────────────────────────────────────────────────────

const AXE = path.join(__dirname, "..", "node_modules", "axe-core", "axe.min.js");
const NORMAS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** Todas las pantallas con sesión (las del lanzador, el centro de operaciones y las de alta). */
export const PANTALLAS = [
  "/overview", "/map", "/telemetry", "/stumpy", "/nhits", "/scenarios", "/watermain", "/contingency", "/remote-control",
  "/visits", "/field", "/calibrations", "/audits", "/water-balance", "/quality", "/reports",
  "/signatures", "/users", "/access-logs", "/add-network",
];

type Violacion = { id: string; impact: string | null; help: string; nodes: Array<{ target: string[] }> };

async function revisar(page: Page, alcance?: string): Promise<string[]> {
  await page.addScriptTag({ path: AXE });
  const violaciones = await page.evaluate(
    async ([normas, sel]) => {
      // @ts-expect-error axe lo inyecta la etiqueta de arriba
      const r = await window.axe.run(sel ? document.querySelector(sel) : document, { runOnly: normas });
      return r.violations as Violacion[];
    },
    [NORMAS, alcance ?? null] as const,
  );
  return violaciones.map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.slice(0, 4).map((n) => n.target.join(" ")).join(" | ")}`);
}

/** Espera a que la pantalla termine de cargar (sin esqueletos ni carga del mapa a la vista). */
async function esperarCarga(page: Page) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 20_000 }).catch(() => {});
  await page.waitForTimeout(600);
}

for (const tema of ["dark", "light"] as const) {
  test.describe(`axe AA · tema ${tema === "dark" ? "oscuro" : "claro"}`, () => {
    test.use({ contextOptions: { reducedMotion: "reduce" } });

    test.beforeEach(async ({ page }) => {
      await page.addInitScript((t) => localStorage.setItem("aq-theme", t), tema);
      await mapaBaseVacio(page);
    });

    test("login", async ({ page }) => {
      await page.goto("/login");
      await esperarCarga(page);
      expect(await revisar(page)).toEqual([]);
    });

    test("todas las pantallas con sesión y el lanzador abierto", async ({ page }) => {
      test.setTimeout(300_000);
      await entrarComo(page, ADMIN, "/overview");
      const red = (await (await page.request.get(`${API}/api/v1/redes/`)).json())[0]?.id;
      if (red) await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), red);
      const fallos: string[] = [];
      for (const ruta of PANTALLAS) {
        await page.goto(ruta);
        await esperarCarga(page);
        for (const v of await revisar(page)) fallos.push(`${ruta}: ${v}`);
      }
      // El lanzador abierto (Ctrl+K) sobre una pantalla
      await page.goto("/telemetry");
      await esperarCarga(page);
      await page.keyboard.press("Control+k");
      await expect(page.getByRole("menu", { name: "Módulos" })).toBeVisible();
      await page.getByTestId("attention-panel").getByRole("button").first().click();
      for (const v of await revisar(page)) fallos.push(`lanzador abierto: ${v}`);
      expect(fallos, fallos.join("\n")).toEqual([]);
    });
  });
}
