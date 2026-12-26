// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, test } from "@playwright/test";
import { llenarLogin } from "./support/login";

const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";

test.beforeAll(() => {
  if (!USER || !PASS) throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
});

/** E0m: the whole flow with the real worker, on the network that is on screen. */
test("contingencia: falla de la bomba → sin agua, reserva, orden y aviso", async ({ page }) => {
  test.setTimeout(120_000);
  if (process.env.E2E_MAPA_BASE_LOCAL === "1")
    await page.route("https://basemaps.cartocdn.com/**", (route) =>
      route.fulfill({ contentType: "application/json", body: JSON.stringify({ version: 8, sources: {}, layers: [] }) })
    );
  await page.goto("/contingency");
  await llenarLogin(page, USER, PASS);
  await page.waitForURL(/\/contingency/);
  const bar = page.getByRole("button", { name: "Seleccionar red hidráulica" });
  await expect(bar).not.toContainText("Todas las redes");

  const run = page.getByRole("button", { name: "Simular la falla" });
  await expect(run).toBeDisabled();
  await page.getByRole("checkbox").first().check();
  await page.getByLabel("Hora de la falla").selectOption("6");
  await page.getByLabel("Horas para repararla").fill("48");
  await run.click();

  const result = page.getByTestId("contingency-result");
  await expect(result).toBeVisible({ timeout: 90_000 });
  // Always says it is simulated, with which model and when
  await expect(page.getByTestId("contingency-source")).toContainText(/Resultado simulado, no medido\. Modelo versión \d+, .+\d{2}:\d{2}\./);
  await expect(result.getByRole("heading", { name: "Reserva de los tanques" })).toBeVisible();
  // The headline and the notice agree: a notice only if somebody loses the service
  const out = await result.getByText(/nudos se quedan sin agua/).count();
  await expect(page.getByLabel("Aviso a usuarios")).toHaveCount(out ? 1 : 0);
  if (out) await expect(result.getByText("Criterio propuesto, sin aval de un ingeniero.")).toBeVisible();
});
