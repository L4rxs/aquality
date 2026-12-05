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

type Red = {
  id: number;
  nombre: string;
  es_demostracion?: boolean;
  centro: [number, number] | null;
  teselas_version?: string;
};

/** Tesela XYZ que contiene un punto (lon, lat). */
function tesela(lon: number, lat: number, z: number): [number, number, number] {
  const n = 2 ** z;
  const x = Math.floor(((lon + 180) / 360) * n);
  const rad = (lat * Math.PI) / 180;
  const y = Math.floor(((1 - Math.asinh(Math.tan(rad)) / Math.PI) / 2) * n);
  return [z, x, y];
}

test.beforeAll(() => {
  if (!USER || !PASS) throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
});

/** Sin salida a CARTO (E2E_MAPA_BASE_LOCAL=1), un estilo vacío: sin estilo el mapa no crea las fuentes de la red. */
async function prepararMapaBase(page: Page) {
  if (process.env.E2E_MAPA_BASE_LOCAL !== "1") return;
  await page.route("https://basemaps.cartocdn.com/**", (route) =>
    route.fulfill({
      contentType: "application/json",
      body: JSON.stringify({
        version: 8,
        sources: {},
        layers: [{ id: "fondo", type: "background", paint: { "background-color": "#141618" } }],
      }),
    })
  );
}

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
  await prepararMapaBase(page);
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

  // Paso 0A de F27: el mapa pide las teselas de ESTA red con la versión de su
  // importación (Martin no puede devolver una tesela vieja de su caché) y esas
  // teselas traen datos sin reiniciar nada.
  expect(red!.teselas_version, "la API entrega la versión de las teselas").toBeTruthy();
  const urlFuente = await page.waitForFunction(
    (id) => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const mapa = (window as any).__aqMapa;
      const url: string | undefined = mapa?.getSource("nodos")?.tiles?.[0];
      return url && url.includes(`red=${id}&`) ? url : null;
    },
    red!.id,
    { timeout: 30_000 }
  );
  const plantilla = (await urlFuente.jsonValue()) as string;
  expect(plantilla).toContain("/mvt_red_nodos/");
  expect(plantilla).toContain(`v=${red!.teselas_version}`);
  const [z, x, y] = tesela(red!.centro![0], red!.centro![1], 14);
  for (const capa of ["nodos", "tuberias"]) {
    const url = plantilla
      .replace("mvt_red_nodos", `mvt_red_${capa}`)
      .replace("{z}", String(z))
      .replace("{x}", String(x))
      .replace("{y}", String(y));
    const t = await page.request.get(url);
    expect(t.status(), `tesela ${capa} de la red nueva`).toBe(200);
    expect((await t.body()).length, `tesela ${capa} con datos`).toBeGreaterThan(0);
  }
});
