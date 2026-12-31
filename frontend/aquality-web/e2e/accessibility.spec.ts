// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { API } from "./support/engineer";
import { emptyBaseMap, enterAs, ADMIN } from "./support/screens";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · axe-core without WCAG 2.2 AA violations in EVERY screen, in the dark and light themes, and
// with the module launcher open.
//
// axe-core (a dependency of the project) is injected in the real page against the real backend. The
// CARTO base map is replaced by an empty style: it is an external service (blocked here) and its
// contrast does not depend on Aquality. LOCAL test account: E2E_ADMIN_USER / E2E_ADMIN_PASSWORD (it
// sees every screen).
// ─────────────────────────────────────────────────────────────────────────────

const AXE = path.join(__dirname, "..", "node_modules", "axe-core", "axe.min.js");
const REGULATIONS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

/** Every screen with a session (those of the launcher, the operations centre and the creation ones). */
export const SCREENS = [
  "/overview", "/map", "/telemetry", "/stumpy", "/nhits", "/scenarios", "/watermain", "/contingency", "/remote-control",
  "/visits", "/field", "/calibrations", "/audits", "/water-balance", "/quality", "/reports",
  "/signatures", "/tools", "/users", "/access-logs", "/add-network",
];

type Violation = { id: string; impact: string | null; help: string; nodes: Array<{ target: string[] }> };

async function review(page: Page, scope?: string): Promise<string[]> {
  await page.addScriptTag({ path: AXE });
  const violations = await page.evaluate(
    async ([regulations, sel]) => {
      // @ts-expect-error axe lo inyecta la etiqueta de arriba
      const r = await window.axe.run(sel ? document.querySelector(sel) : document, { runOnly: regulations });
      return r.violations as Violation[];
    },
    [REGULATIONS, scope ?? null] as const,
  );
  return violations.map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.slice(0, 4).map((n) => n.target.join(" ")).join(" | ")}`);
}

/** Waits for the screen to finish loading (without skeletons or the map loading in view). */
async function waitLoad(page: Page) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 20_000 }).catch(() => {});
  await page.waitForTimeout(600);
}

for (const theme of ["dark", "light"] as const) {
  test.describe(`axe AA · tema ${theme === "dark" ? "oscuro" : "claro"}`, () => {
    test.use({ contextOptions: { reducedMotion: "reduce" } });

    test.beforeEach(async ({ page }) => {
      await page.addInitScript((t) => localStorage.setItem("aq-theme", t), theme);
      await emptyBaseMap(page);
    });

    test("login", async ({ page }) => {
      await page.goto("/login");
      await waitLoad(page);
      expect(await review(page)).toEqual([]);
    });

    test("todas las pantallas con sesión y el lanzador abierto", async ({ page }) => {
      test.setTimeout(300_000);
      await enterAs(page, ADMIN, "/overview");
      const network = (await (await page.request.get(`${API}/api/v1/networks/`)).json())[0]?.id;
      if (network) await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), network);
      const failures: string[] = [];
      for (const path of SCREENS) {
        await page.goto(path);
        await waitLoad(page);
        for (const v of await review(page)) failures.push(`${path}: ${v}`);
      }
      // The launcher open (Ctrl+K) over a screen
      await page.goto("/telemetry");
      await waitLoad(page);
      await page.keyboard.press("Control+k");
      await expect(page.getByRole("menu", { name: "Módulos" })).toBeVisible();
      await page.getByTestId("attention-panel").getByRole("button").first().click();
      for (const v of await review(page)) failures.push(`lanzador abierto: ${v}`);
      expect(failures, failures.join("\n")).toEqual([]);
    });
  });
}
