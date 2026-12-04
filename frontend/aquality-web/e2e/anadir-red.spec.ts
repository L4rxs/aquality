import path from "node:path";
import { test, expect, type Page } from "@playwright/test";

// ─────────────────────────────────────────────────────────────────────────────
// F25 · "Añadir red" en dos pasos con un .inp en MAGNA-SIRGAS (metros):
//   subir → informe previo (EPSG:9377 detectado, codificación, elementos)
//   → nombre, población y "red de demostración" → confirmar → carga en Celery
//   → la red aparece seleccionada en el mapa, en Cereté (lon −75,79, lat 8,88).
//
// Requisitos: los del resto de la suite (frontend, API, worker Celery y una
// cuenta ingeniero o admin en E2E_USER / E2E_PASSWORD, nunca en el repositorio).
// Cada ejecución crea una red nueva con nombre único (no reemplaza ninguna).
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const MODELO = path.resolve(__dirname, "../../../tests/corpus/sinteticos/magna_9377_cerete.inp");

type Red = { id: number; nombre: string; es_demostracion?: boolean; centro: [number, number] | null };

test.beforeAll(() => {
  if (!USER || !PASS) throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
});

async function login(page: Page, destino: string) {
  await page.goto(destino);
  await page.waitForSelector("#login-usuario", { timeout: 30_000 });
  await page.fill("#login-usuario", USER);
  await page.fill("#login-contrasena", PASS);
  await page.click('button[type="submit"]');
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
}

test("10. añadir red: .inp en MAGNA-SIRGAS → informe previo → confirmar → red en su lugar del mapa", async ({
  page,
}) => {
  test.setTimeout(180_000);
  const nombre = `E2E F25 Cereté ${Date.now()}`;
  await login(page, "/anadir-red");

  // Paso 1: subir. El informe previo llega sin crear ninguna red.
  await page.getByTestId("archivo-inp").setInputFiles(MODELO);
  const informe = page.getByTestId("informe-previo");
  await expect(informe).toBeVisible({ timeout: 30_000 });
  await expect(informe).toContainText("UTF-8");
  await expect(informe).toContainText("Hazen-Williams");
  await expect(page.getByTestId("coordenadas")).toContainText("EPSG:9377");

  // Paso 2: decidir. Sin población no se puede confirmar (Art. 61).
  const confirmar = page.getByRole("button", { name: "Confirmar y crear la red" });
  await page.fill("#nombreRed", nombre);
  await expect(confirmar).toBeDisabled();
  await expect(page.getByTestId("faltantes")).toContainText("población");
  await page.fill("#poblacion", "98000");
  await page.getByLabel("Red de demostración (no es el modelo del operador)").check();
  await expect(confirmar).toBeEnabled();
  await confirmar.click();

  // Carga en Celery; al terminar la app lleva al mapa con la red seleccionada.
  await expect(page.getByTestId("estado-carga")).toBeVisible();
  await page.waitForURL(/\/mapa/, { timeout: 150_000 });
  await expect(page.getByRole("button", { name: "Seleccionar red hidráulica" })).toContainText(nombre.slice(0, 12));
  await expect(page.getByTestId("insignia-demostracion").first()).toBeVisible();

  // La red quedó reproyectada a WGS84 en Cereté, no en (0, 0) ni en metros.
  const res = await page.request.get(`${API}/api/v1/municipios/`);
  expect(res.ok()).toBeTruthy();
  const red = ((await res.json()) as Red[]).find((r) => r.nombre === nombre);
  expect(red, "la red nueva está activa en /municipios").toBeTruthy();
  expect(red!.es_demostracion).toBe(true);
  expect(red!.centro![0]).toBeCloseTo(-75.79, 1);
  expect(red!.centro![1]).toBeCloseTo(8.885, 1);
  await expect(page.locator("canvas.maplibregl-canvas").first()).toBeVisible();
});
