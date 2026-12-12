import { test, expect, type Page } from "@playwright/test";
import { llenarLogin } from "./apoyo/login";

// ─────────────────────────────────────────────────────────────────────────────
// 19. Cartografía de la red (F24a)
//   19a. Memoria de /mapa (D-F11-5): JSHeapUsedSize por CDP (tras recolectar
//        basura) antes y después de zoom y desplazamiento repetidos. No debe
//        crecer sin límite: el crecimiento total queda bajo E2E_MEMORIA_MAX_MB y
//        la última parte de la serie es plana (caché de teselas acotada, sin
//        GeoJSON completo de la red, capas de flujo sin fuentes duplicadas).
//   19b. Flujo animado o, si el equipo no lo sostiene a ≥ 50 fps, flechas fijas;
//        con prefers-reduced-motion, siempre flechas fijas.
//   19c. Leyenda automática de 8 líneas como máximo, con las familias plegadas.
//   19d. Atribución © OpenStreetMap © CARTO visible en todas las pantallas con mapa.
//
// Requisitos: los del resto de la suite (frontend, API, Martin y una cuenta en
// E2E_USER/E2E_PASSWORD). E2E_RED_DEMO elige la red por su nombre (por defecto,
// la que diga "demostración"). E2E_MAPA_BASE_LOCAL=1 sirve un mapa base vacío
// si CARTO no es accesible. Solo Chromium (CDP).
// ─────────────────────────────────────────────────────────────────────────────

const API = process.env.E2E_API_URL ?? "http://localhost:8000";
const USER = process.env.E2E_USER ?? "";
const PASS = process.env.E2E_PASSWORD ?? "";
const CICLOS = Number(process.env.E2E_CICLOS_MEMORIA ?? "20");
const MAX_CRECIMIENTO_MB = Number(process.env.E2E_MEMORIA_MAX_MB ?? "10");
/** Variación máxima entre las dos últimas muestras: la serie ya es plana. */
const MAX_FINAL_MB = Number(process.env.E2E_MEMORIA_MAX_FINAL_MB ?? "2.5");

type Red = { id: number; codigo: string; nombre: string; centro?: [number, number] | null };
type Mapa = {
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
  await llenarLogin(page, USER, PASS);
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
}

async function redDemo(page: Page): Promise<Red> {
  const res = await page.request.get(`${API}/api/v1/redes/`);
  expect(res.ok()).toBeTruthy();
  const redes = (await res.json()) as Red[];
  const pedida = process.env.E2E_RED_DEMO;
  const red =
    (pedida && redes.find((r) => r.nombre === pedida)) ||
    redes.find((r) => /demostraci[oó]n/i.test(r.nombre)) ||
    redes.find((r) => r.codigo === "cerete") ||
    redes[0];
  expect(red, "No hay redes visibles para el usuario de pruebas").toBeTruthy();
  return red;
}

async function elegirRed(page: Page, red: Red) {
  const barra = page.getByRole("button", { name: "Seleccionar red hidráulica" });
  await barra.click();
  await page.getByRole("menuitem", { name: red.nombre, exact: true }).click();
  await expect(barra).toContainText(red.nombre);
  await page.waitForFunction(() => !!(window as unknown as { __aqMapa?: Mapa }).__aqMapa?.getSource("nodos"), null, {
    timeout: 60_000,
  });
}

const tesela = (page: Page) =>
  page
    .waitForFunction(() => (window as unknown as { __aqMapa: Mapa }).__aqMapa.areTilesLoaded(), null, { timeout: 30_000 })
    .catch(() => undefined);

/**
 * Lleva la cámara a un punto con red a un zoom. Antes espera a que termine el
 * vuelo de la selección y elige un vértice de una tubería ya cargada: el centro
 * del encuadre (o el `centro` de la API, centro de la bbox) puede caer en un
 * hueco sin red y entonces la leyenda queda vacía, con razón (19c fallaba así).
 */
async function irARed(page: Page, red: Red, zoom: number) {
  await page.waitForFunction(() => !(window as unknown as { __aqMapa: Mapa }).__aqMapa.isMoving(), null, { timeout: 30_000 });
  await tesela(page);
  await page.evaluate(
    ([centro, z]) => {
      const m = (window as unknown as { __aqMapa: Mapa }).__aqMapa;
      const tubos = m.querySourceFeatures("tuberias", { sourceLayer: "mvt_tuberias" });
      const linea = tubos.find((f) => f.geometry.type === "LineString")?.geometry as GeoJSON.LineString | undefined;
      const punto = linea?.coordinates[Math.floor(linea.coordinates.length / 2)];
      const c = punto ?? centro ?? [m.getCenter().lng, m.getCenter().lat];
      m.jumpTo({ center: c as [number, number], zoom: z as number });
    },
    [red.centro ?? null, zoom] as const
  );
}

test.describe("19. cartografía de la red (F24a)", () => {
  test.describe.configure({ mode: "serial" });

  test("19a. memoria de /mapa acotada con zoom y desplazamiento repetidos", async ({ page, browserName }) => {
    test.skip(browserName !== "chromium", "JSHeapUsedSize se lee por CDP (solo Chromium)");
    test.setTimeout(420_000);
    await prepararMapaBase(page);
    await login(page, "/mapa");
    const red = await redDemo(page);
    await elegirRed(page, red);
    const cdp = await page.context().newCDPSession(page);
    await cdp.send("Performance.enable");
    const heap = async () => {
      await cdp.send("HeapProfiler.collectGarbage");
      await page.waitForTimeout(300);
      await cdp.send("HeapProfiler.collectGarbage");
      const { metrics } = await cdp.send("Performance.getMetrics");
      return (metrics.find((m) => m.name === "JSHeapUsedSize")?.value ?? 0) / 1048576;
    };
    await irARed(page, red, 16);
    await tesela(page);
    const centro = await page.evaluate(() => {
      const c = (window as unknown as { __aqMapa: Mapa }).__aqMapa.getCenter();
      return [c.lng, c.lat] as [number, number];
    });
    const ciclo = async (i: number) => {
      await page.evaluate(
        ([c, i]) => {
          const d = 0.004 * ((i % 4) - 1.5);
          (window as unknown as { __aqMapa: Mapa }).__aqMapa.jumpTo({ center: [c[0] + d, c[1] - d], zoom: 13 + (i % 5) });
        },
        [centro, i] as const
      );
      await page.waitForTimeout(250);
      await tesela(page);
      await page.evaluate(([c]) => (window as unknown as { __aqMapa: Mapa }).__aqMapa.jumpTo({ center: c, zoom: 16 }), [centro] as const);
      await page.waitForTimeout(250);
      await tesela(page);
    };
    // Calentamiento: primera carga de teselas, iconos y glifos
    for (let i = 0; i < 3; i++) await ciclo(i);
    const inicio = await heap();
    const serie: number[] = [];
    const cada = Math.max(1, Math.floor(CICLOS / 5));
    for (let i = 0; i < CICLOS; i++) {
      await ciclo(i);
      if ((i + 1) % cada === 0) serie.push(await heap());
    }
    const fin = serie[serie.length - 1];
    const mb = (v: number) => v.toFixed(1);
    test.info().annotations.push({
      type: "memoria",
      description: `${red.nombre}: ${mb(inicio)} MB → ${serie.map(mb).join(" → ")} MB en ${CICLOS} ciclos`,
    });
    expect(fin - inicio, `La memoria creció ${mb(fin - inicio)} MB (máximo ${MAX_CRECIMIENTO_MB})`).toBeLessThan(MAX_CRECIMIENTO_MB);
    const [penultima, ultima] = serie.slice(-2);
    expect(Math.abs(ultima - penultima), "La memoria sigue creciendo al final de la serie").toBeLessThan(MAX_FINAL_MB);
  });

  /** Espera a que el mapa publique `dataset.aqFlujo` y a que las capas coincidan con ese estado. */
  async function esperarFlujo(page: Page) {
    await page.waitForFunction(
      () => {
        const m = (window as unknown as { __aqMapa?: Mapa }).__aqMapa;
        const e = document.documentElement.dataset.aqFlujo;
        if (!m || !e || e === "apagado" || !m.getLayer("flujo-flechas") || !m.getLayer("flujo-pos-1-f0")) return false;
        const flechas = m.getLayoutProperty("flujo-flechas", "visibility");
        const raya = m.getLayoutProperty("flujo-pos-1-f0", "visibility");
        return e === "animado" ? flechas === "none" && raya === "visible" : flechas === "visible" && raya === "none";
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
      await prepararMapaBase(page);
      await login(page, "/mapa");
      const red = await redDemo(page);
      await elegirRed(page, red);
      await irARed(page, red, 16);
      await tesela(page);
      // F24d (D-M2b-5): el mapa publica dataset.aqFlujo al montar el efecto del flujo, que en un
      // equipo lento llega después de la primera tesela. Se espera a que lo publique y a que las
      // capas ya estén en el estado que dice (sin tiempos fijos).
      await esperarFlujo(page);
      const estado = await page.evaluate(() => document.documentElement.dataset.aqFlujo);
      if (reducedMotion === "reduce") {
        expect(estado).toBe("flechas-movimiento-reducido");
      } else {
        // Si el equipo no llega a 50 fps, el vigilante pasa a flechas fijas
        expect(["animado", "flechas-equipo-lento"]).toContain(estado);
      }
      const vis = await page.evaluate(() => {
        const m = (window as unknown as { __aqMapa: Mapa }).__aqMapa;
        return {
          estado: document.documentElement.dataset.aqFlujo,
          flechas: m.getLayoutProperty("flujo-flechas", "visibility"),
          raya: m.getLayoutProperty("flujo-pos-1-f0", "visibility"),
        };
      });
      if (vis.estado === "animado") {
        expect(vis.flechas).toBe("none");
        expect(vis.raya).toBe("visible");
      } else {
        expect(vis.flechas).toBe("visible");
        expect(vis.raya).toBe("none");
      }
      await ctx.close();
    }
  });

  test("19c. leyenda automática de 8 líneas como máximo, con familias plegadas", async ({ page }) => {
    await prepararMapaBase(page);
    await login(page, "/mapa");
    const red = await redDemo(page);
    await elegirRed(page, red);
    await irARed(page, red, 16);
    await tesela(page);
    const leyenda = page.getByTestId("leyenda-mapa");
    await expect(leyenda).toBeVisible({ timeout: 15_000 });
    const lineas = leyenda.locator(":scope > ul > li");
    expect(await lineas.count()).toBeLessThanOrEqual(8);
    // Una familia plegada se despliega y se vuelve a plegar
    const grupo = leyenda.locator(":scope > ul > li > button[aria-expanded]").first();
    if (await grupo.count()) {
      await grupo.click();
      await expect(grupo).toHaveAttribute("aria-expanded", "true");
      await grupo.click();
      await expect(grupo).toHaveAttribute("aria-expanded", "false");
    }
    // La leyenda se puede plegar entera
    await leyenda.getByRole("button", { name: "Leyenda" }).click();
    await expect(lineas).toHaveCount(0);
  });

  test("19d. atribución del mapa base visible en las pantallas con mapa", async ({ page }) => {
    await prepararMapaBase(page);
    await login(page, "/mapa");
    for (const ruta of ["/mapa", "/watermain", "/visitas", "/calibracion", "/auditoria"]) {
      await page.goto(ruta);
      await expect(page.getByText(/OpenStreetMap/).first(), `Sin atribución en ${ruta}`).toBeVisible({ timeout: 20_000 });
      await expect(page.getByText(/CARTO/).first(), `Sin atribución en ${ruta}`).toBeVisible();
    }
  });
});
