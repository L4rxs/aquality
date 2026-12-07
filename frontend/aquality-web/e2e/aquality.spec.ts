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

/**
 * Valor de un datetime-local en hora de Colombia (paso 0 de F9: los campos de
 * fecha se interpretan siempre en America/Bogota, no en la zona del equipo).
 */
function enHoraColombia(d: Date): string {
  return d.toLocaleString("sv-SE", { timeZone: "America/Bogota" }).slice(0, 16).replace(" ", "T");
}

/** GET autenticado a la API con las cookies de la sesión del navegador. */
async function api<T>(page: Page, ruta: string): Promise<T> {
  const res = await page.request.get(`${API}/api/v1${ruta}`);
  expect(res.ok(), `GET ${ruta} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

/**
 * F24b: los módulos viven en el lanzador de la barra superior (pastilla del módulo
 * activo o Ctrl+K). Lo abre y devuelve el menú.
 */
async function abrirLanzador(page: Page) {
  await page.getByRole("button", { name: /cambiar de módulo$/ }).click();
  const menu = page.getByRole("menu", { name: "Módulos" });
  await expect(menu).toBeVisible();
  return menu;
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
    const redes = await api<Array<{ nombre: string }>>(page, "/redes/");
    expect(redes.length, "El backend no tiene redes importadas").toBeGreaterThan(0);

    // El selector de red lista exactamente las redes de la API
    await page.getByRole("button", { name: "Seleccionar red hidráulica" }).click();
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
      "/red/tuberias?red_id=1&tipo=valve,pump&limit=1000"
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
      "/red/nodos?red_id=1&limit=1000"
    );
    const junction = nodos.features.find((f) => f.properties.tipo === "junction");
    expect(junction, "La red 1 no tiene nodos de consumo").toBeTruthy();

    await expect(page.getByText(junction!.properties.id).first()).toBeVisible({ timeout: 20_000 });
    const pred = await api<{ modelo_entrenado: boolean; sin_telemetria?: boolean }>(
      page,
      `/kpis/prediccion_demanda?nodos=${encodeURIComponent(junction!.properties.id)}&red_id=1`
    );
    // F5: sin telemetría de caudal no hay pronóstico, aunque exista un modelo
    if (pred.sin_telemetria) {
      await expect(page.getByTestId("ia-sin-sensores")).toContainText(
        "Sin datos de sensores: el pronóstico requiere telemetría real"
      );
    } else if (!pred.modelo_entrenado) {
      await expect(page.getByText("Sin datos reales disponibles aún")).toBeVisible();
    }
    await expect(page.locator("body")).not.toContainText(/N-101|0\.38 L\/s|96\.2%/);
  });

  test("5. campo → lectura de manómetro → medido vs simulado y nivel de confianza", async ({ page }) => {
    await login(page, "/campo");
    const nodos = await api<{ features: Array<{ properties: { id: string; tipo: string } }> }>(
      page,
      "/red/nodos?red_id=1&limit=5000"
    );
    const nodo = nodos.features.find((f) => f.properties.tipo === "junction")!.properties.id;

    await page.fill("#campo-nodo", nodo);
    await page.locator("#campo-nodo-lista").getByRole("option", { name: new RegExp(nodo) }).first().click();
    await page.fill("#campo-presion", "15,5");
    // Hora con simulación guardada (la ventana termina en la última hora completa)
    const d = new Date(Date.now() - 3 * 3600e3);
    d.setMinutes(10, 0, 0);
    await page.fill("#campo-fecha", enHoraColombia(d));
    await page.fill("#campo-instrumento", "E2E-MAN");
    await page.getByRole("button", { name: "Registrar y comparar" }).click();

    const res = page.getByTestId("resultado-puntual");
    await expect(res).toBeVisible();
    await expect(res).toContainText("Medido");
    // El nivel resultante depende del Δ real medido−simulado (N3 solo si cae en tolerancia):
    // se verifica que la transición de confianza se informe, no un nivel fijo.
    await expect(res.getByTestId("impacto-confianza")).toContainText(/Confianza del nodo: (N[0-3] · [^→]+|sin calcular) → (N[0-3] · |sin calcular)/);
  });

  test("7. auditoría → ejemplo limpio en EPSG:9377 → 5 escenarios → sin hallazgos → dictamen PDF", async ({ page }) => {
    test.setTimeout(180_000);
    await login(page, "/auditoria");
    await page.getByRole("button", { name: "Nuevo proyecto" }).click();
    // Mismo archivo que se usa en la demostración (docs/piloto/GUION_DEMO_MINVIVIENDA.md)
    await page.setInputFiles("#aud-archivo", path.join(__dirname, "..", "..", "..", "epanet", "ejemplos", "proyecto_nuevo_epsg9377.inp"));
    await page.getByRole("button", { name: "Diagnosticar" }).click();

    const diag = page.getByTestId("diagnostico");
    await expect(diag).toContainText("EPSG:9377");
    await expect(diag).toContainText("0 bloqueantes");

    const nombre = `E2E auditoría ${Date.now()}`;
    await page.fill("#aud-nombre", nombre);
    await page.fill("#aud-poblacion", "2900");
    // F27: zona y tipo de zona (diámetro mínimo y reglas de hidrantes)
    await page.selectOption("#aud-zona", "urbana");
    await page.selectOption("#aud-tipo-zona", "residencial_unifamiliar");
    // Valores de diseño declarados del ejemplo (los mismos de tests/fixtures/ejemplos_demo.py)
    await page.getByText("Valores de diseño declarados (opcionales)").click();
    for (const [campo, valor] of [["dotacion_neta", "120"], ["altitud_msnm", "15"], ["k1", "1.3"], ["k2", "1.6"], ["perdidas_pct", "20"], ["diametro_hidrante_mm", "75"], ["densidad_hab_ha", "120"]])
      await page.fill(`#aud-${campo}`, valor);
    await page.getByRole("button", { name: "Crear proyecto de auditoría" }).click();
    await expect(page.getByTestId("proyecto-auditoria")).toContainText(nombre);

    await page.getByRole("button", { name: "Ejecutar auditoría normativa" }).click();
    const res = page.getByTestId("resultado-auditoria");
    await expect(res).toBeVisible({ timeout: 150_000 });
    // Diseño que cumple todas las reglas, incendio ejecutado y sin hallazgos. Desde F27 las
    // comprobaciones de valores declarados (dotación, K1, K2, pérdidas) entran pendientes porque sus
    // cifras no se cotejaron con el texto literal: mientras lo estén, el dictamen sale "con
    // observaciones" por esos parámetros; confirmadas, sale "Aprobado".
    const pendientes = (await (await page.request.get(`${API}/api/v1/auditoria/reglas`)).json()).reglas
      // Las operativas (escenario "operacion", F5) no entran en el dictamen
      .filter((r: { estado_confirmacion: string; activo: boolean; escenario: string }) =>
        r.activo && r.escenario !== "operacion" && r.estado_confirmacion !== "confirmado").length;
    await expect(res.getByTestId("veredicto")).toHaveText(pendientes === 0 ? /^Aprobado$/ : /^▲ Con observaciones$/);
    await expect(res).toContainText(`0 incumplimientos · 0 advertencias · 0 reglas no evaluadas · ${pendientes} parámetros por confirmar`);
    await expect(res.getByRole("row", { name: /Incendio/ })).toContainText("Ejecutado");
    await expect(res.getByRole("row", { name: /Hora de máximo consumo/ })).toContainText("Ejecutado");
    const huella = (await res.getByTestId("huella").locator("span.font-mono").first().textContent())!.trim();
    expect(huella).toMatch(/^[0-9a-f]{64}$/);

    const descarga = page.waitForEvent("download");
    await res.getByRole("button", { name: /Descargar dictamen/ }).click();
    expect((await descarga).suggestedFilename()).toMatch(/\.pdf$/);
    await expect(res.getByTestId("huella")).toContainText("PDF descargado (SHA-256");

    // El código QR apunta a una verificación pública de la huella
    const v = await page.request.get(`${API}/api/v1/auditoria/verificar/${huella}`);
    expect(v.ok()).toBeTruthy();
    expect((await v.json()).proyecto).toBe(nombre);
  });

  test("8. reportes → lanzador de módulos → generar en Celery → historial honesto → PDF", async ({ page }) => {
    test.setTimeout(120_000);
    await login(page, "/mapa");
    await (await abrirLanzador(page)).getByRole("menuitem", { name: "Reportes" }).click();
    await page.waitForURL(/\/reportes$/);
    await expect(page.getByText("Reportes regulatorios").first()).toBeVisible();

    const redes = await api<Array<{ id: number; codigo: string }>>(page, "/redes/");
    const red = redes.find((r) => r.codigo === "cerete") ?? redes[0];
    await page.selectOption("#rep-red", String(red.id));
    const antes = (await api<{ total: number }>(page, `/reportes/historial?red=${red.codigo}`)).total;

    await page.getByRole("button", { name: /Generar reporte/ }).click();
    await expect(page.getByRole("button", { name: /Generar reporte/ })).toBeEnabled({ timeout: 90_000 });
    const lista = page.getByTestId("lista-reportes");
    await expect(lista.getByTestId("reporte")).toHaveCount(Math.min(antes + 1, 10), { timeout: 15_000 });

    // Cada indicador muestra un valor real o "Sin datos", nunca un 0 inventado
    const primero = lista.getByTestId("reporte").first();
    const hist = await api<{ datos: Array<{ indicadores: { ianc_pct: unknown; cloro_residual_mg_l: unknown } }> }>(
      page, `/reportes/historial?red=${red.codigo}`);
    const sinDatos = [hist.datos[0].indicadores.ianc_pct, hist.datos[0].indicadores.cloro_residual_mg_l].filter((v) => v === null).length;
    await expect(primero.getByTestId("sin-datos")).toHaveCount(sinDatos);

    const descarga = page.waitForEvent("download");
    await primero.getByRole("button", { name: "PDF" }).click();
    expect((await descarga).suggestedFilename()).toMatch(new RegExp(`reporte_regulatorio_${red.codigo}_.*\\.pdf$`));
    await expect(primero).toContainText("descarga verificada");
  });

  test("9. sin enlaces rotos en el lanzador de módulos ni en las acciones de turno", async ({ page }) => {
    test.setTimeout(120_000);
    await login(page, "/overview");
    const hrefs = new Set<string>();
    for (const nav of ["Acciones de turno"]) {
      // La barra aparece cuando AuthGuard confirma la sesión: esperar antes de leerla
      await expect(page.getByRole("navigation", { name: nav })).toBeVisible();
      for (const h of await page.getByRole("navigation", { name: nav }).locator("a[href^='/']").evaluateAll(
        (as) => as.map((a) => a.getAttribute("href")!))) hrefs.add(h);
    }
    await page.goto("/mapa");
    const menu = await abrirLanzador(page);
    await expect(menu.getByRole("menuitem", { name: "Reportes" })).toBeVisible();
    for (const h of await menu.locator("a[href^='/']").evaluateAll(
      (as) => as.map((a) => a.getAttribute("href")!))) hrefs.add(h);
    expect(hrefs.has("/reportes")).toBeTruthy();

    const rotos: string[] = [];
    for (const h of hrefs) {
      const r = await page.goto(h);
      if (!r || r.status() >= 400 || (await page.getByText("This page could not be found").count()) > 0) rotos.push(h);
    }
    expect(rotos, `Enlaces rotos: ${rotos.join(", ")}`).toEqual([]);
  });

  test("10. login bloqueado (429) → mensaje claro con el tiempo de espera", async ({ page }) => {
    // El bloqueo real exige 10 fallos desde esta IP y dejaría fuera al resto de
    // la suite 15 min: aquí se simula la respuesta 429 de la API (F2). El
    // bloqueo real lo cubre tests/test_f02_seguridad_acceso.py.
    await page.route(`${API}/api/v1/auth/login`, (route) =>
      route.fulfill({
        status: 429,
        headers: { "Retry-After": "840", "Access-Control-Expose-Headers": "Retry-After" },
        contentType: "application/json",
        body: JSON.stringify({ detail: "Demasiados intentos fallidos." }),
      })
    );
    await page.goto("/login");
    await page.fill("#login-usuario", USER);
    await page.fill("#login-contrasena", "cualquier-clave");
    await page.click('button[type="submit"]');
    const alerta = page.getByRole("alert").filter({ hasText: "Demasiados intentos fallidos" });
    await expect(alerta).toContainText("Demasiados intentos fallidos");
    await expect(alerta).toContainText("bloqueado temporalmente");
    await expect(alerta).toContainText("14 min");
    await expect(page).toHaveURL(/\/login/);
  });

  test("11. acceso vencido → la sesión se renueva sin volver al login", async ({ page, context }) => {
    await login(page, "/overview");
    // Simula el vencimiento del token de acceso (30 min): queda solo el refresh
    await context.clearCookies({ name: "access_token" });
    await page.goto("/reportes");
    await expect(page.getByText("Reportes regulatorios").first()).toBeVisible();
    await expect(page).toHaveURL(/\/reportes$/);
    const cookies = await context.cookies();
    expect(cookies.some((c) => c.name === "access_token"), "El refresh debe fijar un acceso nuevo").toBeTruthy();
  });

  test("12. cerrar sesión → la sesión queda revocada en el servidor", async ({ page }) => {
    await login(page, "/overview");
    expect((await page.request.get(`${API}/api/v1/auth/me`)).ok()).toBeTruthy();
    await page.getByRole("button", { name: "Cuenta de Administrador" }).click();
    await page.getByRole("menuitem", { name: "Cerrar sesión" }).click();
    await page.waitForURL(/\/login/);
    expect((await page.request.get(`${API}/api/v1/auth/me`)).status()).toBe(401);
    await page.goto("/overview");
    await expect(page).toHaveURL(/\/login\?next=%2Foverview/);
  });

  test("19. refresh inválido → el 401 borra las cookies de sesión del navegador", async ({ page, context, playwright }) => {
    await login(page, "/overview");
    const acceso = (await context.cookies()).find((c) => c.name === "access_token");
    expect(acceso, "El login fija la cookie de acceso").toBeTruthy();
    // La sesión se revoca en el servidor desde otro cliente (otro dispositivo,
    // cambio de contraseña…): el navegador conserva sus cookies.
    const otro = await playwright.request.newContext();
    const cierre = await otro.post(`${API}/api/v1/auth/logout`, {
      headers: { Authorization: acceso!.value.replace(/^"|"$/g, "") },
    });
    expect(cierre.status()).toBe(204);
    await otro.dispose();
    expect((await context.cookies()).some((c) => c.name === "refresh_token")).toBeTruthy();

    const r = await page.request.post(`${API}/api/v1/auth/refresh`);
    expect(r.status()).toBe(401);
    const nombres = (await context.cookies()).map((c) => c.name);
    expect(nombres, "El 401 del refresh debe borrar las dos cookies").not.toContain("refresh_token");
    expect(nombres).not.toContain("access_token");
    await page.goto("/overview");
    await expect(page).toHaveURL(/\/login/);
  });

  test("13. analizar un cierre → backend WNTR sobre la red completa → qué se cerró y todos los nodos", async ({ page }) => {
    test.setTimeout(120_000);
    await login(page, "/watermain");
    // /watermain exige una red concreta (paso 0 de F6): la barra no dice
    // "Todas las redes" y el panel muestra la misma red con la que se calcula
    const redes = await api<Array<{ id: number; codigo: string; nombre: string }>>(page, "/redes/");
    const barra = page.getByRole("button", { name: "Seleccionar red hidráulica" });
    await expect(barra).not.toContainText("Todas las redes");
    const objetivo = redes.find((r) => r.codigo === "cerete") ?? redes[0];
    await barra.click();
    await expect(page.getByRole("menuitem", { name: "Todas las redes" })).toHaveCount(0);
    await page.getByRole("menuitem", { name: objetivo.nombre, exact: true }).click();
    await expect(barra).toContainText(objetivo.nombre);
    await expect(page.getByTestId("cierre-red")).toContainText(objetivo.nombre);

    // Todas las tuberías de esa red (sin el límite de 1000 del análisis WASM retirado en F4)
    const red = await api<{ count: number; features: Array<{ properties: { id: string } }> }>(
      page,
      `/escenarios/cierre/tuberias?red_id=${objetivo.id}`
    );
    test.skip(red.count === 0, `La red ${objetivo.nombre} no tiene tuberías importadas`);
    const selector = page.getByTestId("shutdown-selector");
    await expect(selector.locator("option:not([disabled])")).toHaveCount(red.count);

    // El caso de la verificación de F4: P_MATRIZ_02 en Cereté
    const ids = red.features.map((f) => f.properties.id);
    const tubo = ids.includes("P_MATRIZ_02") ? "P_MATRIZ_02" : ids[0];
    await selector.selectOption(tubo);

    // Resultado real del worker (cola simulacion_interactiva) o error explícito
    const resultado = page.getByTestId("cierre-resultado");
    const error = page.getByRole("alert").filter({ hasText: "No se pudo analizar el cierre" });
    await expect(resultado.or(error)).toBeVisible({ timeout: 90_000 });
    await expect(error).toHaveCount(0);

    // Cobertura: N de N nodos del modelo
    const cobertura = await page.getByTestId("cierre-cobertura").innerText();
    const m = cobertura.match(/([\d.]+) de ([\d.]+) nodos analizados/);
    expect(m, cobertura).not.toBeNull();
    expect(m![1]).toBe(m![2]);

    // Qué se cerró en realidad: la tubería sola (rotulado) o válvulas del modelo
    await expect(page.getByTestId("cierre-aislamiento")).toContainText(
      new RegExp(`${tubo}|válvula|Sin válvulas del modelo`)
    );
    await expect(page.getByTestId("cierre-elementos").getByRole("checkbox").first()).toBeVisible();
    await expect(page.getByTestId("affected-nodes")).toBeVisible();
    if (tubo === "P_MATRIZ_02") {
      // Nodos que ya estaban bajo la mínima: con presión ≤ 0 son ■ sin servicio,
      // y los que empeoran más que el umbral se muestran (antes: "0 y 0")
      await expect(page.getByTestId("affected-nodes")).toContainText("Presión ≤ 0 mca con el cierre");
      await expect(page.getByTestId("affected-nodes")).toContainText("Ya bajo la mínima antes del cierre; empeora");
      await expect(page.getByTestId("cierre-empeoran")).toContainText("▲");
      await expect(page.getByTestId("cierre-aislamiento")).not.toContainText("TORRE_DIST");
    }
    // Sin restos del motor del navegador ni datos supuestos
    await expect(page.locator("body")).not.toContainText(/WASM|PVC \(Simulado\)|Válvula Aisl\. Extremo/);
  });

  test("15. calibración → subir CSV de prueba → seguir la tarea → comparar → aprobar con confirmación explícita", async ({ page }) => {
    // La aprobación reemplaza el red_activa.inp del servidor: solo se completa
    // si la API corre sobre una COPIA aislada de los modelos
    // (E2E_APROBAR_CALIBRACION=1). Sin esa variable se llega a la
    // confirmación, se comprueba la frase obligatoria y se cancela.
    test.setTimeout(180_000);
    const aprobarDeVerdad = process.env.E2E_APROBAR_CALIBRACION === "1";
    await login(page, "/calibracion");

    // Módulo propio en el lanzador y la red concreta (sin "Todas las redes")
    await expect((await abrirLanzador(page)).getByRole("menuitem", { name: "Calibración" }))
      .toHaveAttribute("aria-current", "page");
    await page.keyboard.press("Escape");
    const redes = await api<Array<{ id: number; codigo: string; nombre: string }>>(page, "/redes/");
    const cerete = redes.find((r) => r.codigo === "cerete");
    test.skip(!cerete, "El backend no tiene la red cerete (el CSV de prueba es de Cereté)");
    const barra = page.getByRole("button", { name: "Seleccionar red hidráulica" });
    await barra.click();
    await page.getByRole("menuitem", { name: cerete!.nombre, exact: true }).click();
    await expect(page.getByTestId("calibracion-red")).toContainText(cerete!.nombre);

    // 1. Subir el CSV y seguir la tarea hasta el final
    await page.getByTestId("calibracion-csv").setInputFiles(path.join(__dirname, "fixtures", "facturacion_prueba.csv"));
    await page.getByRole("button", { name: "Subir y calibrar" }).click();
    const fin = page.getByTestId("calibracion-tarea-fin");
    const fallo = page.getByTestId("calibracion-nueva").getByRole("alert");
    await expect(fin.or(fallo)).toBeVisible({ timeout: 150_000 });
    await expect(fallo).toHaveCount(0);
    const idTxt = (await fin.innerText()).match(/Calibración (\d+)/);
    expect(idTxt, await fin.innerText()).not.toBeNull();
    const id = Number(idTxt![1]);

    // 2. Comparación con el modelo activo. El estado depende de los datos reales
    // de la red: sin mediciones de campo en 30 días el MAE es "Sin datos" (nunca
    // 0) y el candidato queda "solo facturación"; con mediciones (p. ej. la del
    // E2E 5) se valida contra ellas y puede quedar rechazado por el criterio.
    const cmp = page.getByTestId("calibracion-comparacion");
    await expect(cmp).toContainText(`Calibración ${id}`);
    await expect(page.getByTestId("calibracion-factores")).toContainText("Limitados al rango");
    await expect(page.getByTestId("calibracion-nodos").locator("tbody tr").first()).toBeVisible();
    const detalle = await api<{
      estado: string; nodos: unknown[]; aprobable: boolean; requiere_frase: boolean; frase_confirmacion: string | null;
      metricas: { mae_despues_mca: number | null; pares_validados: number | null };
    }>(page, `/calibracion/historial/${id}`);
    expect(detalle.nodos.length).toBeGreaterThan(0);
    if (detalle.metricas.mae_despues_mca == null) {
      await expect(page.getByTestId("calibracion-mae")).toContainText("Sin datos");
      expect(detalle.estado).toBe("calibrado_solo_facturacion");
    } else {
      await expect(page.getByTestId("calibracion-mae")).not.toContainText("Sin datos");
    }
    test.info().annotations.push({ type: "estado de la calibración", description: detalle.estado });

    if (!detalle.aprobable) {
      // Rechazado por el criterio (MAE): no se ofrece aprobar
      expect(detalle.estado).toBe("pechoso");
      await expect(cmp).toContainText("■ Rechazado por el criterio");
      await expect(page.getByTestId("calibracion-aprobar")).toHaveCount(0);
      return;
    }

    // 3. Aprobación con confirmación explícita (y frase obligatoria sin validación de campo)
    await page.getByTestId("calibracion-aprobar").click();
    const confirmar = page.getByTestId("calibracion-confirmar");
    await expect(page.getByTestId("calibracion-confirmacion")).toContainText("reemplaza el modelo activo");
    if (detalle.requiere_frase) {
      await expect(page.getByTestId("calibracion-confirmacion")).toContainText("no está validado contra mediciones de campo");
      await expect(confirmar).toBeDisabled();
      await page.getByTestId("calibracion-frase").fill("si");
      await expect(confirmar).toBeDisabled();
    }
    if (!aprobarDeVerdad) {
      await page.getByRole("button", { name: "Cancelar" }).click();
      await expect(page.getByTestId("calibracion-aprobar")).toBeVisible();
      return;
    }
    if (detalle.requiere_frase) await page.getByTestId("calibracion-frase").fill(detalle.frase_confirmacion!);
    await expect(confirmar).toBeEnabled();
    await confirmar.click();
    await expect(cmp).toContainText("Aprobada por", { timeout: 30_000 });
    // 4. Historial de versiones: el candidato es el modelo activo
    await expect(page.getByTestId("calibracion-versiones")).toContainText(`Calibración ${id}`);
    await expect(page.getByTestId("calibracion-versiones")).toContainText("activa");
    const versiones = await api<{ activo_desde_calibracion: number | null }>(page, `/calibracion/versiones?red_id=${cerete!.id}`);
    expect(versiones.activo_desde_calibracion).toBe(id);
  });

  test("17. visita de campo → plan desde la oficina → PDF → enlace de solo lectura → lecturas en /campo → cierre con confianza", async ({ page, browser }) => {
    test.setTimeout(180_000);
    await login(page, "/visitas");
    await expect((await abrirLanzador(page)).getByRole("menuitem", { name: "Visitas" }))
      .toHaveAttribute("aria-current", "page");
    await page.keyboard.press("Escape");

    // Visita prevista hace 3 h (hora de Colombia): la simulación horaria guardada
    // cubre esa hora, así las lecturas se comparan y pueden subir a N3.
    const hace3h = new Date(Date.now() - 3 * 3600e3);
    const enColombia = hace3h.toLocaleString("sv-SE", { timeZone: "America/Bogota" }).slice(0, 16).replace(" ", "T");
    const nombre = `E2E visita ${Date.now()}`;

    await page.getByRole("button", { name: "Nuevo plan" }).click();
    await page.fill("#plan-nombre", nombre);
    await page.fill("#plan-fecha", enColombia);
    const sugerencias = page.getByTestId("sugerencias");
    await expect(sugerencias.locator("li").first()).toBeVisible();
    // Cada sugerencia explica por qué se mide
    await expect(sugerencias.locator("li").first()).toContainText(/Confianza|Auditoría|Alerta|Cierre/);
    // Dejar solo 3 puntos: desmarcar el resto
    const casillas = sugerencias.locator('input[type="checkbox"]');
    const n = await casillas.count();
    for (let i = 3; i < n; i++) {
      if (await casillas.nth(i).isChecked()) await casillas.nth(i).uncheck();
    }
    await page.getByRole("button", { name: /Crear plan con 3 puntos/ }).click();

    const detalle = page.getByTestId("detalle-plan");
    await expect(detalle).toContainText(nombre);
    await expect(detalle.getByTestId("punto-plan")).toHaveCount(3);
    // Presión esperada simulada a la hora de la visita (o el aviso honesto si no la hay)
    await expect(detalle.getByTestId("estado-simulacion")).toContainText(/Presión esperada: modelo activo a las|Sin simulación para esa hora/, { timeout: 120_000 });

    // Hoja imprimible con QR: crea el enlace de solo lectura
    const [descarga] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Imprimir hoja (PDF)" }).click(),
    ]);
    expect(descarga.suggestedFilename()).toMatch(/^plan_visita_\d+\.pdf$/);
    const ruta = await descarga.path();
    const fs = await import("node:fs");
    expect(fs.readFileSync(ruta!).subarray(0, 5).toString()).toBe("%PDF-");
    const url = await page.getByTestId("enlace-url").inputValue();
    expect(url).toMatch(/\/visita#t=[\w-]{40,}$/);
    await expect(page.getByTestId("enlaces")).toContainText(/vence/);

    // El enlace en un navegador SIN sesión: solo ese plan, solo lectura, sin otras pantallas
    const anonimo = await browser.newContext();
    const cel = await anonimo.newPage();
    await cel.goto(`/visita${new URL(url).hash}`);
    await expect(cel.getByTestId("visita-publica")).toContainText(nombre);
    await expect(cel.getByTestId("visita-punto")).toHaveCount(3);
    expect(await cel.locator('a[href^="/"]').count()).toBe(0);
    const sinSesion = await cel.request.get(`${API}/api/v1/visitas/planes?red_id=1`);
    expect(sinSesion.status()).toBe(401);
    await anonimo.close();

    // Lecturas contra el plan en /campo (dos de tres puntos)
    await page.getByTestId("ir-a-campo").click();
    await page.waitForURL(/\/campo\?red=\d+&plan=\d+/);
    const puntos = page.getByTestId("campo-plan-punto");
    await expect(puntos).toHaveCount(3);
    const d = new Date(Date.now() - 3 * 3600e3);
    d.setMinutes(10, 0, 0);
    const fechaLocal = enHoraColombia(d);
    for (const i of [0, 1]) {
      await puntos.nth(i).click();
      await page.fill("#campo-presion", i === 0 ? "15,5" : "17");
      await page.fill("#campo-fecha", fechaLocal);
      await page.fill("#campo-instrumento", "E2E-MAN");
      await page.getByRole("button", { name: "Registrar y comparar" }).click();
      await expect(page.getByTestId("resultado-puntual")).toBeVisible();
      await expect(page.getByTestId("campo-plan-cobertura")).toContainText(`Cubiertos ${i + 1} de 3`);
    }

    // Cierre: lo cubierto, lo pendiente y el cambio de confianza
    await page.goto("/visitas");
    const valor = await page.locator("#plan-elegido option", { hasText: nombre }).getAttribute("value");
    await page.locator("#plan-elegido").selectOption(valor!);
    await expect(page.getByTestId("cobertura")).toContainText("Cubiertos 2 de 3");
    await page.getByRole("button", { name: "Cerrar plan" }).click();
    await page.getByRole("button", { name: "Cerrar con pendientes" }).click();
    const resumen = page.getByTestId("resumen-cierre");
    await expect(resumen).toBeVisible();
    await expect(resumen).toContainText("Cubiertos");
    await expect(resumen).toContainText(/2\s*de 3/);
    await expect(resumen).toContainText("Nodos que pasaron a N3");
    await expect(resumen).toContainText("Red en N3");
    await expect(resumen).toContainText("▲ Cerrado con 1 puntos sin lectura");
    await expect(page.getByTestId("estado-plan")).toHaveText("Cerrado");
  });

  test("16. /docs y /openapi.json cerrados: sin sesión 401, rol ingeniero 403", async ({ page }) => {
    const sinSesion = await page.request.get(`${API}/openapi.json`);
    expect(sinSesion.status()).toBe(401);
    await login(page, "/mapa");
    for (const ruta of ["/docs", "/openapi.json", "/redoc"]) {
      const r = await page.request.get(`${API}${ruta}`);
      expect(r.status(), ruta).toBe(403);
    }
  });

  test("14. anomalías sin telemetría real → \"Sin datos de sensores\" y ninguna alerta de IA", async ({ page }) => {
    await login(page, "/stumpy");
    const estado = await api<{ deteccion: { disponible: boolean } }>(page, "/ia/estado?red_id=1");
    test.skip(estado.deteccion.disponible, "La red 1 tiene telemetría de presión: este caso no aplica");
    await expect(page.getByTestId("ia-sin-sensores")).toContainText(
      "Sin datos de sensores: la detección requiere telemetría real",
      { timeout: 20_000 }
    );
    // Ninguna alerta de IA ni el falso "Red Hidráulica Estable"
    const alertas = await api<{ total: number }>(page, "/alertas/?red_id=1&origen=ia_telemetria&activa=true");
    expect(alertas.total).toBe(0);
    await expect(page.locator("body")).not.toContainText(/Red Hidráulica Estable|N-101|advertencia sobre 3,0/);
  });

  test("6. API caída → no se abre la plataforma ni se muestran datos", async ({ page }) => {
    // Solo /api: con frontend y API en el mismo origen (Caddy) la página sigue cargando
    await page.route(`${API}/api/**`, (route) => route.abort("connectionrefused"));
    await page.goto("/telecontrol");
    const alerta = page.getByRole("alert").filter({ hasText: "No fue posible verificar la sesión" });
    await expect(alerta).toBeVisible();
    await expect(alerta).toContainText("Sin conexión con el motor");
    await expect(page.getByTestId("valve-control")).toHaveCount(0);
  });
});
