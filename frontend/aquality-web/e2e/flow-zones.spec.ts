// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, test } from "@playwright/test";
import { fillLogin } from "./support/login";

const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const API = process.env.E2E_API_URL ?? "http://localhost:8000";

test.beforeAll(() => {
  if (!USER || !PASS) throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
});

/**
 * E0n: the real server refuses a stretch that its meters do not isolate, and says why.
 * Needs the test telemetry (scripts.sembrar_telemetria_prueba): it has one flow meter, on a looped network.
 */
test("pérdidas por tramo: se rechaza el tramo con un camino sin medir", async ({ page }) => {
  if (process.env.E2E_MAPA_BASE_LOCAL === "1")
    await page.route("https://basemaps.cartocdn.com/**", (route) =>
      route.fulfill({ contentType: "application/json", body: JSON.stringify({ version: 8, sources: {}, layers: [] }) })
    );
  await page.goto("/water-balance");
  await fillLogin(page, USER, PASS);
  await page.waitForURL(/\/water-balance/);
  const networks = (await (await page.request.get(`${API}/api/v1/networks/`)).json()) as { id: number; code: string }[];
  const network = networks.find((n) => n.code === "cerete")!;
  await page.evaluate(
    (id) => sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: id }, version: 0 })),
    network.id
  );
  await page.reload();

  const panel = page.getByRole("region", { name: "Pérdidas por tramo" });
  await panel.getByRole("button", { name: "Definir un tramo" }).click();
  await panel.getByLabel("Nombre del tramo").fill("Tramo sin aislar");
  await panel.getByRole("button", { name: "Quitar el medidor 2" }).click();
  await panel.getByRole("combobox", { name: /^Medidor/ }).selectOption({ index: 1 });
  await panel.getByLabel("Tubería que mide").selectOption({ index: 1 });
  await panel.getByRole("button", { name: "Guardar el tramo" }).click();
  await expect(panel.getByRole("alert")).toContainText("El agua puede pasar por otro camino sin cruzar el medidor");
  await expect(panel.getByText("Tramo sin aislar")).toHaveCount(0);
});
