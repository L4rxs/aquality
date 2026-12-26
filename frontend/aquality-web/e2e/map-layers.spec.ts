import path from "node:path";
import { test, expect, type Page, type Request } from "@playwright/test";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// 18. Capas del mapa (paso 0 de F9): cada pantalla con mapa se carga varias
// veces y en cada carga se comprueba que
//   - las capas esperadas existen (red y resultados de la pantalla);
//   - el orden es el determinista: red < resultados < símbolos (■/▲ y números);
//   - no hubo ninguna petición fallida (ERR_INSUFFICIENT_RESOURCES, teselas
//     4xx/5xx, etc.).
// Además deja en las anotaciones el número de peticiones por pantalla.
//
// Requisitos: los del resto de la suite (frontend, API, worker, Martin y una
// cuenta ingeniero en E2E_USER/E2E_PASSWORD). Si el mapa base de CARTO no es
// accesible desde el equipo de pruebas, E2E_MAPA_BASE_LOCAL=1 sirve un estilo
// vacío en su lugar (en el PC del usuario se prueba con el mapa real).
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const LOADS = Number(process.env.E2E_CARGAS_MAPA ?? "3");

const SLOTS = ["aq-ranura-red", "aq-ranura-resultados", "aq-ranura-simbolos", "aq-ranura-herramientas"];
const NETWORK_LAYERS = ["tuberias-casing-layer", "tuberias-core-layer", "nodos-junction-layer"];

type Network = { id: number; code: string; name: string };

test.beforeAll(() => {
  if (!USER || !PASS) throw new Error("Defina E2E_USER y E2E_PASSWORD (usuario admin/ingeniero real).");
});

async function prepareBaseMap(page: Page) {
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

async function login(page: Page, destination: string) {
  await page.goto(destination);
  // El guardia redirige a /login en el cliente: se espera el formulario
  await fillLogin(page, USER, PASS);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")));
}

async function api<T>(page: Page, path: string, init?: { method?: "POST"; data?: unknown }): Promise<T> {
  const res =
    init?.method === "POST"
      ? await page.request.post(`${API}/api/v1${path}`, { data: init.data })
      : await page.request.get(`${API}/api/v1${path}`);
  expect(res.ok(), `${init?.method ?? "GET"} ${path} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

/** Cuenta peticiones y fallos mientras dura una carga. */
function watchRequests(page: Page) {
  const total: string[] = [];
  const failed: string[] = [];
  const cancelled: string[] = [];
  const onReq = (r: Request) => total.push(r.url());
  const onFail = (r: Request) => {
    const error = r.failure()?.errorText ?? "fallo";
    // net::ERR_ABORTED es una cancelación del propio navegador: MapLibre cancela
    // las teselas que dejan de verse al mover la cámara, y la recarga del test
    // cancela las precargas de Next. Se informa aparte, no es un fallo. Todo lo
    // demás (ERR_INSUFFICIENT_RESOURCES, conexión rechazada…) sí lo es.
    if (error === "net::ERR_ABORTED") cancelled.push(r.url());
    else failed.push(`${error} ${r.url()}`);
  };
  const onResp = (r: import("@playwright/test").Response) => {
    // Teselas y API: un 4xx/5xx también es una petición fallida (salvo el 401
    // esperado de /auth/refresh antes de iniciar sesión, que no ocurre aquí)
    if (r.status() >= 400 && /\/(mvt_|tiles\/|api\/v1\/)/.test(r.url())) failed.push(`${r.status()} ${r.url()}`);
  };
  page.on("request", onReq);
  page.on("requestfailed", onFail);
  page.on("response", onResp);
  return {
    total,
    failed,
    cancelled,
    tiles: () => total.filter((u) => /\/mvt_network_(nodes|pipes)\//.test(u)).length,
    stop: () => {
      page.off("request", onReq);
      page.off("requestfailed", onFail);
      page.off("response", onResp);
    },
  };
}

/**
 * Espera a que el mapa tenga la red y quede quieto (sin teselas en vuelo).
 * No sirve el evento `idle` ni `loaded()`: con el flujo animado el mapa repinta
 * siempre y nunca ocurren. La prueba solo pasaba si el equipo era lento y el
 * vigilante de fluidez apagaba la animación.
 */
async function waitMap(page: Page) {
  await page.waitForFunction(
    (layers) => {
      const m = (window as unknown as {
        __aqMap?: { getLayer: (id: string) => unknown; isMoving: () => boolean; areTilesLoaded: () => boolean };
      }).__aqMap;
      return !!m && layers.every((c: string) => !!m.getLayer(c)) && !m.isMoving() && m.areTilesLoaded();
    },
    NETWORK_LAYERS,
    { timeout: 60_000 }
  );
}

/** Ids de las capas del estilo, de abajo hacia arriba. */
async function layersOrder(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    (window as unknown as { __aqMap: { getStyle: () => { layers: Array<{ id: string }> } } }).__aqMap
      .getStyle()
      .layers.map((l) => l.id)
  );
}

/** Comprueba el orden red < resultados < símbolos para las capas de una pantalla. */
function checkOrder(sortOrder: string[], results: string[], symbols: string[]) {
  const pos = (id: string) => {
    const i = sortOrder.indexOf(id);
    expect(i, `Falta la capa ${id} en el mapa`).toBeGreaterThanOrEqual(0);
    return i;
  };
  const [rNetwork, rRes, rSim, rHer] = SLOTS.map(pos);
  expect(rNetwork < rRes && rRes < rSim && rSim < rHer, `Ranuras fuera de orden: ${sortOrder.join(", ")}`).toBeTruthy();
  for (const c of NETWORK_LAYERS) expect(pos(c), `${c} debe ir en el grupo de la red`).toBeLessThan(rNetwork);
  for (const c of results) {
    expect(pos(c), `${c} debe ir encima de la red`).toBeGreaterThan(rNetwork);
    expect(pos(c), `${c} debe ir debajo de los símbolos`).toBeLessThan(rRes);
  }
  for (const c of symbols) {
    expect(pos(c), `${c} debe ir encima de los resultados`).toBeGreaterThan(rRes);
    expect(pos(c), `${c} debe ir en el grupo de símbolos`).toBeLessThan(rSim);
  }
}

async function chooseNetwork(page: Page, network: Network) {
  const bar = page.getByRole("button", { name: "Seleccionar red hidráulica" });
  await bar.click();
  await page.getByRole("menuitem", { name: network.name, exact: true }).click();
  await expect(bar).toContainText(network.name);
}

/** Cuántas entidades de una capa se dibujan ahora en pantalla. */
async function drawn(page: Page, layer: string): Promise<number> {
  return page.evaluate(
    (c) =>
      (window as unknown as { __aqMap: { queryRenderedFeatures: (o: { layers: string[] }) => unknown[] } }).__aqMap
        .queryRenderedFeatures({ layers: [c] }).length,
    layer
  );
}

test.describe("18. capas del mapa: orden determinista y sin peticiones fallidas", () => {
  test.describe.configure({ mode: "serial" });

  test("18a. /mapa: red y ■/▲ de presión de la misma fuente que el panel", async ({ page }) => {
    test.setTimeout(180_000);
    await prepareBaseMap(page);
    await login(page, "/map");
    const networks = await api<Network[]>(page, "/networks/");
    const network = networks.find((r) => r.code === "cerete") ?? networks[0];
    await chooseNetwork(page, network);
    const status = await api<{ below_minimum: { count: number | null; evaluated: number | null; nodes: Array<{ node_id: string }> } }>(
      page,
      `/network-elements/pressure-status?network_id=${network.id}`
    );

    for (let i = 1; i <= LOADS; i++) {
      const v = watchRequests(page);
      await page.reload();
      await waitMap(page);
      await page.waitForTimeout(1500);
      checkOrder(await layersOrder(page), [], []);
      // El panel cuenta los mismos nodos que marca el mapa
      const count = page.getByTestId("conteo-bajo-minimo");
      if (status.below_minimum.count != null && status.below_minimum.count > 0) {
        await expect(count).toContainText(String(status.below_minimum.count));
        const shape = JSON.stringify(
          await page.evaluate(() =>
            (window as unknown as { __aqMap: { getLayoutProperty: (l: string, p: string) => unknown } }).__aqMap
              .getLayoutProperty("nodos-junction-layer", "icon-image")
          )
        );
        expect(shape).toContain(status.below_minimum.nodes[0].node_id);
        await expect(page.getByTestId("alertas-presion")).toBeVisible();
        await expect(page.getByTestId("status-bar")).not.toContainText("Sin alarmas");
      }
      v.stop();
      test.info().annotations.push({ type: `/mapa carga ${i}`, description: `${v.total.length} peticiones, ${v.tiles()} teselas, ${v.cancelled.length} canceladas` });
      expect(v.failed, v.failed.join("\n")).toEqual([]);
    }
  });

  test("18b. /watermain: tubería y ■/▲ del cierre encima de la red", async ({ page }) => {
    test.setTimeout(300_000);
    await prepareBaseMap(page);
    await login(page, "/watermain");
    const networks = await api<Network[]>(page, "/networks/");
    const network = networks.find((r) => r.code === "cerete") ?? networks[0];
    await chooseNetwork(page, network);
    const pipes = await api<{ features: Array<{ properties: { id: string } }> }>(page, `/scenarios/shutdown/pipes?network_id=${network.id}`);
    const ids = pipes.features.map((f) => f.properties.id);
    const pipe = ids.includes("P_MATRIZ_02") ? "P_MATRIZ_02" : ids[0];

    for (let i = 1; i <= LOADS; i++) {
      const v = watchRequests(page);
      await page.reload();
      await waitMap(page);
      await page.getByTestId("shutdown-selector").selectOption(pipe);
      await expect(page.getByTestId("cierre-resultado")).toBeVisible({ timeout: 90_000 });
      await page.waitForFunction(() =>
        !!(window as unknown as { __aqMap: { getLayer: (id: string) => unknown } }).__aqMap.getLayer("cierre-nodos-formas")
      );
      checkOrder(await layersOrder(page), ["cierre-tubo", "cierre-elementos", "cierre-nodos-caida"], ["cierre-nodos-formas"]);
      v.stop();
      test.info().annotations.push({ type: `/watermain carga ${i}`, description: `${v.total.length} peticiones, ${v.tiles()} teselas, ${v.cancelled.length} canceladas` });
      expect(v.failed, v.failed.join("\n")).toEqual([]);
      // Pendiente de F24a (F24b): sin la geometría de toda la red; hasta la z13 la red
      // se dibuja con teselas `all=1` y la geometría solo viaja para lo que se dibuja.
      const shutdown = v.total.filter((u) => u.includes("/scenarios/shutdown/pipes"));
      expect(shutdown.filter((u) => u.includes("geometria=true") && !u.includes("ids=")), shutdown.join("\n")).toEqual([]);
      const networkSource = await page.evaluate(() =>
        (window as unknown as { __aqMap: { getSource: (id: string) => { tiles?: string[] } | undefined } }).__aqMap
          .getSource("cierre-red-completa")?.tiles?.[0] ?? "");
      expect(networkSource).toMatch(/mvt_network_pipes\/.*[?&]network=\d+.*&all=1/);
    }
  });

  test("18c. /calibrations: nodos ajustados encima de la red", async ({ page }) => {
    test.setTimeout(300_000);
    await prepareBaseMap(page);
    await login(page, "/calibrations");
    const networks = await api<Network[]>(page, "/networks/");
    const network = networks.find((r) => r.code === "cerete");
    test.skip(!network, "El backend no tiene la red cerete (el CSV de prueba es de Cereté)");
    await chooseNetwork(page, network!);
    const history = await api<{ calibrations?: Array<{ id: number; adjusted_nodes: number | null }> }>(
      page,
      `/calibrations/history?network_id=${network!.id}`
    );
    if (!(history.calibrations ?? []).some((c) => (c.adjusted_nodes ?? 0) > 0)) {
      // Sin una calibración con nodos ajustados: se crea una con el CSV de prueba (no se aprueba)
      await page.getByTestId("calibracion-csv").setInputFiles(path.join(__dirname, "fixtures", "billing_test.csv"));
      await page.getByRole("button", { name: "Subir y calibrar" }).click();
      await expect(page.getByTestId("calibracion-tarea-fin")).toBeVisible({ timeout: 150_000 });
    }

    for (let i = 1; i <= LOADS; i++) {
      const v = watchRequests(page);
      await page.reload();
      await waitMap(page);
      await expect(page.getByTestId("calibracion-nodos").locator("tbody tr").first()).toBeVisible({ timeout: 30_000 });
      await page.waitForFunction(() =>
        !!(window as unknown as { __aqMap: { getLayer: (id: string) => unknown } }).__aqMap.getLayer("calibracion-nodos-ajustados")
      );
      checkOrder(await layersOrder(page), ["calibracion-nodos-ajustados"], ["calibracion-nodos-limitados"]);
      v.stop();
      test.info().annotations.push({ type: `/calibrations carga ${i}`, description: `${v.total.length} peticiones, ${v.tiles()} teselas, ${v.cancelled.length} canceladas` });
      expect(v.failed, v.failed.join("\n")).toEqual([]);
    }
  });

  test("18d. /visits: puntos numerados como en la tabla, encuadrados, y vista previa antes de crear", async ({ page }) => {
    test.setTimeout(300_000);
    await prepareBaseMap(page);
    await login(page, "/visits");
    const networks = await api<Network[]>(page, "/networks/");
    const network = networks.find((r) => r.code === "cerete") ?? networks[0];
    await chooseNetwork(page, network);

    // Plan de 3 puntos sugeridos, creado por la API (se cierra al final)
    const sug = await api<{ suggestions: Array<{ node_id: string }> }>(page, `/visits/suggestions?network_id=${network.id}`);
    test.skip(sug.suggestions.length < 3, "La red no tiene 3 sugerencias");
    const plan = await api<{ id: number; points: Array<{ number: number; node_id: string }> }>(page, "/visits/plans", {
      method: "POST",
      data: {
        network_id: network.id,
        name: `E2E capas ${Date.now()}`,
        visit_date: new Date(Date.now() + 86_400_000).toISOString(),
        nodes: sug.suggestions.slice(0, 3).map((s) => s.node_id),
      },
    });

    try {
      for (let i = 1; i <= LOADS; i++) {
        const v = watchRequests(page);
        await page.reload();
        await waitMap(page);
        await page.selectOption("#plan-elegido", String(plan.id));
        await expect(page.getByTestId("punto-plan")).toHaveCount(3);
        await page.waitForFunction(() =>
          !!(window as unknown as { __aqMap: { getLayer: (id: string) => unknown } }).__aqMap.getLayer("visitas-puntos-numero")
        );
        checkOrder(await layersOrder(page), ["visitas-puntos-sin-elegir"], ["visitas-puntos-numero"]);
        // Encuadre: los 3 puntos numerados se dibujan en pantalla
        await expect.poll(() => drawn(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBe(3);
        // Mismos números que la tabla
        const numbers = await page.getByTestId("punto-plan").locator("td:first-child").allInnerTexts();
        expect(numbers.map((n) => n.trim())).toEqual(["1", "2", "3"]);
        v.stop();
        test.info().annotations.push({ type: `/visits carga ${i}`, description: `${v.total.length} peticiones, ${v.tiles()} teselas, ${v.cancelled.length} canceladas` });
        expect(v.failed, v.failed.join("\n")).toEqual([]);
      }

      // Una lista de redes que llega tarde (o se refresca) no se lleva el mapa a otra parte
      await page.route("**/api/v1/networks/", async (path) => {
        await new Promise((r) => setTimeout(r, 4000));
        await path.continue().catch(() => {});
      });
      const lateNetworks = page.waitForResponse((r) => r.url().endsWith("/api/v1/networks/") && r.ok());
      await page.reload();
      await waitMap(page);
      await page.selectOption("#plan-elegido", String(plan.id));
      await expect.poll(() => drawn(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBe(3);
      await lateNetworks;
      await page.waitForTimeout(2500); // lo que duraría el vuelo a la red (1,5 s) y algo más
      expect(await drawn(page, "visitas-puntos-numero")).toBe(3);
      await page.unroute("**/api/v1/networks/");

      // Antes de crear un plan, las sugerencias ya están en el mapa (las elegidas numeradas)
      await page.getByRole("button", { name: "Nuevo plan" }).click();
      await expect(page.getByTestId("sugerencias").locator("li").first()).toBeVisible();
      await expect.poll(() => drawn(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBeGreaterThan(0);
      await expect(page.getByTestId("numero-previo").first()).toHaveText("1");
      await page.getByRole("button", { name: "Cancelar" }).click();
    } finally {
      await api(page, `/visits/plans/${plan.id}/close`, { method: "POST", data: { confirm_pending: true } });
    }
  });
});
