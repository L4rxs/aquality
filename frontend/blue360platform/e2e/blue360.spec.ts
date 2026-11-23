import path from "node:path";
import { test, expect, type Page } from "@playwright/test";

// ─────────────────────────────────────────────────────────────────────────────
// E2E REALES contra FastAPI (Semana 2): sin ?test=true ni mocks.
//
// Requisitos (la suite falla con un mensaje claro si faltan):
//   - Frontend en http://localhost:3002 (npm run build && npx next start -p 3002)
//   - API en E2E_API_URL (por defecto http://localhost:8000) con red importada
//     y simulada, y workers Celery (colas simulacion_interactiva y auditoria) activos.
//   - Usuario con rol admin o ingeniero: E2E_USER / E2E_PASSWORD.
//
//   E2E_USER=... E2E_PASSWORD=... npx playwright test --trace off
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";

test.beforeAll(() => {
  if (!USER || !PASS) {
    throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
  }
});

async function login(page: Page, destino = "/overview") {
  await page.goto(destino);
  await page.waitForURL(/\/login/);
  await page.fill("#login-usuario", USER);
  await page.fill("#login-contrasena", PASS);
  await page.click('button[type="submit"]');
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
}

/** GET autenticado a la API con las cookies de la sesión del navegador. */
async function api<T>(page: Page, ruta: string): Promise<T> {
  const res = await page.request.get(`${API}/api/v1${ruta}`);
  expect(res.ok(), `GET ${ruta} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

test.describe("Aquality — flujos críticos contra el backend real", () => {
  test("1. sin sesión → login obligatorio; credenciales malas muestran error", async ({ page }) => {
    await page.goto("/mapa");
    await expect(page).toHaveURL(/\/login\?next=%2Fmapa/);

    await page.fill("#login-usuario", USER);
    await page.fill("#login-contrasena", "clave-incorrecta-e2e");
    await page.click('button[type="submit"]');
    await expect(page.getByRole("alert").filter({ hasText: "Credenciales incorrectas" })).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
  });

  test("2. login → vuelve al mapa con las redes reales del backend", async ({ page }) => {
    await login(page, "/mapa");
    const redes = await api<Array<{ nombre: string }>>(page, "/municipios/");
    expect(redes.length, "El backend no tiene redes importadas").toBeGreaterThan(0);

    // El selector de red lista exactamente las redes de la API
    await page.getByRole("button", { name: "Seleccionar red" }).click();
    for (const r of redes) {
      await expect(page.getByRole("menuitem", { name: r.nombre })).toBeVisible();
    }
    await page.keyboard.press("Escape");
    await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  });

  test("3. telecontrol → dispositivo real → simulación previa en Celery", async ({ page }) => {
    await login(page, "/telecontrol");
    const enlaces = await api<{ features: Array<{ properties: { id: string } }> }>(
      page,
      "/red/tuberias?municipio_id=1&tipo=valve,pump&limit=1000"
    );
    test.skip(enlaces.features.length === 0, "La red 1 no tiene válvulas ni bombas");
    const id = enlaces.features[0].properties.id;

    await page.getByText(id, { exact: true }).first().click();
    await expect(page.getByTestId("valve-control")).toBeVisible();
    await page.getByTestId("valve-toggle").click();

    // Resultado real del worker o error explícito; nunca un impacto inventado
    const resultados = page.getByTestId("simulation-results");
    const error = page.getByRole("alert").filter({ hasText: /falló|no pudo|Error/i });
    await expect(resultados.or(error)).toBeVisible({ timeout: 60_000 });

    if (await resultados.isVisible()) {
      await expect(resultados).toContainText("Nodos Afectados");
      // Cancelar = rechazar el comando en el backend (queda auditado, no se ejecuta)
      await page.getByRole("button", { name: /Cancelar/ }).click();
    }
    await expect(page.locator("body")).not.toContainText(/N-101|V-01|B-01/);
  });

  test("4. N-HiTS → nodo real y estado honesto sin modelo", async ({ page }) => {
    await login(page, "/nhits");
    const nodos = await api<{ features: Array<{ properties: { id: string; tipo: string } }> }>(
      page,
      "/red/nodos?municipio_id=1&limit=1000"
    );
    const junction = nodos.features.find((f) => f.properties.tipo === "junction");
    expect(junction, "La red 1 no tiene nodos de consumo").toBeTruthy();

    await expect(page.getByText(junction!.properties.id).first()).toBeVisible({ timeout: 20_000 });
    const pred = await api<{ modelo_entrenado: boolean }>(
      page,
      `/kpis/prediccion_demanda?nodos=${encodeURIComponent(junction!.properties.id)}`
    );
    if (!pred.modelo_entrenado) {
      await expect(page.getByText("Sin datos reales disponibles aún")).toBeVisible();
    }
    await expect(page.locator("body")).not.toContainText(/N-101|0\.38 L\/s|96\.2%/);
  });

  test("5. campo → lectura de manómetro → medido vs simulado y nivel de confianza", async ({ page }) => {
    await login(page, "/campo");
    const nodos = await api<{ features: Array<{ properties: { id: string; tipo: string } }> }>(
      page,
      "/red/nodos?municipio_id=1&limit=5000"
    );
    const nodo = nodos.features.find((f) => f.properties.tipo === "junction")!.properties.id;

    await page.fill("#campo-nodo", nodo);
    await page.locator("#campo-nodo-lista").getByRole("option", { name: new RegExp(nodo) }).first().click();
    await page.fill("#campo-presion", "15,5");
    // Hora con simulación guardada (la ventana termina en la última hora completa)
    const d = new Date(Date.now() - 3 * 3600e3);
    d.setMinutes(10, 0, 0);
    await page.fill("#campo-fecha", new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16));
    await page.fill("#campo-instrumento", "E2E-MAN");
    await page.getByRole("button", { name: "Registrar y comparar" }).click();

    const res = page.getByTestId("resultado-puntual");
    await expect(res).toBeVisible();
    await expect(res).toContainText("Medido");
    // El nivel resultante depende del Δ real medido−simulado (N3 solo si cae en tolerancia):
    // se verifica que la transición de confianza se informe, no un nivel fijo.
    await expect(res.getByTestId("impacto-confianza")).toContainText(/Confianza del nodo: (N[0-3] · [^→]+|sin calcular) → (N[0-3] · |sin calcular)/);
  });

  test("7. auditoría → .inp en EPSG:9377 → diagnóstico → proyecto → 5 escenarios → dictamen PDF", async ({ page }) => {
    test.setTimeout(180_000);
    await login(page, "/auditoria");
    await page.getByRole("button", { name: "Nuevo proyecto" }).click();
    await page.setInputFiles("#aud-archivo", path.join(__dirname, "fixtures", "proyecto_9377.inp"));
    await page.getByRole("button", { name: "Diagnosticar" }).click();

    const diag = page.getByTestId("diagnostico");
    await expect(diag).toContainText("EPSG:9377");
    await expect(diag).toContainText("0 bloqueantes");

    const nombre = `E2E auditoría ${Date.now()}`;
    await page.fill("#aud-nombre", nombre);
    await page.fill("#aud-poblacion", "8000");
    await page.getByRole("button", { name: "Crear proyecto de auditoría" }).click();
    await expect(page.getByTestId("proyecto-auditoria")).toContainText(nombre);

    await page.getByRole("button", { name: "Ejecutar auditoría normativa" }).click();
    const res = page.getByTestId("resultado-auditoria");
    await expect(res).toBeVisible({ timeout: 150_000 });
    // Sin incumplimientos confirmados, pero con reglas pendientes → nunca "Aprobado" pleno
    await expect(res.getByTestId("veredicto")).toContainText(/Con observaciones|Rechazado/);
    await expect(res).toContainText("Hora de máximo consumo");
    const huella = (await res.getByTestId("huella").locator("span.font-mono").first().textContent())!.trim();
    expect(huella).toMatch(/^[0-9a-f]{64}$/);

    const descarga = page.waitForEvent("download");
    await res.getByRole("button", { name: /Descargar dictamen/ }).click();
    expect((await descarga).suggestedFilename()).toMatch(/\.pdf$/);

    // El código QR apunta a una verificación pública de la huella
    const v = await page.request.get(`${API}/api/v1/auditoria/verificar/${huella}`);
    expect(v.ok()).toBeTruthy();
    expect((await v.json()).proyecto).toBe(nombre);
  });

  test("6. API caída → no se abre la plataforma ni se muestran datos", async ({ page }) => {
    await page.route(`${API}/**`, (route) => route.abort("connectionrefused"));
    await page.goto("/telecontrol");
    const alerta = page.getByRole("alert").filter({ hasText: "No fue posible verificar la sesión" });
    await expect(alerta).toBeVisible();
    await expect(alerta).toContainText("Sin conexión con el motor");
    await expect(page.getByTestId("valve-control")).toHaveCount(0);
  });
});
