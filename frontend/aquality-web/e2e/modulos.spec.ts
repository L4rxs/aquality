// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect } from "@playwright/test";
import { API } from "./apoyo/ingeniero";
import { ADMIN, entrarComo, mapaBaseVacio } from "./apoyo/pantallas";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · lanzador de módulos y módulo de Telemetría contra el backend real.
//
// Telemetría: necesita la telemetría de PRUEBA sembrada en la red de Cereté
//   (python -m scripts.sembrar_telemetria_prueba --red <id>; nunca en producción).
//   Una red sin lecturas dice "Sin datos de sensores" y no dibuja series.
// Cuenta LOCAL de prueba: E2E_ADMIN_USER / E2E_ADMIN_PASSWORD.
// ─────────────────────────────────────────────────────────────────────────────

type Red = { id: number; codigo: string; nombre: string };

test.describe("Lanzador de módulos (F24b)", () => {
  test.beforeEach(async ({ page }) => {
    await mapaBaseVacio(page);
  });

  test("pastilla del módulo activo → Ctrl+K → teclado → elegir → la pastilla dice el módulo nuevo", async ({ page }) => {
    await entrarComo(page, ADMIN, "/telemetria");
    const pastilla = page.getByRole("button", { name: "Telemetría: cambiar de módulo" });
    await expect(pastilla).toHaveAttribute("aria-expanded", "false");
    await expect(pastilla).toHaveAttribute("aria-haspopup", "menu");

    // Ctrl+K abre: el foco va al módulo activo, el reloj y la cuenta se apartan, las alarmas no
    await page.keyboard.press("Control+k");
    const menu = page.getByRole("menu", { name: "Módulos" });
    await expect(menu).toBeVisible();
    await expect(page.getByRole("button", { name: "Cerrar el lanzador de módulos" })).toHaveAttribute("aria-expanded", "true");
    await expect(menu.getByRole("menuitem", { name: "Telemetría" })).toBeFocused();
    await expect(menu.getByRole("menuitem", { name: "Telemetría" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("status-bar")).toBeVisible();
    for (const grupo of ["Operación", "Campo", "Modelo", "Gestión", "Administración"])
      await expect(menu.getByRole("group", { name: grupo })).toBeVisible();
    // Atajo discreto dentro del lanzador abierto (no en la pastilla)
    await expect(menu.getByText("abre y cierra · flechas · Esc")).toBeVisible();

    // Flechas y foco atrapado: Tab desde el último vuelve al primero
    await page.keyboard.press("ArrowDown");
    await expect(menu.getByRole("menuitem", { name: "Anomalías" })).toBeFocused();
    await page.keyboard.press("End");
    await page.keyboard.press("Tab");
    await expect(menu.getByRole("menuitem").first()).toBeFocused();

    // Esc cierra y devuelve el foco a la pastilla
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(pastilla).toBeFocused();

    // Elegir un módulo navega y la pastilla lo nombra
    await pastilla.click();
    await menu.getByRole("menuitem", { name: "Balance" }).click();
    await page.waitForURL(/\/balance$/);
    await expect(page.getByRole("button", { name: "Balance: cambiar de módulo" })).toBeVisible();
    await expect(menu).toBeHidden();
  });

  test("movimiento reducido: el lanzador abre sin animación", async ({ browser }) => {
    const ctx = await browser.newContext({ reducedMotion: "reduce" });
    const page = await ctx.newPage();
    await mapaBaseVacio(page);
    await entrarComo(page, ADMIN, "/reportes");
    // F24d: la inestabilidad venía de dos sitios. (1) Ctrl+K antes de que el atajo escuchara
    // (antes de hidratar) se perdía; ahora se espera la marca del botón. (2) Con movimiento
    // reducido el lanzador pintaba un primer cuadro con opacidad 0 y la prueba leía tras 40 ms
    // fijos; ahora el primer cuadro ya es el final, así que se lee en cuanto aparece, sin esperas.
    await expect(page.locator('button[aria-haspopup="menu"][data-atajo="listo"]')).toHaveCount(1);
    await page.keyboard.press("Control+k");
    const menu = page.getByRole("menu", { name: "Módulos" });
    const item = menu.getByRole("menuitem", { name: "Calidad" });
    await expect(item).toBeAttached();
    const estilos = await menu.evaluate((m) => {
      const it = [...m.querySelectorAll('[role="menuitem"]')].find((e) => e.textContent?.includes("Calidad"));
      const span = it?.firstElementChild ?? it;
      return {
        item: span ? Number(getComputedStyle(span).opacity) : -1,
        recorte: getComputedStyle(m).clipPath,
        animaciones: m.getAnimations({ subtree: true }).length,
      };
    });
    expect(estilos.item).toBe(1);
    expect(["none", "inset(0px)", "inset(0px 0px 0%)", "inset(0px 0px 0% 0px)"]).toContain(estilos.recorte);
    expect(estilos.animaciones).toBe(0);
    await ctx.close();
  });
});

test.describe("Telemetría (F24b)", () => {
  test("red con telemetría de prueba: tarjetas con estado y banda; red sin lecturas: Sin datos de sensores", async ({ page }) => {
    await mapaBaseVacio(page);
    await entrarComo(page, ADMIN, "/overview");
    const redes = (await (await page.request.get(`${API}/api/v1/redes/`)).json()) as Red[];
    const cerete = redes.find((r) => r.codigo === "cerete");
    test.skip(!cerete, "El backend no tiene la red de Cereté");
    const datos = await (await page.request.get(`${API}/api/v1/telemetria/sensores?red_id=${cerete!.id}`)).json();
    expect(datos.sin_datos, "Siembre la telemetría de prueba: python -m scripts.sembrar_telemetria_prueba --red " + cerete!.id).toBe(false);

    await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), cerete!.id);
    await page.goto("/telemetria");
    const tarjetas = page.locator("article[aria-label]");
    await expect(tarjetas).toHaveCount(datos.sensores.length);
    // ■ bajo la banda (relleno rojo) y "Sin conexión" se dicen con texto, no solo con color
    await expect(page.getByText(/fuera de banda/)).toBeVisible();
    await expect(page.getByText(/sin conexión/).first()).toBeVisible();
    await expect(page.getByText("Sin datos de sensores")).toHaveCount(0);

    // Una red sin lecturas no dibuja series simuladas
    for (const r of redes) {
      const d = await (await page.request.get(`${API}/api/v1/telemetria/sensores?red_id=${r.id}`)).json();
      if (!d.sin_datos) continue;
      await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), r.id);
      await page.goto("/telemetria");
      await expect(page.getByText("Sin datos de sensores")).toBeVisible();
      await expect(page.locator("article[aria-label]")).toHaveCount(0);
      return;
    }
    test.info().annotations.push({ type: "aviso", description: "Todas las redes tienen telemetría: no se probó el vacío" });
  });
});
