// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, type Page } from "@playwright/test";
import type { Cuenta } from "./ingeniero";

// Ayudas comunes de las E2E de F24b (accesibilidad, regresión visual, lanzador y telemetría).

export const ADMIN: Cuenta = { usuario: process.env.E2E_ADMIN_USER ?? "", clave: process.env.E2E_ADMIN_PASSWORD ?? "" };

export function exigirAdmin() {
  if (!ADMIN.usuario || !ADMIN.clave)
    throw new Error("Defina E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuenta admin local de prueba).");
}

/**
 * Mapa base vacío en lugar de CARTO: es un servicio externo (bloqueado en algunos
 * entornos de prueba) y cambia con el tiempo; la red de Aquality se dibuja encima igual.
 * Para axe y la regresión visual se usa siempre, así el resultado es determinista.
 */
export async function mapaBaseVacio(page: Page) {
  await page.route("https://basemaps.cartocdn.com/**", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        version: 8,
        sources: {},
        layers: [{ id: "fondo", type: "background", paint: { "background-color": "#141618" } }],
      }),
    })
  );
}

export async function entrarComo(page: Page, cuenta: Cuenta, destino: string) {
  exigirAdmin();
  await page.goto(destino);
  await page.waitForSelector("#login-usuario", { timeout: 30_000 });
  await page.fill("#login-usuario", cuenta.usuario);
  await page.fill("#login-contrasena", cuenta.clave);
  await page.click('button[type="submit"]');
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
  await expect(page.getByTestId("status-bar")).toBeVisible({ timeout: 30_000 }).catch(() => {});
}

/** Fija la red elegida del mapa (sessionStorage) antes de cargar la página. */
export async function fijarRed(page: Page, redId: number) {
  await page.addInitScript(
    (id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })),
    redId
  );
}
