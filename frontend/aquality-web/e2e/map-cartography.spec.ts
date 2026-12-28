import { test, expect, type Page } from "@playwright/test";
import { fillLogin } from "./support/login";

// ─────────────────────────────────────────────────────────────────────────────
// 19. Network cartography (F24a)
//   19a. Memory of /map (D-F11-5): JSHeapUsedSize through CDP (after collecting garbage) before and
//        after repeated zoom and pan. It must not grow without limit: the total growth stays below
//        E2E_MEMORIA_MAX_MB and the last part of the series is flat (bounded tile cache, without
//        the full GeoJSON of the network, flow layers without duplicated sources).
//   19b. Animated flow or, if the machine does not sustain it at ≥ 50 fps, fixed arrows; with
//        prefers-reduced-motion, always fixed arrows.
//   19c. Automatic legend of 8 lines at most, with the families folded.
//   19d. © OpenStreetMap © CARTO attribution visible in every screen with a map.
//
// Requirements: those of the rest of the suite (frontend, API and an account in
// E2E_USER/E2E_PASSWORD). E2E_RED_DEMO chooses the network by its name (by default, the one that
// says "demostración"). E2E_MAPA_BASE_LOCAL=1 serves an empty base map if CARTO is not reachable.
// Chromium only (CDP).
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const CYCLES = Number(process.env.E2E_CICLOS_MEMORIA ?? "20");
const MAX_GROWTH_MB = Number(process.env.E2E_MEMORIA_MAX_MB ?? "10");
/** Maximum variation between the last two samples: the series is already flat. */
const MAX_FINAL_MB = Number(process.env.E2E_MEMORIA_MAX_FINAL_MB ?? "2.5");

type Network = { id: number; code: string; name: string; center?: [number, number] | null };
type TestMap = {
  getSource: (id: string) => unknown;
  getCenter: () => { lng: number; lat: number };
  jumpTo: (o: { center: [number, number]; zoom: number }) => void;
  areTilesLoaded: () => boolean;
  getLayer: (id: string) => unknown;
  getLayoutProperty: (l: string, p: string) => unknown;
  isMoving: () => boolean;
  querySourceFeatures: (s: string, o: { sourceLayer: string }) => Array<{ geometry: GeoJSON.Geometry }>;
};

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
  await fillLogin(page, USER, PASS);
  await page.waitForURL(new RegExp(destination.replace("/", "\\/")));
}

async function demoNetwork(page: Page): Promise<Network> {
  const res = await page.request.get(`${API}/api/v1/networks/`);
  expect(res.ok()).toBeTruthy();
  const networks = (await res.json()) as Network[];
  const requested = process.env.E2E_RED_DEMO;
  const network =
    (requested && networks.find((r) => r.name === requested)) ||
    networks.find((r) => /demostraci[oó]n/i.test(r.name)) ||
    networks.find((r) => r.code === "cerete") ||
    networks[0];
  expect(network, "No hay redes visibles para el usuario de pruebas").toBeTruthy();
  return network;
}

async function chooseNetwork(page: Page, network: Network) {
  const bar = page.getByRole("button", { name: "Seleccionar red hidráulica" });
  await bar.click();
  await page.getByRole("menuitem", { name: network.name, exact: true }).click();
  await expect(bar).toContainText(network.name);
  await page.waitForFunction(() => !!(window as unknown as { __aqMap?: TestMap }).__aqMap?.getSource("nodos"), null, {
    timeout: 60_000,
  });
}

const tile = (page: Page) =>
  page
    .waitForFunction(() => (window as unknown as { __aqMap: TestMap }).__aqMap.areTilesLoaded(), null, { timeout: 30_000 })
    .catch(() => undefined);

/**
 * Takes the camera to a point with network at a zoom. First it waits for the flight of the
 * selection to end and chooses a vertex of an already loaded pipe: the centre of the framing (or
 * the `center` of the API, centre of the bbox) may fall in a gap without network and then the
 * legend is empty, rightly so (19c used to fail like that).
 */
async function goToNetwork(page: Page, network: Network, zoom: number) {
  await page.waitForFunction(() => !(window as unknown as { __aqMap: TestMap }).__aqMap.isMoving(), null, { timeout: 30_000 });
  await tile(page);
  await page.evaluate(
    ([center, z]) => {
      const m = (window as unknown as { __aqMap: TestMap }).__aqMap;
      const pipes = m.querySourceFeatures("tuberias", { sourceLayer: "mvt_pipes" });
      const line = pipes.find((f) => f.geometry.type === "LineString")?.geometry as GeoJSON.LineString | undefined;
      const point = line?.coordinates[Math.floor(line.coordinates.length / 2)];
      const c = point ?? center ?? [m.getCenter().lng, m.getCenter().lat];
      m.jumpTo({ center: c as [number, number], zoom: z as number });
    },
    [network.center ?? null, zoom] as const
  );
}

test.describe("19. cartografía de la red (F24a)", () => {
  test.describe.configure({ mode: "serial" });

  test("19a. memoria de /mapa acotada con zoom y desplazamiento repetidos", async ({ page, browserName }) => {
    test.skip(browserName !== "chromium", "JSHeapUsedSize se lee por CDP (solo Chromium)");
    test.setTimeout(420_000);
    await prepareBaseMap(page);
    await login(page, "/map");
    const network = await demoNetwork(page);
    await chooseNetwork(page, network);
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Performance.enable");
    const heap = async () => {
      await cdp.send("HeapProfiler.collectGarbage");
      await page.waitForTimeout(300);
      await cdp.send("HeapProfiler.collectGarbage");
      const { metrics } = await cdp.send("Performance.getMetrics");
      return (metrics.find((m) => m.name === "JSHeapUsedSize")?.value ?? 0) / 1048576;
    };
    await goToNetwork(page, network, 16);
    await tile(page);
    const center = await page.evaluate(() => {
      const c = (window as unknown as { __aqMap: TestMap }).__aqMap.getCenter();
      return [c.lng, c.lat] as [number, number];
    });
    const cycle = async (i: number) => {
      await page.evaluate(
        ([c, i]) => {
          const d = 0.004 * ((i % 4) - 1.5);
          (window as unknown as { __aqMap: TestMap }).__aqMap.jumpTo({ center: [c[0] + d, c[1] - d], zoom: 13 + (i % 5) });
        },
        [center, i] as const
      );
      await page.waitForTimeout(250);
      await tile(page);
      await page.evaluate(([c]) => (window as unknown as { __aqMap: TestMap }).__aqMap.jumpTo({ center: c, zoom: 16 }), [center] as const);
      await page.waitForTimeout(250);
      await tile(page);
    };
    // Warm-up: first load of tiles, icons and glyphs
    for (let i = 0; i < 3; i++) await cycle(i);
    const start = await heap();
    const series: number[] = [];
    const each = Math.max(1, Math.floor(CYCLES / 5));
    for (let i = 0; i < CYCLES; i++) {
      await cycle(i);
      if ((i + 1) % each === 0) series.push(await heap());
    }
    const end = series[series.length - 1];
    const mb = (v: number) => v.toFixed(1);
    test.info().annotations.push({
      type: "memoria",
      description: `${network.name}: ${mb(start)} MB → ${series.map(mb).join(" → ")} MB en ${CYCLES} ciclos`,
    });
    expect(end - start, `La memoria creció ${mb(end - start)} MB (máximo ${MAX_GROWTH_MB})`).toBeLessThan(MAX_GROWTH_MB);
    const [penultimate, lastOne] = series.slice(-2);
    expect(Math.abs(lastOne - penultimate), "La memoria sigue creciendo al final de la serie").toBeLessThan(MAX_FINAL_MB);
  });

  /** Waits for the map to publish `dataset.aqFlow` and for the layers to match that state. */
  async function waitFlow(page: Page) {
    await page.waitForFunction(
      () => {
        const m = (window as unknown as { __aqMap?: TestMap }).__aqMap;
        const e = document.documentElement.dataset.aqFlow;
        if (!m || !e || e === "apagado" || !m.getLayer("flujo-flechas") || !m.getLayer("flujo-pos-1-f0")) return false;
        const arrows = m.getLayoutProperty("flujo-flechas", "visibility");
        const dash = m.getLayoutProperty("flujo-pos-1-f0", "visibility");
        return e === "animado" ? arrows === "none" && dash === "visible" : arrows === "visible" && dash === "none";
      },
      undefined,
      { timeout: 30_000 }
    );
  }

  test("19b. flujo animado o flechas fijas; con movimiento reducido, flechas", async ({ browser }) => {
    test.setTimeout(180_000);
    for (const reducedMotion of ["no-preference", "reduce"] as const) {
      const ctx = await browser.newContext({ reducedMotion, viewport: { width: 1280, height: 720 } });
      const page = await ctx.newPage();
      await prepareBaseMap(page);
      await login(page, "/map");
      const network = await demoNetwork(page);
      await chooseNetwork(page, network);
      await goToNetwork(page, network, 16);
      await tile(page);
      // F24d (D-M2b-5): the map publishes dataset.aqFlow when the flow effect mounts, which on a
      // slow machine comes after the first tile. It waits for the map to publish it and for the
      // layers to be in the state it says (without fixed times).
      await waitFlow(page);
      const status = await page.evaluate(() => document.documentElement.dataset.aqFlow);
      if (reducedMotion === "reduce") {
        expect(status).toBe("flechas-movimiento-reducido");
      } else {
        // If the machine does not reach 50 fps, the watcher switches to fixed arrows
        expect(["animado", "flechas-equipo-lento"]).toContain(status);
      }
      const vis = await page.evaluate(() => {
        const m = (window as unknown as { __aqMap: TestMap }).__aqMap;
        return {
          status: document.documentElement.dataset.aqFlow,
          arrows: m.getLayoutProperty("flujo-flechas", "visibility"),
          dash: m.getLayoutProperty("flujo-pos-1-f0", "visibility"),
        };
      });
      if (vis.status === "animado") {
        expect(vis.arrows).toBe("none");
        expect(vis.dash).toBe("visible");
      } else {
        expect(vis.arrows).toBe("visible");
        expect(vis.dash).toBe("none");
      }
      await ctx.close();
    }
  });

  test("19c. leyenda automática de 8 líneas como máximo, con familias plegadas", async ({ page }) => {
    // Fixed arrows from the start: on a slow machine the animation turns into arrows some seconds after
    // loading, and the family of the flow leaves the legend in the middle of the test
    await page.emulateMedia({ reducedMotion: "reduce" });
    await prepareBaseMap(page);
    await login(page, "/map");
    const network = await demoNetwork(page);
    await chooseNetwork(page, network);
    await goToNetwork(page, network, 16);
    await tile(page);
    const legend = page.getByTestId("leyenda-mapa");
    await expect(legend).toBeVisible({ timeout: 15_000 });
    const lines = legend.locator(":scope > ul > li");
    expect(await lines.count()).toBeLessThanOrEqual(8);
    // A folded family unfolds and folds again. By name, with the whole network on screen: "the first
    // one" can be another after a recalculation.
    await goToNetwork(page, network, 13);
    const group = legend.locator(":scope > ul > li > button[aria-expanded]").filter({ hasText: "Fuentes y bombeo" });
    await expect(group).toHaveAttribute("aria-expanded", "false", { timeout: 15_000 });
    await group.click();
    await expect(group).toHaveAttribute("aria-expanded", "true");
    await group.click();
    await expect(group).toHaveAttribute("aria-expanded", "false");
    // The whole legend can be folded
    await legend.getByRole("button", { name: "Leyenda" }).click();
    await expect(lines).toHaveCount(0);
  });

  test("19d. atribución del mapa base visible en las pantallas con mapa", async ({ page }) => {
    await prepareBaseMap(page);
    await login(page, "/map");
    for (const path of ["/map", "/watermain", "/visits", "/calibrations", "/audits"]) {
      await page.goto(path);
      await expect(page.getByText(/OpenStreetMap/).first(), `Sin atribución en ${path}`).toBeVisible({ timeout: 20_000 });
      await expect(page.getByText(/CARTO/).first(), `Sin atribución en ${path}`).toBeVisible();
    }
  });
});
