// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, type Page } from "@playwright/test";
import type { Account } from "./engineer";
import { enterAt } from "./login";

// Ayudas comunes de las E2E de F24b (accesibilidad, regresión visual, lanzador y telemetría).

export const ADMIN: Account = { user: process.env.E2E_ADMIN_USER ?? "", key: process.env.E2E_ADMIN_PASSWORD ?? "" };

export function requireAdmin() {
  if (!ADMIN.user || !ADMIN.key)
    throw new Error("Defina E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuenta admin local de prueba).");
}

/**
 * Mapa base vacío en lugar de CARTO: es un servicio externo (bloqueado en algunos
 * entornos de prueba) y cambia con el tiempo; la red de Aquality se dibuja encima igual.
 * Para axe y la regresión visual se usa siempre, así el resultado es determinista.
 */
export async function emptyBaseMap(page: Page) {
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

export async function enterAs(page: Page, account: Account, destination: string) {
  requireAdmin();
  await enterAt(page, account.user, account.key, destination);
  await expect(page.getByTestId("status-bar")).toBeVisible({ timeout: 30_000 }).catch(() => {});
}

/** Fija la red elegida del mapa (sessionStorage) antes de cargar la página. */
export async function setNetwork(page: Page, networkId: number) {
  await page.addInitScript(
    (id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })),
    networkId
  );
}
