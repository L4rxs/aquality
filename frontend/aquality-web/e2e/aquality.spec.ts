import path from "node:path";
import { test, expect, type Page } from "@playwright/test";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// REAL E2E against FastAPI (Week 2): without ?test=true or mocks.
//
// Requirements (the suite fails with a clear message if they are missing):
//   - Frontend on http://localhost:3002 (npm run build && npx next start -p 3002)
//   - API on E2E_API_URL (http://localhost:8000 by default) with an imported and
//     simulated network, and Celery workers (simulation_interactive and audit queues) active.
//   - User with the admin or engineer role: E2E_USER / E2E_PASSWORD.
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

async function login(page: Page, destination = "/overview") {
  await page.goto(destination);
  await fillLogin(page, USER, PASS);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")));
}

/**
 * Value of a datetime-local in Colombia time (step 0 of F9: the date fields are always read in
 * America/Bogota, not in the time zone of the machine).
 */
function inColombiaTime(d: Date): string {
  return d.toLocaleString("sv-SE", { timeZone: "America/Bogota" }).slice(0, 16).replace(" ", "T");
}

/** Authenticated GET to the API with the session cookies of the browser. */
async function api<T>(page: Page, path: string): Promise<T> {
  const res = await page.request.get(`${API}/api/v1${path}`);
  expect(res.ok(), `GET ${path} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

/**
 * F24b: the modules live in the launcher of the top bar (pill of the active module or Ctrl+K). It
 * opens it and returns the menu.
 */
async function openLauncher(page: Page) {
  await page.getByRole("button", { name: /cambiar de módulo$/ }).click();
  const menu = page.getByRole("menu", { name: "Módulos" });
  await expect(menu).toBeVisible();
  return menu;
}

test.describe("Aquality — flujos críticos contra el backend real", () => {
  test("1. sin sesión → login obligatorio; credenciales malas muestran error", async ({ page }) => {
    await page.goto("/map");
    await expect(page).toHaveURL(/\/login\?next=%2Fmap(?![a-z])/);

    await fillLogin(page, USER, "clave-incorrecta-e2e");
    await expect(page.getByRole("alert").filter({ hasText: "Credenciales incorrectas" })).toBeVisible();
    await expect(page).toHaveURL(/\/login/);
  });

  test("2. login → vuelve al mapa con las redes reales del backend", async ({ page }) => {
    await login(page, "/map");
    const networks = await api<Array<{ name: string }>>(page, "/networks/");
    expect(networks.length, "El backend no tiene redes importadas").toBeGreaterThan(0);

    // The network selector lists exactly the networks of the API
    await page.getByRole("button", { name: "Seleccionar red hidráulica" }).click();
    for (const r of networks) {
      await expect(page.getByRole("menuitem", { name: r.name })).toBeVisible();
    }
    await page.keyboard.press("Escape");
    await expect(page.locator("canvas.maplibregl-canvas")).toBeVisible();
  });

  test("3. telecontrol → dispositivo real → simulación previa en Celery", async ({ page }) => {
    await login(page, "/remote-control");
    const links = await api<{ features: Array<{ properties: { id: string } }> }>(
      page,
      "/network-elements/pipes?network_id=1&type=valve,pump&limit=1000"
    );
    test.skip(links.features.length === 0, "La red 1 no tiene válvulas ni bombas");
    const id = links.features[0].properties.id;

    await page.getByText(id, { exact: true }).first().click();
    await expect(page.getByTestId("valve-control")).toBeVisible();
    await page.getByTestId("valve-toggle").click();

    // Real result of the worker or explicit error; never an invented impact
    const results = page.getByTestId("simulation-results");
    const error = page.getByRole("alert").filter({ hasText: /falló|no pudo|Error/i });
    await expect(results.or(error)).toBeVisible({ timeout: 60_000 });

    if (await results.isVisible()) {
      await expect(results).toContainText("Nodos Afectados");
      // Cancel = reject the command in the backend (it is audited, not executed)
      await results.getByRole("button", { name: "Cancelar", exact: true }).click();
      await expect(results).toBeHidden();

      // E0a: approving asks for the password and only records the order; a wrong one leaves the session open
      await page.getByTestId("valve-toggle").click();
      await expect(results.or(error)).toBeVisible({ timeout: 60_000 });
      const approve = page.getByTestId("aprobar-comando");
      if ((await results.isVisible()) && (await approve.isEnabled())) {
        await approve.click();
        const dialog = page.getByTestId("aprobar-orden");
        await expect(dialog).toContainText("no actúa sobre equipos físicos");
        const submit = dialog.getByRole("button", { name: "Aprobar y registrar orden" });
        await expect(submit).toBeDisabled();
        await dialog.getByTestId("orden-password").fill("clave-errada-e2e");
        await submit.click();
        await expect(dialog.getByRole("alert")).toContainText("Contraseña incorrecta: no se registró la aprobación de la orden");
        await dialog.getByTestId("orden-password").fill(PASS);
        await submit.click();
        await expect(dialog).toBeHidden();
        await expect(page.getByText("ORDEN REGISTRADA").first()).toBeVisible();
      }
    }
    await expect(page.locator("body")).not.toContainText(/N-101|V-01|B-01/);
    await expect(page.locator("body")).not.toContainText(/ejecutad/i);
  });

  test("4. pronóstico → nodo real y estado honesto sin pronóstico", async ({ page }) => {
    await login(page, "/nhits");
    const nodes = await api<{ features: Array<{ properties: { id: string; type: string } }> }>(
      page,
      "/network-elements/nodes?network_id=1&limit=1000"
    );
    const junction = nodes.features.find((f) => f.properties.type === "junction");
    expect(junction, "La red 1 no tiene nodos de consumo").toBeTruthy();

    await expect(page.getByText(junction!.properties.id).first()).toBeVisible({ timeout: 20_000 });
    const pred = await api<{ model_trained: boolean; without_telemetry?: boolean }>(
      page,
      `/kpis/demand-forecast?nodes=${encodeURIComponent(junction!.properties.id)}&network_id=1`
    );
    // F5: without flow telemetry there is no forecast
    if (pred.without_telemetry) {
      await expect(page.getByTestId("ia-sin-sensores")).toContainText(
        "Sin datos de sensores: el pronóstico requiere telemetría real"
      );
    } else if (!pred.model_trained) {
      await expect(page.getByText("Sin datos reales disponibles aún")).toBeVisible();
    }
    await expect(page.locator("body")).not.toContainText(/N-101|0\.38 L\/s|96\.2%/);
  });

  test("5. campo → lectura de manómetro → medido vs simulado y nivel de confianza", async ({ page }) => {
    await login(page, "/field");
    const nodes = await api<{ features: Array<{ properties: { id: string; type: string } }> }>(
      page,
      "/network-elements/nodes?network_id=1&limit=5000"
    );
    const node = nodes.features.find((f) => f.properties.type === "junction")!.properties.id;

    await page.fill("#campo-nodo", node);
    await page.locator("#campo-nodo-lista").getByRole("option", { name: new RegExp(node) }).first().click();
    await page.fill("#campo-presion", "15,5");
    // Hour with a stored simulation (the window ends at the last full hour)
    const d = new Date(Date.now() - 3 * 3600e3);
    d.setMinutes(10, 0, 0);
    await page.fill("#campo-fecha", inColombiaTime(d));
    await page.fill("#campo-instrumento", "E2E-MAN");
    await page.getByRole("button", { name: "Registrar y comparar" }).click();

    const res = page.getByTestId("resultado-puntual");
    await expect(res).toBeVisible();
    await expect(res).toContainText("Medido");
    // The resulting level depends on the real measured−simulated Δ (N3 only if it is within
    // tolerance): the check is that the confidence transition is reported, not a fixed level.
    await expect(res.getByTestId("impacto-confianza")).toContainText(/Confianza del nodo: (N[0-3] · [^→]+|sin calcular) → (N[0-3] · |sin calcular)/);
  });

  test("7. auditoría → ejemplo limpio en EPSG:9377 → 5 escenarios → sin hallazgos → dictamen PDF", async ({ page }) => {
    test.setTimeout(180_000);
    await login(page, "/audits");
    await page.getByRole("button", { name: "Nuevo proyecto" }).click();
    // Same file used in the demonstration (docs/piloto/GUION_DEMO_MINVIVIENDA.md)
    await page.setInputFiles("#aud-archivo", path.join(__dirname, "..", "..", "..", "epanet", "ejemplos", "proyecto_nuevo_epsg9377.inp"));
    await page.getByRole("button", { name: "Diagnosticar" }).click();

    const diag = page.getByTestId("diagnostico");
    await expect(diag).toContainText("EPSG:9377");
    await expect(diag).toContainText("0 bloqueantes");

    const name = `E2E auditoría ${Date.now()}`;
    await page.fill("#aud-nombre", name);
    await page.fill("#aud-poblacion", "2900");
    // F27: zone and zone type (minimum diameter and hydrant rules)
    await page.selectOption("#aud-zona", "urbana");
    await page.selectOption("#aud-tipo-zona", "residencial_unifamiliar");
    // Declared design values of the example (the same ones as tests/fixtures/demo_examples.py)
    await page.getByText("Valores de diseño declarados (opcionales)").click();
    for (const [field, value] of [["net_supply_rate", "120"], ["altitude_masl", "15"], ["k1", "1.3"], ["k2", "1.6"], ["losses_pct", "20"], ["hydrant_diameter_mm", "75"], ["density_pop_ha", "120"]])
      await page.fill(`#aud-${field}`, value);
    await page.getByRole("button", { name: "Crear proyecto de auditoría" }).click();
    await expect(page.getByTestId("proyecto-auditoria")).toContainText(name);

    await page.getByRole("button", { name: "Ejecutar auditoría normativa" }).click();
    const res = page.getByTestId("resultado-auditoria");
    await expect(res).toBeVisible({ timeout: 150_000 });
    // Design that complies with every rule, fire scenario run and without findings. Since F27 the
    // checks of declared values (demand per person, K1, K2, losses) come in pending because their
    // figures were not compared with the literal text: while they are, the opinion comes out "con
    // observaciones" for those parameters; once confirmed, it comes out "Aprobado".
    const pending = (await (await page.request.get(`${API}/api/v1/audits/rules`)).json()).rules
      // The operational ones ("operacion" scenario, F5) do not enter the opinion
      .filter((r: { confirmation_status: string; is_active: boolean; scenario: string }) =>
        r.is_active && r.scenario !== "operacion" && r.confirmation_status !== "confirmado").length;
    await expect(res.getByTestId("veredicto")).toHaveText(pending === 0 ? /^Aprobado$/ : /^▲ Con observaciones$/);
    await expect(res).toContainText(`0 incumplimientos · 0 advertencias · 0 reglas no evaluadas · ${pending} parámetros por confirmar`);
    await expect(res.getByRole("row", { name: /Incendio/ })).toContainText("Ejecutado");
    await expect(res.getByRole("row", { name: /Hora de máximo consumo/ })).toContainText("Ejecutado");
    const fingerprint = (await res.getByTestId("huella").locator("span.font-mono").first().textContent())!.trim();
    expect(fingerprint).toMatch(/^[0-9a-f]{64}$/);

    const download = page.waitForEvent("download");
    await res.getByRole("button", { name: /Descargar dictamen/ }).click();
    expect((await download).suggestedFilename()).toMatch(/\.pdf$/);
    await expect(res.getByTestId("huella")).toContainText("PDF descargado (SHA-256");

    // The QR code points to a public verification of the fingerprint
    const v = await page.request.get(`${API}/api/v1/audits/verify/${fingerprint}`);
    expect(v.ok()).toBeTruthy();
    expect((await v.json()).project).toBe(name);
  });

  test("8. reportes → lanzador de módulos → generar en Celery → historial honesto → PDF", async ({ page }) => {
    test.setTimeout(120_000);
    await login(page, "/map");
    await (await openLauncher(page)).getByRole("menuitem", { name: "Reportes" }).click();
    await page.waitForURL(/\/reports$/);
    await expect(page.getByText("Reportes regulatorios").first()).toBeVisible();

    const networks = await api<Array<{ id: number; code: string }>>(page, "/networks/");
    const network = networks.find((r) => r.code === "cerete") ?? networks[0];
    await page.selectOption("#rep-red", String(network.id));
    const before = (await api<{ total: number }>(page, `/reports/history?network_code=${network.code}`)).total;

    await page.getByRole("button", { name: /Generar reporte/ }).click();
    await expect(page.getByRole("button", { name: /Generar reporte/ })).toBeEnabled({ timeout: 90_000 });
    const list = page.getByTestId("lista-reportes");
    await expect(list.getByTestId("reporte")).toHaveCount(Math.min(before + 1, 10), { timeout: 15_000 });

    // Each indicator shows a real value or "Sin datos", never an invented 0
    const first = list.getByTestId("reporte").first();
    const hist = await api<{ data: Array<{ indicators: { nrw_pct: unknown; residual_chlorine_mg_l: unknown } }> }>(
      page, `/reports/history?network_code=${network.code}`);
    const noData = [hist.data[0].indicators.nrw_pct, hist.data[0].indicators.residual_chlorine_mg_l].filter((v) => v === null).length;
    await expect(first.getByTestId("sin-datos")).toHaveCount(noData);

    const download = page.waitForEvent("download");
    await first.getByRole("button", { name: "PDF" }).click();
    expect((await download).suggestedFilename()).toMatch(new RegExp(`reporte_regulatorio_${network.code}_.*\\.pdf$`));
    await expect(first).toContainText("descarga verificada");
  });

  test("9. sin enlaces rotos en el lanzador de módulos ni en las acciones de turno", async ({ page }) => {
    test.setTimeout(120_000);
    await login(page, "/overview");
    const hrefs = new Set<string>();
    for (const nav of ["Acciones de turno"]) {
      // The bar appears when AuthGuard confirms the session: wait before reading it
      await expect(page.getByRole("navigation", { name: nav })).toBeVisible();
      for (const h of await page.getByRole("navigation", { name: nav }).locator("a[href^='/']").evaluateAll(
        (as) => as.map((a) => a.getAttribute("href")!))) hrefs.add(h);
    }
    await page.goto("/map");
    const menu = await openLauncher(page);
    await expect(menu.getByRole("menuitem", { name: "Reportes" })).toBeVisible();
    for (const h of await menu.locator("a[href^='/']").evaluateAll(
      (as) => as.map((a) => a.getAttribute("href")!))) hrefs.add(h);
    expect(hrefs.has("/reports")).toBeTruthy();

    const broken: string[] = [];
    for (const h of hrefs) {
      const r = await page.goto(h);
      if (!r || r.status() >= 400 || (await page.getByText("This page could not be found").count()) > 0) broken.push(h);
    }
    expect(broken, `Enlaces rotos: ${broken.join(", ")}`).toEqual([]);
  });

  test("10. login bloqueado (429) → mensaje claro con el tiempo de espera", async ({ page }) => {
    // The real lockout requires 10 failures from this IP and would leave the rest of the suite out
    // for 15 min: here the 429 response of the API (F2) is simulated. The real lockout is covered
    // by tests/test_f02_access_security.py.
    await page.route(`${API}/api/v1/auth/login`, (route) =>
      route.fulfill({
        status: 429,
        headers: { "Retry-After": "840", "Access-Control-Expose-Headers": "Retry-After" },
        contentType: "application/json",
        body: JSON.stringify({ detail: "Demasiados intentos fallidos." }),
      })
    );
    await page.goto("/login");
    await fillLogin(page, USER, "cualquier-clave");
    const alert = page.getByRole("alert").filter({ hasText: "Demasiados intentos fallidos" });
    await expect(alert).toContainText("Demasiados intentos fallidos");
    await expect(alert).toContainText("bloqueado temporalmente");
    await expect(alert).toContainText("14 min");
    await expect(page).toHaveURL(/\/login/);
  });

  test("11. acceso vencido → la sesión se renueva sin volver al login", async ({ page, context }) => {
    await login(page, "/overview");
    // Simulates the expiry of the access token (30 min): only the refresh is left
    await context.clearCookies({ name: "access_token" });
    await page.goto("/reports");
    await expect(page.getByText("Reportes regulatorios").first()).toBeVisible();
    await expect(page).toHaveURL(/\/reports$/);
    const cookies = await context.cookies();
    expect(cookies.some((c) => c.name === "access_token"), "El refresh debe fijar un acceso nuevo").toBeTruthy();
  });

  test("12. cerrar sesión → la sesión queda revocada en el servidor", async ({ page }) => {
    await login(page, "/overview");
    expect((await page.request.get(`${API}/api/v1/auth/me`)).ok()).toBeTruthy();
    await page.getByRole("button", { name: /^Cuenta de / }).click();
    await page.getByRole("menuitem", { name: "Cerrar sesión" }).click();
    await page.waitForURL(/\/login/);
    expect((await page.request.get(`${API}/api/v1/auth/me`)).status()).toBe(401);
    await page.goto("/overview");
    await expect(page).toHaveURL(/\/login\?next=%2Foverview/);
  });

  test("19. refresh inválido → el 401 borra las cookies de sesión del navegador", async ({ page, context, playwright }) => {
    await login(page, "/overview");
    const access = (await context.cookies()).find((c) => c.name === "access_token");
    expect(access, "El login fija la cookie de acceso").toBeTruthy();
    // The session is revoked on the server from another client (another device, password change…):
    // the browser keeps its cookies. The page is left blank first: with the platform open, any of its
    // requests gets the 401, renews and clears the cookies by itself before they are checked here.
    await page.goto("about:blank");
    const other = await playwright.request.newContext();
    const shutdown = await other.post(`${API}/api/v1/auth/logout`, {
      headers: { Authorization: access!.value.replace(/^"|"$/g, "") },
    });
    expect(shutdown.status()).toBe(204);
    await other.dispose();
    expect((await context.cookies()).some((c) => c.name === "refresh_token")).toBeTruthy();

    const r = await page.request.post(`${API}/api/v1/auth/refresh`);
    expect(r.status()).toBe(401);
    const names = (await context.cookies()).map((c) => c.name);
    expect(names, "El 401 del refresh debe borrar las dos cookies").not.toContain("refresh_token");
    expect(names).not.toContain("access_token");
    await page.goto("/overview");
    await expect(page).toHaveURL(/\/login/);
  });

  test("13. analizar un cierre → backend WNTR sobre la red completa → qué se cerró y todos los nodos", async ({ page }) => {
    test.setTimeout(120_000);
    await login(page, "/watermain");
    // /watermain requires a specific network (step 0 of F6): the bar does not say "Todas las redes"
    // and the panel shows the same network used for the calculation
    const networks = await api<Array<{ id: number; code: string; name: string }>>(page, "/networks/");
    const bar = page.getByRole("button", { name: "Seleccionar red hidráulica" });
    await expect(bar).not.toContainText("Todas las redes");
    const target = networks.find((r) => r.code === "cerete") ?? networks[0];
    await bar.click();
    await expect(page.getByRole("menuitem", { name: "Todas las redes" })).toHaveCount(0);
    await page.getByRole("menuitem", { name: target.name, exact: true }).click();
    await expect(bar).toContainText(target.name);
    await expect(page.getByTestId("cierre-red")).toContainText(target.name);

    // Every pipe of that network (without the limit of 1000 of the WASM analysis removed in F4)
    const network = await api<{ count: number; features: Array<{ properties: { id: string } }> }>(
      page,
      `/scenarios/shutdown/pipes?network_id=${target.id}`
    );
    test.skip(network.count === 0, `La red ${target.name} no tiene tuberías importadas`);
    const selector = page.getByTestId("shutdown-selector");
    await expect(selector.locator("option:not([disabled])")).toHaveCount(network.count);

    // The case of the F4 verification: P_MATRIZ_02 in Cereté
    const ids = network.features.map((f) => f.properties.id);
    const pipe = ids.includes("P_MATRIZ_02") ? "P_MATRIZ_02" : ids[0];
    await selector.selectOption(pipe);

    // Real result of the worker (simulation_interactive queue) or explicit error
    const result = page.getByTestId("cierre-resultado");
    const error = page.getByRole("alert").filter({ hasText: "No se pudo analizar el cierre" });
    await expect(result.or(error)).toBeVisible({ timeout: 90_000 });
    await expect(error).toHaveCount(0);

    // Coverage: N of N nodes of the model
    const coverage = await page.getByTestId("cierre-cobertura").innerText();
    const m = coverage.match(/([\d.]+) de ([\d.]+) nodos analizados/);
    expect(m, coverage).not.toBeNull();
    expect(m![1]).toBe(m![2]);

    // What was really closed: the pipe alone (labelled) or valves of the model
    await expect(page.getByTestId("cierre-aislamiento")).toContainText(
      new RegExp(`${pipe}|válvula|Sin válvulas del modelo`)
    );
    await expect(page.getByTestId("cierre-elementos").getByRole("checkbox").first()).toBeVisible();
    await expect(page.getByTestId("affected-nodes")).toBeVisible();
    if (pipe === "P_MATRIZ_02") {
      // Nodes that were already below the minimum: with pressure ≤ 0 they are ■ without service,
      // and those that worsen more than the threshold are shown (before: "0 y 0")
      await expect(page.getByTestId("affected-nodes")).toContainText("Presión ≤ 0 mca con el cierre");
      await expect(page.getByTestId("affected-nodes")).toContainText("Ya bajo la mínima antes del cierre; empeora");
      await expect(page.getByTestId("cierre-empeoran")).toContainText("▲");
      await expect(page.getByTestId("cierre-aislamiento")).not.toContainText("TORRE_DIST");
    }
    // Without leftovers of the browser engine or assumed data
    await expect(page.locator("body")).not.toContainText(/WASM|PVC \(Simulado\)|Válvula Aisl\. Extremo/);
  });

  test("15. calibración → subir CSV de prueba → seguir la tarea → comparar → aprobar con confirmación explícita", async ({ page }) => {
    // The approval replaces the red_activa.inp of the server: it is only completed if the API runs
    // over an isolated COPY of the models (E2E_APROBAR_CALIBRACION=1). Without that variable the
    // test reaches the confirmation, checks the mandatory phrase and cancels.
    test.setTimeout(180_000);
    const approveForReal = process.env.E2E_APROBAR_CALIBRACION === "1";
    await login(page, "/calibrations");

    // Its own module in the launcher and the specific network (without "Todas las redes")
    await expect((await openLauncher(page)).getByRole("menuitem", { name: "Calibración" }))
      .toHaveAttribute("aria-current", "page");
    await page.keyboard.press("Escape");
    const networks = await api<Array<{ id: number; code: string; name: string }>>(page, "/networks/");
    const cerete = networks.find((r) => r.code === "cerete");
    test.skip(!cerete, "El backend no tiene la red cerete (el CSV de prueba es de Cereté)");
    const bar = page.getByRole("button", { name: "Seleccionar red hidráulica" });
    await bar.click();
    await page.getByRole("menuitem", { name: cerete!.name, exact: true }).click();
    await expect(page.getByTestId("calibracion-red")).toContainText(cerete!.name);

    // 1. Upload the CSV and follow the task to the end
    await page.getByTestId("calibracion-csv").setInputFiles(path.join(__dirname, "fixtures", "billing_test.csv"));
    await page.getByRole("button", { name: "Subir y calibrar" }).click();
    const end = page.getByTestId("calibracion-tarea-fin");
    const failure = page.getByTestId("calibracion-nueva").getByRole("alert");
    await expect(end.or(failure)).toBeVisible({ timeout: 150_000 });
    await expect(failure).toHaveCount(0);
    const idTxt = (await end.innerText()).match(/Calibración (\d+)/);
    expect(idTxt, await end.innerText()).not.toBeNull();
    const id = Number(idTxt![1]);

    // 2. Comparison with the active model. The status depends on the real data of the network:
    //    without field measurements in 30 days the MAE is "Sin datos" (never 0) and the candidate
    //    stays "solo facturación"; with measurements (e.g. that of E2E 5) it is validated against
    //    them and may be rejected by the criterion.
    const cmp = page.getByTestId("calibracion-comparacion");
    await expect(cmp).toContainText(`Calibración ${id}`);
    await expect(page.getByTestId("calibracion-factores")).toContainText("Limitados al rango");
    await expect(page.getByTestId("calibracion-nodos").locator("tbody tr").first()).toBeVisible();
    const detail = await api<{
      status: string; nodes: unknown[]; can_approve: boolean; requires_phrase: boolean; confirmation_phrase: string | null;
      can_calibrate_roughness: boolean; roughness_message: string | null;
      metrics: { mae_after_mwc: number | null; validated_pairs: number | null };
    }>(page, `/calibrations/history/${id}`);
    expect(detail.nodes.length).toBeGreaterThan(0);
    if (detail.metrics.mae_after_mwc == null) {
      await expect(page.getByTestId("calibracion-mae")).toContainText("Sin datos");
      expect(detail.status).toBe("calibrado_solo_facturacion");
    } else {
      await expect(page.getByTestId("calibracion-mae")).not.toContainText("Sin datos");
    }
    test.info().annotations.push({ type: "estado de la calibración", description: detail.status });

    // E1c: it says that the demand calibration does not touch the roughness, and offers it or gives the reason
    const roughness = page.getByTestId("rugosidad-solicitud");
    await expect(roughness).toContainText("no cambió la rugosidad de ninguna tubería");
    if (detail.can_calibrate_roughness) {
      await expect(page.getByTestId("rugosidad-calibrar")).toBeEnabled();
    } else {
      await expect(page.getByTestId("rugosidad-no-disponible")).toContainText(detail.roughness_message!);
    }

    if (!detail.can_approve) {
      // Rejected by the criterion (MAE): approval is not offered
      expect(detail.status).toBe("pechoso");
      await expect(cmp).toContainText("■ Rechazado por el criterio");
      await expect(page.getByTestId("calibracion-aprobar")).toHaveCount(0);
      return;
    }

    // 3. Approval with explicit confirmation (and a mandatory phrase without field validation)
    await page.getByTestId("calibracion-aprobar").click();
    const confirm = page.getByTestId("calibracion-confirmar");
    await expect(page.getByTestId("calibracion-confirmacion")).toContainText("reemplaza el modelo activo");
    if (detail.requires_phrase) {
      await expect(page.getByTestId("calibracion-confirmacion")).toContainText("no está validado contra mediciones de campo");
      await expect(confirm).toBeDisabled();
      await page.getByTestId("calibracion-frase").fill("si");
      await expect(confirm).toBeDisabled();
    }
    // E0a: without the password it cannot be approved
    if (detail.requires_phrase) await page.getByTestId("calibracion-frase").fill(detail.confirmation_phrase!);
    await expect(confirm).toBeDisabled();
    await page.getByTestId("calibracion-password").fill("clave-errada-e2e");
    await expect(confirm).toBeEnabled();
    if (!approveForReal) {
      await page.getByRole("button", { name: "Cancelar" }).click();
      await expect(page.getByTestId("calibracion-aprobar")).toBeVisible();
      return;
    }
    await confirm.click();
    await expect(page.getByTestId("calibracion-confirmacion").getByRole("alert")).toContainText("Contraseña incorrecta");
    await page.getByTestId("calibracion-password").fill(PASS);
    await confirm.click();
    await expect(cmp).toContainText("Aprobada por", { timeout: 30_000 });
    // 4. Version history: the candidate is the active model
    await expect(page.getByTestId("calibracion-versiones")).toContainText(`Calibración ${id}`);
    await expect(page.getByTestId("calibracion-versiones")).toContainText("activa");
    await expect(page.getByTestId("calibracion-versiones")).not.toContainText("Sin modelo");
    const versions = await api<{ active_since_calibration: number | null }>(page, `/calibrations/versions?network_id=${cerete!.id}`);
    expect(versions.active_since_calibration).toBe(id);
  });

  test("17. visita de campo → plan desde la oficina → PDF → enlace de solo lectura → lecturas en /campo → cierre con confianza", async ({ page, browser }) => {
    test.setTimeout(180_000);
    await login(page, "/visits");
    await expect((await openLauncher(page)).getByRole("menuitem", { name: "Visitas" }))
      .toHaveAttribute("aria-current", "page");
    await page.keyboard.press("Escape");

    // Visit planned 3 h ago (Colombia time): the stored hourly simulation covers that hour, so the
    // readings are compared and can rise to N3.
    const threeHoursAgo = new Date(Date.now() - 3 * 3600e3);
    const enColombia = threeHoursAgo.toLocaleString("sv-SE", { timeZone: "America/Bogota" }).slice(0, 16).replace(" ", "T");
    const name = `E2E visita ${Date.now()}`;

    await page.getByRole("button", { name: "Nuevo plan" }).click();
    await page.fill("#plan-nombre", name);
    await page.fill("#plan-fecha", enColombia);
    const suggestions = page.getByTestId("sugerencias");
    await expect(suggestions.locator("li").first()).toBeVisible();
    // Each suggestion explains why it is measured
    await expect(suggestions.locator("li").first()).toContainText(/Confianza|Auditoría|Alerta|Cierre/);
    // Leave only 3 points: untick the rest
    const checkboxes = suggestions.locator('input[type="checkbox"]');
    const n = await checkboxes.count();
    for (let i = 3; i < n; i++) {
      if (await checkboxes.nth(i).isChecked()) await checkboxes.nth(i).uncheck();
    }
    await page.getByRole("button", { name: /Crear plan con 3 puntos/ }).click();

    const detail = page.getByTestId("detalle-plan");
    await expect(detail).toContainText(name);
    await expect(detail.getByTestId("punto-plan")).toHaveCount(3);
    // Expected pressure simulated at the visit time (or the honest notice if there is none)
    await expect(detail.getByTestId("estado-simulacion")).toContainText(/Presión esperada: modelo activo a las|Sin simulación para esa hora/, { timeout: 120_000 });

    // Printable sheet with QR: it creates the read-only link
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Imprimir hoja (PDF)" }).click(),
    ]);
    expect(download.suggestedFilename()).toMatch(/^plan_visita_\d+\.pdf$/);
    const path = await download.path();
    const fs = await import("node:fs");
    expect(fs.readFileSync(path!).subarray(0, 5).toString()).toBe("%PDF-");
    const url = await page.getByTestId("enlace-url").inputValue();
    expect(url).toMatch(/\/visit#t=[\w-]{40,}$/);
    await expect(page.getByTestId("enlaces")).toContainText(/vence/);

    // The link in a browser WITHOUT a session: only that plan, read-only, without other screens
    const anonymous = await browser.newContext();
    const cel = await anonymous.newPage();
    await cel.goto(`/visit${new URL(url).hash}`);
    await expect(cel.getByTestId("visita-publica")).toContainText(name);
    await expect(cel.getByTestId("visita-punto")).toHaveCount(3);
    expect(await cel.locator('a[href^="/"]').count()).toBe(0);
    const noSession = await cel.request.get(`${API}/api/v1/visits/plans?network_id=1`);
    expect(noSession.status()).toBe(401);
    await anonymous.close();

    // Readings against the plan in /field (two of three points)
    await page.getByTestId("ir-a-campo").click();
    await page.waitForURL(/\/field\?network=\d+&plan=\d+/);
    const points = page.getByTestId("campo-plan-punto");
    await expect(points).toHaveCount(3);
    const d = new Date(Date.now() - 3 * 3600e3);
    d.setMinutes(10, 0, 0);
    const localDate = inColombiaTime(d);
    for (const i of [0, 1]) {
      await points.nth(i).click();
      await page.fill("#campo-presion", i === 0 ? "15,5" : "17");
      await page.fill("#campo-fecha", localDate);
      await page.fill("#campo-instrumento", "E2E-MAN");
      await page.getByRole("button", { name: "Registrar y comparar" }).click();
      await expect(page.getByTestId("resultado-puntual")).toBeVisible();
      await expect(page.getByTestId("campo-plan-cobertura")).toContainText(`Cubiertos ${i + 1} de 3`);
    }

    // Closing: what was covered, what is pending and the change in confidence
    await page.goto("/visits");
    const value = await page.locator("#plan-elegido option", { hasText: name }).getAttribute("value");
    await page.locator("#plan-elegido").selectOption(value!);
    await expect(page.getByTestId("cobertura")).toContainText("Cubiertos 2 de 3");
    await page.getByRole("button", { name: "Cerrar plan" }).click();
    await page.getByRole("button", { name: "Cerrar con pendientes" }).click();
    const summary = page.getByTestId("resumen-cierre");
    await expect(summary).toBeVisible();
    await expect(summary).toContainText("Cubiertos");
    await expect(summary).toContainText(/2\s*de 3/);
    await expect(summary).toContainText("Nodos que pasaron a N3");
    await expect(summary).toContainText("Red en N3");
    await expect(summary).toContainText("▲ Cerrado con 1 puntos sin lectura");
    await expect(page.getByTestId("estado-plan")).toHaveText("Cerrado");
  });

  test("16. /docs y /openapi.json cerrados: sin sesión 401, rol ingeniero 403", async ({ page }) => {
    const noSession = await page.request.get(`${API}/openapi.json`);
    expect(noSession.status()).toBe(401);
    await login(page, "/map");
    for (const path of ["/docs", "/openapi.json", "/redoc"]) {
      const r = await page.request.get(`${API}${path}`);
      expect(r.status(), path).toBe(403);
    }
  });

  test("14. anomalías sin telemetría real → \"Sin datos de sensores\" y ninguna alerta de IA", async ({ page }) => {
    await login(page, "/stumpy");
    const status = await api<{ detection: { is_available: boolean } }>(page, "/ai/status?network_id=1");
    test.skip(status.detection.is_available, "La red 1 tiene telemetría de presión: este caso no aplica");
    await expect(page.getByTestId("ia-sin-sensores")).toContainText(
      "Sin datos de sensores: la detección requiere telemetría real",
      { timeout: 20_000 }
    );
    // No AI alert nor the false "Red Hidráulica Estable"
    const alerts = await api<{ total: number }>(page, "/alerts/?network_id=1&origin=ia_telemetria&is_active=true");
    expect(alerts.total).toBe(0);
    await expect(page.locator("body")).not.toContainText(/Red Hidráulica Estable|N-101|advertencia sobre 3,0/);
  });

  test("6. API caída → no se abre la plataforma ni se muestran datos", async ({ page }) => {
    // Only /api: with frontend and API on the same origin (Caddy) the page keeps loading
    await page.route(`${API}/api/**`, (route) => route.abort("connectionrefused"));
    await page.goto("/remote-control");
    const alert = page.getByRole("alert").filter({ hasText: "No fue posible verificar la sesión" });
    await expect(alert).toBeVisible();
    await expect(alert).toContainText("Sin conexión con el motor");
    await expect(page.getByTestId("valve-control")).toHaveCount(0);
  });
});
