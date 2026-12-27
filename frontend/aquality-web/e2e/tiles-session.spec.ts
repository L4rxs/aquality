// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Page } from "@playwright/test";
import { API } from "./support/engineer";
import { enterAt, fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// E0b · the map tiles are served by the API with the session of whoever is looking at the map, and
// the browser never shows stored tiles to the next person who uses the same computer.
//
// The case of another organization (403, never a 304) is in tests/test_e0b_tiles.py: the second
// organization is created there directly in the database.
// ─────────────────────────────────────────────────────────────────────────────

const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const ADMIN = { user: process.env.E2E_ADMIN_USER ?? "", key: process.env.E2E_ADMIN_PASSWORD ?? "" };

test.beforeAll(() => {
  if (!USER || !PASS || !ADMIN.user || !ADMIN.key)
    throw new Error("Defina E2E_USER, E2E_PASSWORD, E2E_ADMIN_USER y E2E_ADMIN_PASSWORD (cuentas de prueba).");
});

async function prepareBaseMap(page: Page) {
  if (process.env.E2E_MAPA_BASE_LOCAL !== "1") return;
  await page.route("https://basemaps.cartocdn.com/**", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({ version: 8, sources: {}, layers: [] }),
    })
  );
}

/** Asks for the tile as the map does, with the browser's own cache. */
const askFromThePage = (page: Page, url: string) =>
  page.evaluate(async (u) => {
    const r = await fetch(u, { credentials: "include" });
    return { status: r.status, bytes: (await r.arrayBuffer()).byteLength };
  }, url);

test("E0b · las teselas las sirve la API y no quedan a la vista al cambiar de sesión en el mismo equipo", async ({
  page,
}) => {
  test.setTimeout(120_000);
  await prepareBaseMap(page);
  const isTile = (url: string) => /\/tiles\/mvt_network_(nodes|pipes)\//.test(url);

  // 1. The first person sees the network: the tiles come from the API and bring data.
  const firstTile = page.waitForResponse(
    async (r) => isTile(r.url()) && r.status() === 200 && (await r.body()).length > 0,
    { timeout: 60_000 }
  );
  await enterAt(page, USER, PASS, "/map");
  const tile = await firstTile;
  if (!process.env.E2E_BASE_URL) expect(tile.url()).toContain(`${API}/api/v1/tiles/`);
  expect(tile.headers()["cache-control"]).toBe("private, no-cache");
  const seen = await askFromThePage(page, tile.url());
  expect(seen.status).toBe(200);
  expect(seen.bytes).toBeGreaterThan(0);

  // 2. They log out. The browser still has the tile stored, but it does not hand it over.
  await page.getByRole("button", { name: /cuenta/i }).first().click();
  await page.getByRole("menuitem", { name: "Cerrar sesión" }).click();
  await page.waitForURL(/\/login/);
  await expect(page.locator("canvas.maplibregl-canvas")).toHaveCount(0);
  expect((await askFromThePage(page, tile.url())).status).toBe(401);

  // 3. Another person enters on the same computer: their tiles are asked for with their session.
  const status = page.waitForResponse((r) => isTile(r.url()) && r.status() < 400, { timeout: 60_000 });
  await page.goto("/map");
  await fillLogin(page, ADMIN.user, ADMIN.key);
  await page.waitForURL(/\/map/);
  await status;
});
