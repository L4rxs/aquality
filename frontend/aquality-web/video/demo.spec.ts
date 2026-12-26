// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Page } from "@playwright/test";
import { waitLoginForm } from "../e2e/support/login";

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
async function label(page: Page, text: string | null) {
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
  }, text);
}

const pausa = (page: Page, s: number) => page.waitForTimeout(s * 1000);

/** Cambia de módulo con el lanzador (Ctrl+K), como lo haría una persona. */
async function goTo(page: Page, module: string, path: RegExp) {
  await page.keyboard.press("Control+k");
  const menu = page.getByRole("menu", { name: "Módulos" });
  await expect(menu).toBeVisible();
  await pausa(page, 1.2);
  await menu.getByRole("menuitem", { name: module, exact: true }).hover();
  await pausa(page, 0.6);
  await menu.getByRole("menuitem", { name: module, exact: true }).click();
  await page.waitForURL(path, { timeout: 60_000 });
  await page.waitForLoadState("networkidle").catch(() => {});
  await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 30_000 }).catch(() => {});
}

test("video de demostración de Aquality", async ({ page }) => {
  test.skip(!USUARIO || !CLAVE, "Defina VIDEO_USUARIO y VIDEO_CLAVE (cuenta de demostración).");

  // 1. Entrada
  await page.goto("/login");
  // F24c (D-M2-3/D-M2-4): se espera el formulario hidratado y se vacía el campo antes de
  // teclear (antes traía "admin" y quedaba "adminadmin").
  await waitLoginForm(page);
  await label(page, "Aquality · gemelo digital hidráulico para acueductos en Colombia");
  await pausa(page, 3);
  await page.locator("#login-usuario").clear();
  await page.locator("#login-usuario").pressSequentially(USUARIO, { delay: 70 });
  await expect(page.locator("#login-usuario")).toHaveValue(USUARIO);
  await page.fill("#login-contrasena", CLAVE);
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/overview/, { timeout: 60_000 });

  // Fija la red de demostración
  const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as Array<{ id: number; code: string }>;
  const network = networks.find((r) => r.code === RED) ?? networks[0];
  if (network) {
    await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), network.id);
    await page.reload();
  }

  // 2. Centro de operaciones
  await page.waitForLoadState("networkidle").catch(() => {});
  await label(page, "Centro de operaciones: lo que necesita atención, con su nivel de confianza");
  await pausa(page, 6);

  // 3. Lanzador de módulos
  await label(page, "Todos los módulos a un Ctrl+K, agrupados por tarea");
  await page.keyboard.press("Control+k");
  await pausa(page, 2.5);
  await page.keyboard.press("ArrowDown");
  await pausa(page, 0.8);
  await page.keyboard.press("ArrowDown");
  await pausa(page, 0.8);
  await page.keyboard.press("Escape");
  await pausa(page, 1);

  // 4. Mapa
  await goTo(page, "Mapa", /\/mapa/);
  await label(page, "Mapa: presión de cada nodo frente a la Res. 0330 y alarmas (■) con su forma, no solo su color");
  await pausa(page, 7);

  // 5. Telemetría
  await goTo(page, "Telemetría", /\/telemetry/);
  await label(page, "Telemetría: cada sensor con su banda; sin lecturas dice «Sin datos de sensores»");
  await pausa(page, 6);

  // 6. Cierres
  await goTo(page, "Cierres", /\/watermain/);
  await label(page, "Cierres: válvulas reales de aislamiento y zona afectada sobre la red completa");
  await pausa(page, 6);

  // 7. Auditoría
  await goTo(page, "Auditoría", /\/audits/);
  await label(page, "Auditoría normativa: cinco escenarios contra el texto literal del RAS");
  await pausa(page, 6);

  // 8. Balance y reportes
  await goTo(page, "Balance", /\/water-balance/);
  await label(page, "Balance hídrico e IANC");
  await pausa(page, 5);
  await goTo(page, "Reportes", /\/reports/);
  await label(page, "Reportes en PDF, firmados e inmutables, con huella SHA-256");
  await pausa(page, 5);

  // 9. Firma (si la cuenta la tiene)
  await page.keyboard.press("Control+k");
  const signature = page.getByRole("menu", { name: "Módulos" }).getByRole("menuitem", { name: "Firma", exact: true });
  if (await signature.count()) {
    await page.keyboard.press("Escape");
    await goTo(page, "Firma", /\/firma/);
    await label(page, "Firma profesional: matrícula COPNIA validada y QR de verificación pública");
    await pausa(page, 6);
  } else {
    await page.keyboard.press("Escape");
  }

  // 10. Cierre
  await page.goto("/overview");
  await page.waitForLoadState("networkidle").catch(() => {});
  await label(page, "Aquality · el modelo solo cambia con una persona; sin datos, se dice «Sin datos»");
  await pausa(page, 5);
  await label(page, null);
});
