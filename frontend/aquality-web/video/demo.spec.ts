// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Page } from "@playwright/test";
import { esperarFormularioLogin } from "../e2e/support/login";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · Video de demostración (≈ 2 min, 1920×1080). Se graba en el PC del usuario,
// con el mapa base real y la red de demostración. Guion: docs/marca/video-demo/README.md
//
// Credenciales SOLO por variables de entorno (cuenta de demostración, nunca personal):
//   VIDEO_USUARIO, VIDEO_CLAVE           (obligatorias)
//   VIDEO_RED=cerete                     (código de la red a mostrar)
//   VIDEO_ROTULOS=0                      (sin rótulos sobreimpresos)
// ─────────────────────────────────────────────────────────────────────────────

const USUARIO = process.env.VIDEO_USUARIO ?? "";
const CLAVE = process.env.VIDEO_CLAVE ?? "";
const RED = process.env.VIDEO_RED ?? "cerete";
const ROTULOS = process.env.VIDEO_ROTULOS !== "0";
const API = process.env.VIDEO_API_URL ?? process.env.VIDEO_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

/** Rótulo inferior sobreimpreso (texto de la escena), con los colores neutros de la marca. */
async function rotulo(page: Page, texto: string | null) {
  if (!ROTULOS) return;
  await page.evaluate((t) => {
    let el = document.getElementById("aq-video-rotulo");
    if (!t) { el?.remove(); return; }
    if (!el) {
      el = document.createElement("div");
      el.id = "aq-video-rotulo";
      Object.assign(el.style, {
        position: "fixed", left: "50%", bottom: "40px", transform: "translateX(-50%)", zIndex: "2147483647",
        padding: "14px 26px", borderRadius: "10px", background: "rgba(20,22,24,0.92)", color: "#E8EAEC",
        border: "1px solid #3A3F45", font: "600 26px/1.3 var(--font-atkinson), system-ui, sans-serif",
        letterSpacing: "-0.01em", pointerEvents: "none", maxWidth: "1500px", textAlign: "center",
      });
      document.body.appendChild(el);
    }
    el.textContent = t;
  }, texto);
}

const pausa = (page: Page, s: number) => page.waitForTimeout(s * 1000);

/** Cambia de módulo con el lanzador (Ctrl+K), como lo haría una persona. */
async function irA(page: Page, modulo: string, ruta: RegExp) {
  await page.keyboard.press("Control+k");
  const menu = page.getByRole("menu", { name: "Módulos" });
  await expect(menu).toBeVisible();
  await pausa(page, 1.2);
  await menu.getByRole("menuitem", { name: modulo, exact: true }).hover();
  await pausa(page, 0.6);
  await menu.getByRole("menuitem", { name: modulo, exact: true }).click();
  await page.waitForURL(ruta, { timeout: 60_000 });
  await page.waitForLoadState("networkidle").catch(() => {});
  await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 30_000 }).catch(() => {});
}

test("video de demostración de Aquality", async ({ page }) => {
  test.skip(!USUARIO || !CLAVE, "Defina VIDEO_USUARIO y VIDEO_CLAVE (cuenta de demostración).");

  // 1. Entrada
  await page.goto("/login");
  // F24c (D-M2-3/D-M2-4): se espera el formulario hidratado y se vacía el campo antes de
  // teclear (antes traía "admin" y quedaba "adminadmin").
  await esperarFormularioLogin(page);
  await rotulo(page, "Aquality · gemelo digital hidráulico para acueductos en Colombia");
  await pausa(page, 3);
  await page.locator("#login-usuario").clear();
  await page.locator("#login-usuario").pressSequentially(USUARIO, { delay: 70 });
  await expect(page.locator("#login-usuario")).toHaveValue(USUARIO);
  await page.fill("#login-contrasena", CLAVE);
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/overview/, { timeout: 60_000 });

  // Fija la red de demostración
  const redes = (await (await page.request.get(`${API}/api/v1/redes/`)).json()) as Array<{ id: number; codigo: string }>;
  const red = redes.find((r) => r.codigo === RED) ?? redes[0];
  if (red) {
    await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), red.id);
    await page.reload();
  }

  // 2. Centro de operaciones
  await page.waitForLoadState("networkidle").catch(() => {});
  await rotulo(page, "Centro de operaciones: lo que necesita atención, con su nivel de confianza");
  await pausa(page, 6);

  // 3. Lanzador de módulos
  await rotulo(page, "Todos los módulos a un Ctrl+K, agrupados por tarea");
  await page.keyboard.press("Control+k");
  await pausa(page, 2.5);
  await page.keyboard.press("ArrowDown");
  await pausa(page, 0.8);
  await page.keyboard.press("ArrowDown");
  await pausa(page, 0.8);
  await page.keyboard.press("Escape");
  await pausa(page, 1);

  // 4. Mapa
  await irA(page, "Mapa", /\/mapa/);
  await rotulo(page, "Mapa: presión de cada nodo frente a la Res. 0330 y alarmas (■) con su forma, no solo su color");
  await pausa(page, 7);

  // 5. Telemetría
  await irA(page, "Telemetría", /\/telemetria/);
  await rotulo(page, "Telemetría: cada sensor con su banda; sin lecturas dice «Sin datos de sensores»");
  await pausa(page, 6);

  // 6. Cierres
  await irA(page, "Cierres", /\/watermain/);
  await rotulo(page, "Cierres: válvulas reales de aislamiento y zona afectada sobre la red completa");
  await pausa(page, 6);

  // 7. Auditoría
  await irA(page, "Auditoría", /\/auditoria/);
  await rotulo(page, "Auditoría normativa: cinco escenarios contra el texto literal del RAS");
  await pausa(page, 6);

  // 8. Balance y reportes
  await irA(page, "Balance", /\/balance/);
  await rotulo(page, "Balance hídrico e IANC");
  await pausa(page, 5);
  await irA(page, "Reportes", /\/reportes/);
  await rotulo(page, "Reportes en PDF, firmados e inmutables, con huella SHA-256");
  await pausa(page, 5);

  // 9. Firma (si la cuenta la tiene)
  await page.keyboard.press("Control+k");
  const firma = page.getByRole("menu", { name: "Módulos" }).getByRole("menuitem", { name: "Firma", exact: true });
  if (await firma.count()) {
    await page.keyboard.press("Escape");
    await irA(page, "Firma", /\/firma/);
    await rotulo(page, "Firma profesional: matrícula COPNIA validada y QR de verificación pública");
    await pausa(page, 6);
  } else {
    await page.keyboard.press("Escape");
  }

  // 10. Cierre
  await page.goto("/overview");
  await page.waitForLoadState("networkidle").catch(() => {});
  await rotulo(page, "Aquality · el modelo solo cambia con una persona; sin datos, se dice «Sin datos»");
  await pausa(page, 5);
  await rotulo(page, null);
});
