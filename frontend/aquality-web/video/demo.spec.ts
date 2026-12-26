// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { test, expect, type Page } from "@playwright/test";
import { waitLoginForm } from "../e2e/support/login";

// ─────────────────────────────────────────────────────────────────────────────
// F24b · Demonstration video (≈ 2 min, 1920×1080). It is recorded on the user's PC, with the real
// base map and the demonstration network. Script: docs/marca/video-demo/README.md
//
// Credentials ONLY through environment variables (demonstration account, never personal):
//   VIDEO_USUARIO, VIDEO_CLAVE           (mandatory)
//   VIDEO_RED=cerete                     (code of the network to show)
//   VIDEO_ROTULOS=0                      (without overlaid captions)
// ─────────────────────────────────────────────────────────────────────────────

const USER = process.env.VIDEO_USUARIO ?? "";
const PASSWORD = process.env.VIDEO_CLAVE ?? "";
const RED = process.env.VIDEO_RED ?? "cerete";
const CAPTIONS = process.env.VIDEO_ROTULOS !== "0";
const API = process.env.VIDEO_API_URL ?? process.env.VIDEO_BASE_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

/** Overlaid lower caption (text of the scene), with the neutral colours of the brand. */
async function label(page: Page, text: string | null) {
  if (!CAPTIONS) return;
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

const pause = (page: Page, s: number) => page.waitForTimeout(s * 1000);

/** Changes module with the launcher (Ctrl+K), as a person would do it. */
async function goTo(page: Page, module: string, path: RegExp) {
  await page.keyboard.press("Control+k");
  const menu = page.getByRole("menu", { name: "Módulos" });
  await expect(menu).toBeVisible();
  await pause(page, 1.2);
  await menu.getByRole("menuitem", { name: module, exact: true }).hover();
  await pause(page, 0.6);
  await menu.getByRole("menuitem", { name: module, exact: true }).click();
  await page.waitForURL(path, { timeout: 60_000 });
  await page.waitForLoadState("networkidle").catch(() => {});
  await expect(page.locator(".esqueleto")).toHaveCount(0, { timeout: 30_000 }).catch(() => {});
}

test("video de demostración de Aquality", async ({ page }) => {
  test.skip(!USER || !PASSWORD, "Defina VIDEO_USUARIO y VIDEO_CLAVE (cuenta de demostración).");

  // 1. Entry
  await page.goto("/login");
  // F24c (D-M2-3/D-M2-4): the hydrated form is awaited and the field is emptied before typing (it
  // used to come with "admin" and ended up as "adminadmin").
  await waitLoginForm(page);
  await label(page, "Aquality · gemelo digital hidráulico para acueductos en Colombia");
  await pause(page, 3);
  await page.locator("#login-usuario").clear();
  await page.locator("#login-usuario").pressSequentially(USER, { delay: 70 });
  await expect(page.locator("#login-usuario")).toHaveValue(USER);
  await page.fill("#login-contrasena", PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForURL(/\/overview/, { timeout: 60_000 });

  // Sets the demonstration network
  const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as Array<{ id: number; code: string }>;
  const network = networks.find((r) => r.code === RED) ?? networks[0];
  if (network) {
    await page.evaluate((id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })), network.id);
    await page.reload();
  }

  // 2. Operations centre
  await page.waitForLoadState("networkidle").catch(() => {});
  await label(page, "Centro de operaciones: lo que necesita atención, con su nivel de confianza");
  await pause(page, 6);

  // 3. Module launcher
  await label(page, "Todos los módulos a un Ctrl+K, agrupados por tarea");
  await page.keyboard.press("Control+k");
  await pause(page, 2.5);
  await page.keyboard.press("ArrowDown");
  await pause(page, 0.8);
  await page.keyboard.press("ArrowDown");
  await pause(page, 0.8);
  await page.keyboard.press("Escape");
  await pause(page, 1);

  // 4. Map
  await goTo(page, "Mapa", /\/map/);
  await label(page, "Mapa: presión de cada nodo frente a la Res. 0330 y alarmas (■) con su forma, no solo su color");
  await pause(page, 7);

  // 5. Telemetry
  await goTo(page, "Telemetría", /\/telemetry/);
  await label(page, "Telemetría: cada sensor con su banda; sin lecturas dice «Sin datos de sensores»");
  await pause(page, 6);

  // 6. Shutdowns
  await goTo(page, "Cierres", /\/watermain/);
  await label(page, "Cierres: válvulas reales de aislamiento y zona afectada sobre la red completa");
  await pause(page, 6);

  // 7. Audit
  await goTo(page, "Auditoría", /\/audits/);
  await label(page, "Auditoría normativa: cinco escenarios contra el texto literal del RAS");
  await pause(page, 6);

  // 8. Balance and reports
  await goTo(page, "Balance", /\/water-balance/);
  await label(page, "Balance hídrico e IANC");
  await pause(page, 5);
  await goTo(page, "Reportes", /\/reports/);
  await label(page, "Reportes en PDF, firmados e inmutables, con huella SHA-256");
  await pause(page, 5);

  // 9. Signature (if the account has it)
  await page.keyboard.press("Control+k");
  const signature = page.getByRole("menu", { name: "Módulos" }).getByRole("menuitem", { name: "Firma", exact: true });
  if (await signature.count()) {
    await page.keyboard.press("Escape");
    await goTo(page, "Firma", /\/signatures/);
    await label(page, "Firma profesional: matrícula COPNIA validada y QR de verificación pública");
    await pause(page, 6);
  } else {
    await page.keyboard.press("Escape");
  }

  // 10. Cierre
  await page.goto("/overview");
  await page.waitForLoadState("networkidle").catch(() => {});
  await label(page, "Aquality · el modelo solo cambia con una persona; sin datos, se dice «Sin datos»");
  await pause(page, 5);
  await label(page, null);
});
