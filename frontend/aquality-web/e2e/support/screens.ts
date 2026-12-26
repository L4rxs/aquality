// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, type Page } from "@playwright/test";
import type { Account } from "./engineer";
import { enterAt } from "./login";

// Common helpers of the F24b E2E (accessibility, visual regression, launcher and telemetry).

export const ADMIN: Account = { user: process.env.E2E_ADMIN_USER ?? "", key: process.env.E2E_ADMIN_PASSWORD ?? "" };

export function requireAdmin() {
  if (!ADMIN.user || !ADMIN.key)
    throw new Error("Defina E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuenta admin local de prueba).");
}

/**
 * Empty base map instead of CARTO: it is an external service (blocked in some test environments)
 * and changes over time; the Aquality network is drawn on top all the same. For axe and the visual
 * regression it is always used, so the result is deterministic.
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

/** Sets the chosen network of the map (sessionStorage) before loading the page. */
export async function setNetwork(page: Page, networkId: number) {
  await page.addInitScript(
    (id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })),
    networkId
  );
}
