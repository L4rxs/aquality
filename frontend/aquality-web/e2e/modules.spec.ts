// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect } from "@playwright/test";
import { API } from "./support/engineer";
import { ADMIN, enterAs, emptyBaseMap } from "./support/screens";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · module launcher and Telemetry module against the real backend.
//
// Telemetry: it needs the TEST telemetry seeded in the Cereté network
//   (python -m scripts.seed_test_telemetry --red <id>; never in production).
//   A network without readings says "Sin datos de sensores" and draws no series.
// LOCAL test account: E2E_ADMIN_USER / E2E_ADMIN_PASSWORD.
// ─────────────────────────────────────────────────────────────────────────────

type Network = { id: number; code: string; name: string };

test.describe("Lanzador de módulos (F24b)", () => {
  test.beforeEach(async ({ page }) => {
    await emptyBaseMap(page);
  });

  test("pastilla del módulo activo → Ctrl+K → teclado → elegir → la pastilla dice el módulo nuevo", async ({ page }) => {
    await enterAs(page, ADMIN, "/telemetry");
    const pill = page.getByRole("button", { name: "Telemetría: cambiar de módulo" });
    await expect(pill).toHaveAttribute("aria-expanded", "false");
    await expect(pill).toHaveAttribute("aria-haspopup", "dialog");

    // Ctrl+K opens: the focus goes to the active module, the clock and the account move away, the
    // alarms do not
    await page.keyboard.press("Control+k");
    const menu = page.getByRole("menu", { name: "Módulos" });
    await expect(menu).toBeVisible();
    await expect(page.getByRole("button", { name: "Cerrar el lanzador de módulos" })).toHaveAttribute("aria-expanded", "true");
    await expect(menu.getByRole("menuitem", { name: "Telemetría" })).toBeFocused();
    await expect(menu.getByRole("menuitem", { name: "Telemetría" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("status-bar")).toBeVisible();
    for (const group of ["Operación", "Campo", "Modelo", "Gestión", "Administración"])
      await expect(menu.getByRole("group", { name: group })).toBeVisible();
    // Discreet shortcut inside the open launcher (not in the pill)
    const dashboard = page.getByRole("dialog", { name: "Tablero de turno" });
    await expect(dashboard.getByText("abre y cierra · escriba para buscar · flechas · Esc")).toBeVisible();

    // It takes the whole screen below the bar and needs no scrolling
    const box = (await dashboard.boundingBox())!;
    const window = page.viewportSize()!;
    expect([box.x, box.y + box.height, box.width]).toEqual([0, window.height, window.width]);
    // …neither on a 1366×768 laptop with the browser bars (about 650 usable px) nor on a large
    // monitor
    for (const size of [{ width: 1366, height: 650 }, { width: 1366, height: 768 }, { width: 1920, height: 1080 }, window]) {
      await page.setViewportSize(size);
      expect(await dashboard.evaluate((t) => t.scrollHeight - t.clientHeight), `${size.width}×${size.height}`).toBeLessThanOrEqual(0);
    }

    // The neighbouring columns stay at the same height even if a text breaks into two lines
    for (const [a, b] of [["Visitas", "Calibración"], ["Campo", "Auditoría"], ["Reportes", "Accesos"]]) {
      const [y1, y2] = await Promise.all([a, b].map(async (n) => (await menu.getByRole("menuitem", { name: n }).boundingBox())!.y));
      expect(Math.abs(y1 - y2), `${a} y ${b}`).toBeLessThan(2);
    }

    // What requires attention comes from the backend, with the most serious first
    const network = await page.evaluate(() => JSON.parse(sessionStorage.getItem("aq-map-store") ?? "{}").state?.selectedNetworkId ?? null);
    const status = (await (await page.request.get(`${API}/api/v1/modules/attention${network ? `?network_id=${network}` : ""}`)).json()) as {
      items: { module: string; message: string; details: { title: string }[] }[];
      unavailable: string[];
    };
    expect(status.unavailable).toEqual([]);
    const pending = page.getByTestId("attention-panel").getByRole("listitem");
    await expect(pending).toHaveCount(status.items.length);
    for (const [i, item] of status.items.entries()) await expect(pending.nth(i)).toContainText(item.message);

    // Each card is brief; unfolded it says what happens, and the board still fits on the screen
    const withDetail = status.items.findIndex((i) => i.details.length > 0);
    expect(withDetail, "la red de prueba tiene alertas").toBeGreaterThanOrEqual(0);
    const detail = pending.nth(withDetail).getByText(status.items[withDetail].details[0].title).first();
    await expect(detail).toBeHidden();
    await pending.nth(withDetail).getByRole("button").click();
    await expect(detail).toBeVisible();
    expect(await dashboard.evaluate((t) => t.scrollHeight - t.clientHeight)).toBeLessThanOrEqual(0);
    await menu.getByRole("menuitem", { name: "Telemetría" }).focus();

    // Arrows: right, the next one; down, the card of the same column
    await page.keyboard.press("ArrowRight");
    await expect(menu.getByRole("menuitem", { name: "Anomalías" })).toBeFocused();
    const before = (await menu.getByRole("menuitem", { name: "Anomalías" }).boundingBox())!;
    await page.keyboard.press("ArrowDown");
    const after = (await menu.locator(":focus").boundingBox())!;
    expect(after.y).toBeGreaterThan(before.y);
    expect(Math.abs(after.x - before.x)).toBeLessThan(5);

    // Trapped focus: Tab from the catalogue goes back to the search box; typing filters and Enter
    // chooses
    await page.keyboard.press("Tab");
    const finder = page.getByRole("textbox", { name: "Buscar módulo" });
    await expect(finder).toBeFocused();
    await page.keyboard.type("telemetria");
    await expect(menu.getByRole("menuitem")).toHaveCount(1);
    await finder.fill("");

    // Esc closes and returns the focus to the pill
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(pill).toBeFocused();

    // Choosing a module navigates and the pill names it
    await pill.click();
    await menu.getByRole("menuitem", { name: "Balance" }).click();
    await page.waitForURL(/\/water-balance$/);
    await expect(page.getByRole("button", { name: "Balance: cambiar de módulo" })).toBeVisible();
    await expect(menu).toBeHidden();
  });

  test("movimiento reducido: el lanzador abre sin animación", async ({ browser }) => {
    const ctx = await browser.newContext({ reducedMotion: "reduce" });
    const page = await ctx.newPage();
    await emptyBaseMap(page);
    await enterAs(page, ADMIN, "/reports");
    // F24d: the instability came from two places. (1) Ctrl+K before the shortcut was listening
    // (before hydration) was lost; now the mark of the button is awaited. (2) With reduced motion
    // the launcher painted a first frame with opacity 0 and the test read after a fixed 40 ms; now
    // the first frame is already the final one, so it is read as soon as it appears, without waits.
    await expect(page.locator('button[data-shortcut="ready"]')).toHaveCount(1);
    await page.keyboard.press("Control+k");
    const menu = page.getByRole("menu", { name: "Módulos" });
    const item = menu.getByRole("menuitem", { name: "Calidad" });
    await expect(item).toBeAttached();
    const styles = await menu.evaluate((m) => {
      const it = [...m.querySelectorAll('[role="menuitem"]')].find((e) => e.textContent?.includes("Calidad"));
      const span = it?.firstElementChild ?? it;
      return {
        item: span ? Number(getComputedStyle(span).opacity) : -1,
        crop: getComputedStyle(m).clipPath,
        animations: m.getAnimations({ subtree: true }).length,
      };
    });
    expect(styles.item).toBe(1);
    expect(["none", "inset(0px)", "inset(0px 0px 0%)", "inset(0px 0px 0% 0px)"]).toContain(styles.crop);
    expect(styles.animations).toBe(0);
    await ctx.close();
  });
});

test.describe("Telemetría (F24b)", () => {
  test("red con telemetría de prueba: tarjetas con estado y banda; red sin lecturas: Sin datos de sensores", async ({ page }) => {
    await emptyBaseMap(page);
    await enterAs(page, ADMIN, "/overview");
    const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as Network[];
    const cerete = networks.find((r) => r.code === "cerete");
    test.skip(!cerete, "El backend no tiene la red de Cereté");
    const data = await (await page.request.get(`${API}/api/v1/telemetry/sensors?network_id=${cerete!.id}`)).json();
    expect(data.no_data, "Siembre la telemetría de prueba: python -m scripts.sembrar_telemetria_prueba --red " + cerete!.id).toBe(false);

    await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), cerete!.id);
    await page.goto("/telemetry");
    const cards = page.locator("article[aria-label]");
    await expect(cards).toHaveCount(data.sensors.length);
    // ■ below the band (red fill) and "Sin conexión" are said with text, not only with colour
    await expect(page.getByText(/fuera de banda/)).toBeVisible();
    await expect(page.getByText(/sin conexión/).first()).toBeVisible();
    await expect(page.getByText("Sin datos de sensores")).toHaveCount(0);

    // A network without readings draws no simulated series
    for (const r of networks) {
      const d = await (await page.request.get(`${API}/api/v1/telemetry/sensors?network_id=${r.id}`)).json();
      if (!d.no_data) continue;
      await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), r.id);
      await page.goto("/telemetry");
      await expect(page.getByText("Sin datos de sensores")).toBeVisible();
      await expect(page.locator("article[aria-label]")).toHaveCount(0);
      return;
    }
    test.info().annotations.push({ type: "aviso", description: "Todas las redes tienen telemetría: no se probó el vacío" });
  });
});
