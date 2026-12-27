import path from "node:path";
import { test, expect, type Page, type Request } from "@playwright/test";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// 18. Map layers (step 0 of F9): each screen with a map is loaded several times and each load
//     checks that
//   - the expected layers exist (network and results of the screen);
//   - the order is the deterministic one: network < results < symbols (■/▲ and numbers);
//   - there was no failed request (ERR_INSUFFICIENT_RESOURCES, 4xx/5xx tiles, etc.).
// It also leaves the number of requests per screen in the annotations.
//
// Requirements: those of the rest of the suite (frontend, API, worker and an engineer
// account in E2E_USER/E2E_PASSWORD). If the CARTO base map is not reachable from the test machine,
// E2E_MAPA_BASE_LOCAL=1 serves an empty style instead (the user's PC is tested with the real map).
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
  // The guard redirects to /login in the client: the form is awaited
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

/** Counts requests and failures during a load. */
function watchRequests(page: Page) {
  const total: string[] = [];
  const failed: string[] = [];
  const cancelled: string[] = [];
  const onReq = (r: Request) => total.push(r.url());
  const onFail = (r: Request) => {
    const error = r.failure()?.errorText ?? "fallo";
    // net::ERR_ABORTED is a cancellation by the browser itself: MapLibre cancels the tiles that go
    // out of view when the camera moves, and the reload of the test cancels Next's preloads. It is
    // reported apart, it is not a failure. Everything else (ERR_INSUFFICIENT_RESOURCES, connection
    // refused…) is.
    if (error === "net::ERR_ABORTED") cancelled.push(r.url());
    else failed.push(`${error} ${r.url()}`);
  };
  const onResp = (r: import("@playwright/test").Response) => {
    // Tiles and API: a 4xx/5xx is also a failed request (except the expected 401 of /auth/refresh
    // before logging in, which does not happen here)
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
 * Waits for the map to have the network and be still (without tiles in flight). Neither the `idle`
 * event nor `loaded()` works: with the animated flow the map always repaints and they never happen.
 * The test only passed if the machine was slow and the smoothness watcher turned the animation off.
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

/** Ids of the layers of the style, from bottom to top. */
async function layersOrder(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    (window as unknown as { __aqMap: { getStyle: () => { layers: Array<{ id: string }> } } }).__aqMap
      .getStyle()
      .layers.map((l) => l.id)
  );
}

/** Checks the order network < results < symbols for the layers of a screen. */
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

/** How many features of a layer are drawn on screen now. */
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
      // The panel counts the same nodes the map marks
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
      // Pending from F24a (F24b): without the geometry of the whole network; up to z13 the network
      // is drawn with `all=1` tiles and the geometry only travels for what is drawn.
      const shutdown = v.total.filter((u) => u.includes("/scenarios/shutdown/pipes"));
      expect(shutdown.filter((u) => u.includes("geometria=true") && !u.includes("ids=")), shutdown.join("\n")).toEqual([]);
      const networkSource = await page.evaluate(() =>
        (window as unknown as { __aqMap: { getSource: (id: string) => { tiles?: string[] } | undefined } }).__aqMap
          .getSource("cierre-red-completa")?.tiles?.[0] ?? "");
      expect(networkSource).toMatch(/mvt_network_pipes\/.*[?&]network=\d+.*&all=1/);
    }
  });

  test("18e. /scenarios: cada nodo de la capa delta en su ubicación real y con sus datos", async ({ page }) => {
    test.setTimeout(240_000);
    await prepareBaseMap(page);
    await login(page, "/scenarios");
    const networks = await api<Network[]>(page, "/networks/");
    const network = networks.find((r) => r.code === "cerete");
    test.skip(!network, "El backend no tiene la red cerete");
    const nodes = await api<{ features: Array<{ geometry: { coordinates: [number, number] }; properties: { id: string; type: string } }> }>(
      page, `/network-elements/nodes?network_id=${network!.id}&limit=500`
    );
    const junction = nodes.features.find((f) => f.properties.type === "junction")!;
    const { id } = await api<{ id: number }>(page, "/scenarios", {
      method: "POST",
      data: {
        name: "E2E capa delta", network_code: "cerete",
        changes: [{ type: "agregar_demanda", element_id: junction.properties.id, parameters: { demand_ls: 5 } }],
      },
    });
    try {
      await api(page, `/scenarios/${id}/simulate`, { method: "POST" });
      type Result = { node_id: string; lat: number | null; lon: number | null; elevation: number | null };
      let results: Result[] = [];
      await expect(async () => {
        const d = await api<{ status: string; results: Result[] | null }>(page, `/scenarios/${id}`);
        expect(d.status).toBe("completado");
        results = d.results ?? [];
      }).toPass({ timeout: 120_000 });

      await page.evaluate(([n, e]) => {
        sessionStorage.setItem("aq-map-store", JSON.stringify({ state: { selectedNetworkId: n }, version: 0 }));
        sessionStorage.setItem("aq-scenario-store", JSON.stringify({ state: { activeScenarioId: e }, version: 0 }));
      }, [network!.id, id]);
      await page.reload();
      await waitMap(page);
      await page.getByRole("button", { name: "Visualizar Capa Delta en Mapa" }).click();
      const drawn = () => page.evaluate(() => {
        const map = (window as unknown as { __aqMap: { getStyle: () => { sources: Record<string, { data?: unknown }> } } }).__aqMap;
        const data = map.getStyle().sources["delta-nodos"]?.data as
          { features: Array<{ properties: { id: string }; geometry: { coordinates: [number, number] } }> } | undefined;
        return data?.features.map((f) => ({ id: f.properties.id, at: f.geometry.coordinates })) ?? [];
      });
      await expect.poll(async () => (await drawn()).length).toBe(results.filter((r) => r.lat !== null).length);
      const points = await drawn();
      expect(points.length).toBeGreaterThan(3);
      expect(new Set(points.map((p) => p.id)).size).toBe(points.length);
      const real = new Map(nodes.features.map((f) => [f.properties.id, f.geometry.coordinates]));
      for (const p of points) {
        expect(p.at[0]).toBeCloseTo(real.get(p.id)![0], 6);
        expect(p.at[1]).toBeCloseTo(real.get(p.id)![1], 6);
      }
    } finally {
      await page.request.delete(`${API}/api/v1/scenarios/${id}`);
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
      // Without a calibration with adjusted nodes: one is created with the test CSV (it is not
      // approved)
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

    // Plan of 3 suggested points, created through the API (it is closed at the end)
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
        // Framing: the 3 numbered points are drawn on screen
        await expect.poll(() => drawn(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBe(3);
        // Same numbers as the table
        const numbers = await page.getByTestId("punto-plan").locator("td:first-child").allInnerTexts();
        expect(numbers.map((n) => n.trim())).toEqual(["1", "2", "3"]);
        v.stop();
        test.info().annotations.push({ type: `/visits carga ${i}`, description: `${v.total.length} peticiones, ${v.tiles()} teselas, ${v.cancelled.length} canceladas` });
        expect(v.failed, v.failed.join("\n")).toEqual([]);
      }

      // A list of networks that arrives late (or is refreshed) does not take the map elsewhere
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
      await page.waitForTimeout(2500); // what the flight to the network would last (1.5 s) and a little more
      expect(await drawn(page, "visitas-puntos-numero")).toBe(3);
      await page.unroute("**/api/v1/networks/");

      // Before creating a plan, the suggestions are already on the map (the chosen ones numbered)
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
