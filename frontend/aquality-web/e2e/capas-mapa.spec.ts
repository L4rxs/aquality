import path from "node:path";
import { test, expect, type Page, type Request } from "@playwright/test";
import { llenarLogin } from "./apoyo/login";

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
const CARGAS = Number(process.env.E2E_CARGAS_MAPA ?? "3");

const RANURAS = ["aq-ranura-red", "aq-ranura-resultados", "aq-ranura-simbolos", "aq-ranura-herramientas"];
const CAPAS_RED = ["tuberias-casing-layer", "tuberias-core-layer", "nodos-junction-layer"];

type Red = { id: number; codigo: string; nombre: string };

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
  // El guardia redirige a /login en el cliente: se espera el formulario
  await llenarLogin(page, USER, PASS);
  await page.waitForURL(new RegExp(destino.replace("/", "\\/")));
}

async function api<T>(page: Page, ruta: string, init?: { method?: "POST"; data?: unknown }): Promise<T> {
  const res =
    init?.method === "POST"
      ? await page.request.post(`${API}/api/v1${ruta}`, { data: init.data })
      : await page.request.get(`${API}/api/v1${ruta}`);
  expect(res.ok(), `${init?.method ?? "GET"} ${ruta} → ${res.status()}`).toBeTruthy();
  return (await res.json()) as T;
}

/** Cuenta peticiones y fallos mientras dura una carga. */
function vigilarPeticiones(page: Page) {
  const total: string[] = [];
  const fallidas: string[] = [];
  const canceladas: string[] = [];
  const onReq = (r: Request) => total.push(r.url());
  const onFail = (r: Request) => {
    const error = r.failure()?.errorText ?? "fallo";
    // net::ERR_ABORTED es una cancelación del propio navegador: MapLibre cancela
    // las teselas que dejan de verse al mover la cámara, y la recarga del test
    // cancela las precargas de Next. Se informa aparte, no es un fallo. Todo lo
    // demás (ERR_INSUFFICIENT_RESOURCES, conexión rechazada…) sí lo es.
    if (error === "net::ERR_ABORTED") canceladas.push(r.url());
    else fallidas.push(`${error} ${r.url()}`);
  };
  const onResp = (r: import("@playwright/test").Response) => {
    // Teselas y API: un 4xx/5xx también es una petición fallida (salvo el 401
    // esperado de /auth/refresh antes de iniciar sesión, que no ocurre aquí)
    if (r.status() >= 400 && /\/(mvt_|tiles\/|api\/v1\/)/.test(r.url())) fallidas.push(`${r.status()} ${r.url()}`);
  };
  page.on("request", onReq);
  page.on("requestfailed", onFail);
  page.on("response", onResp);
  return {
    total,
    fallidas,
    canceladas,
    teselas: () => total.filter((u) => /\/mvt_network_(nodes|pipes)\//.test(u)).length,
    parar: () => {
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
async function esperarMapa(page: Page) {
  await page.waitForFunction(
    (capas) => {
      const m = (window as unknown as {
        __aqMapa?: { getLayer: (id: string) => unknown; isMoving: () => boolean; areTilesLoaded: () => boolean };
      }).__aqMapa;
      return !!m && capas.every((c: string) => !!m.getLayer(c)) && !m.isMoving() && m.areTilesLoaded();
    },
    CAPAS_RED,
    { timeout: 60_000 }
  );
}

/** Ids de las capas del estilo, de abajo hacia arriba. */
async function ordenCapas(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    (window as unknown as { __aqMapa: { getStyle: () => { layers: Array<{ id: string }> } } }).__aqMapa
      .getStyle()
      .layers.map((l) => l.id)
  );
}

/** Comprueba el orden red < resultados < símbolos para las capas de una pantalla. */
function comprobarOrden(orden: string[], resultados: string[], simbolos: string[]) {
  const pos = (id: string) => {
    const i = orden.indexOf(id);
    expect(i, `Falta la capa ${id} en el mapa`).toBeGreaterThanOrEqual(0);
    return i;
  };
  const [rRed, rRes, rSim, rHer] = RANURAS.map(pos);
  expect(rRed < rRes && rRes < rSim && rSim < rHer, `Ranuras fuera de orden: ${orden.join(", ")}`).toBeTruthy();
  for (const c of CAPAS_RED) expect(pos(c), `${c} debe ir en el grupo de la red`).toBeLessThan(rRed);
  for (const c of resultados) {
    expect(pos(c), `${c} debe ir encima de la red`).toBeGreaterThan(rRed);
    expect(pos(c), `${c} debe ir debajo de los símbolos`).toBeLessThan(rRes);
  }
  for (const c of simbolos) {
    expect(pos(c), `${c} debe ir encima de los resultados`).toBeGreaterThan(rRes);
    expect(pos(c), `${c} debe ir en el grupo de símbolos`).toBeLessThan(rSim);
  }
}

async function elegirRed(page: Page, red: Red) {
  const barra = page.getByRole("button", { name: "Seleccionar red hidráulica" });
  await barra.click();
  await page.getByRole("menuitem", { name: red.nombre, exact: true }).click();
  await expect(barra).toContainText(red.nombre);
}

/** Cuántas entidades de una capa se dibujan ahora en pantalla. */
async function dibujadas(page: Page, capa: string): Promise<number> {
  return page.evaluate(
    (c) =>
      (window as unknown as { __aqMapa: { queryRenderedFeatures: (o: { layers: string[] }) => unknown[] } }).__aqMapa
        .queryRenderedFeatures({ layers: [c] }).length,
    capa
  );
}

test.describe("18. capas del mapa: orden determinista y sin peticiones fallidas", () => {
  test.describe.configure({ mode: "serial" });

  test("18a. /mapa: red y ■/▲ de presión de la misma fuente que el panel", async ({ page }) => {
    test.setTimeout(180_000);
    await prepararMapaBase(page);
    await login(page, "/mapa");
    const redes = await api<Red[]>(page, "/redes/");
    const red = redes.find((r) => r.codigo === "cerete") ?? redes[0];
    await elegirRed(page, red);
    const estado = await api<{ bajo_minimo: { conteo: number | null; evaluados: number | null; nodos: Array<{ nodo_id: string }> } }>(
      page,
      `/red/estado-presion?red_id=${red.id}`
    );

    for (let i = 1; i <= CARGAS; i++) {
      const v = vigilarPeticiones(page);
      await page.reload();
      await esperarMapa(page);
      await page.waitForTimeout(1500);
      comprobarOrden(await ordenCapas(page), [], []);
      // El panel cuenta los mismos nodos que marca el mapa
      const conteo = page.getByTestId("conteo-bajo-minimo");
      if (estado.bajo_minimo.conteo != null && estado.bajo_minimo.conteo > 0) {
        await expect(conteo).toContainText(String(estado.bajo_minimo.conteo));
        const forma = JSON.stringify(
          await page.evaluate(() =>
            (window as unknown as { __aqMapa: { getLayoutProperty: (l: string, p: string) => unknown } }).__aqMapa
              .getLayoutProperty("nodos-junction-layer", "icon-image")
          )
        );
        expect(forma).toContain(estado.bajo_minimo.nodos[0].nodo_id);
        await expect(page.getByTestId("alertas-presion")).toBeVisible();
        await expect(page.getByTestId("status-bar")).not.toContainText("Sin alarmas");
      }
      v.parar();
      test.info().annotations.push({ type: `/mapa carga ${i}`, description: `${v.total.length} peticiones, ${v.teselas()} teselas, ${v.canceladas.length} canceladas` });
      expect(v.fallidas, v.fallidas.join("\n")).toEqual([]);
    }
  });

  test("18b. /watermain: tubería y ■/▲ del cierre encima de la red", async ({ page }) => {
    test.setTimeout(300_000);
    await prepararMapaBase(page);
    await login(page, "/watermain");
    const redes = await api<Red[]>(page, "/redes/");
    const red = redes.find((r) => r.codigo === "cerete") ?? redes[0];
    await elegirRed(page, red);
    const tuberias = await api<{ features: Array<{ properties: { id: string } }> }>(page, `/escenarios/cierre/tuberias?red_id=${red.id}`);
    const ids = tuberias.features.map((f) => f.properties.id);
    const tubo = ids.includes("P_MATRIZ_02") ? "P_MATRIZ_02" : ids[0];

    for (let i = 1; i <= CARGAS; i++) {
      const v = vigilarPeticiones(page);
      await page.reload();
      await esperarMapa(page);
      await page.getByTestId("shutdown-selector").selectOption(tubo);
      await expect(page.getByTestId("cierre-resultado")).toBeVisible({ timeout: 90_000 });
      await page.waitForFunction(() =>
        !!(window as unknown as { __aqMapa: { getLayer: (id: string) => unknown } }).__aqMapa.getLayer("cierre-nodos-formas")
      );
      comprobarOrden(await ordenCapas(page), ["cierre-tubo", "cierre-elementos", "cierre-nodos-caida"], ["cierre-nodos-formas"]);
      v.parar();
      test.info().annotations.push({ type: `/watermain carga ${i}`, description: `${v.total.length} peticiones, ${v.teselas()} teselas, ${v.canceladas.length} canceladas` });
      expect(v.fallidas, v.fallidas.join("\n")).toEqual([]);
      // Pendiente de F24a (F24b): sin la geometría de toda la red; hasta la z13 la red
      // se dibuja con teselas `all=1` y la geometría solo viaja para lo que se dibuja.
      const cierre = v.total.filter((u) => u.includes("/escenarios/cierre/tuberias"));
      expect(cierre.filter((u) => u.includes("geometria=true") && !u.includes("ids=")), cierre.join("\n")).toEqual([]);
      const fuenteRed = await page.evaluate(() =>
        (window as unknown as { __aqMapa: { getSource: (id: string) => { tiles?: string[] } | undefined } }).__aqMapa
          .getSource("cierre-red-completa")?.tiles?.[0] ?? "");
      expect(fuenteRed).toMatch(/mvt_network_pipes\/.*[?&]network=\d+.*&all=1/);
    }
  });

  test("18c. /calibracion: nodos ajustados encima de la red", async ({ page }) => {
    test.setTimeout(300_000);
    await prepararMapaBase(page);
    await login(page, "/calibracion");
    const redes = await api<Red[]>(page, "/redes/");
    const red = redes.find((r) => r.codigo === "cerete");
    test.skip(!red, "El backend no tiene la red cerete (el CSV de prueba es de Cereté)");
    await elegirRed(page, red!);
    const historial = await api<{ calibraciones?: Array<{ id: number; nodos_ajustados: number | null }> }>(
      page,
      `/calibracion/historial?red_id=${red!.id}`
    );
    if (!(historial.calibraciones ?? []).some((c) => (c.nodos_ajustados ?? 0) > 0)) {
      // Sin una calibración con nodos ajustados: se crea una con el CSV de prueba (no se aprueba)
      await page.getByTestId("calibracion-csv").setInputFiles(path.join(__dirname, "fixtures", "facturacion_prueba.csv"));
      await page.getByRole("button", { name: "Subir y calibrar" }).click();
      await expect(page.getByTestId("calibracion-tarea-fin")).toBeVisible({ timeout: 150_000 });
    }

    for (let i = 1; i <= CARGAS; i++) {
      const v = vigilarPeticiones(page);
      await page.reload();
      await esperarMapa(page);
      await expect(page.getByTestId("calibracion-nodos").locator("tbody tr").first()).toBeVisible({ timeout: 30_000 });
      await page.waitForFunction(() =>
        !!(window as unknown as { __aqMapa: { getLayer: (id: string) => unknown } }).__aqMapa.getLayer("calibracion-nodos-ajustados")
      );
      comprobarOrden(await ordenCapas(page), ["calibracion-nodos-ajustados"], ["calibracion-nodos-limitados"]);
      v.parar();
      test.info().annotations.push({ type: `/calibracion carga ${i}`, description: `${v.total.length} peticiones, ${v.teselas()} teselas, ${v.canceladas.length} canceladas` });
      expect(v.fallidas, v.fallidas.join("\n")).toEqual([]);
    }
  });

  test("18d. /visitas: puntos numerados como en la tabla, encuadrados, y vista previa antes de crear", async ({ page }) => {
    test.setTimeout(300_000);
    await prepararMapaBase(page);
    await login(page, "/visitas");
    const redes = await api<Red[]>(page, "/redes/");
    const red = redes.find((r) => r.codigo === "cerete") ?? redes[0];
    await elegirRed(page, red);

    // Plan de 3 puntos sugeridos, creado por la API (se cierra al final)
    const sug = await api<{ sugerencias: Array<{ nodo_id: string }> }>(page, `/visitas/sugerencias?red_id=${red.id}`);
    test.skip(sug.sugerencias.length < 3, "La red no tiene 3 sugerencias");
    const plan = await api<{ id: number; puntos: Array<{ numero: number; nodo_id: string }> }>(page, "/visitas/planes", {
      method: "POST",
      data: {
        red_id: red.id,
        nombre: `E2E capas ${Date.now()}`,
        fecha_visita: new Date(Date.now() + 86_400_000).toISOString(),
        nodos: sug.sugerencias.slice(0, 3).map((s) => s.nodo_id),
      },
    });

    try {
      for (let i = 1; i <= CARGAS; i++) {
        const v = vigilarPeticiones(page);
        await page.reload();
        await esperarMapa(page);
        await page.selectOption("#plan-elegido", String(plan.id));
        await expect(page.getByTestId("punto-plan")).toHaveCount(3);
        await page.waitForFunction(() =>
          !!(window as unknown as { __aqMapa: { getLayer: (id: string) => unknown } }).__aqMapa.getLayer("visitas-puntos-numero")
        );
        comprobarOrden(await ordenCapas(page), ["visitas-puntos-sin-elegir"], ["visitas-puntos-numero"]);
        // Encuadre: los 3 puntos numerados se dibujan en pantalla
        await expect.poll(() => dibujadas(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBe(3);
        // Mismos números que la tabla
        const numeros = await page.getByTestId("punto-plan").locator("td:first-child").allInnerTexts();
        expect(numeros.map((n) => n.trim())).toEqual(["1", "2", "3"]);
        v.parar();
        test.info().annotations.push({ type: `/visitas carga ${i}`, description: `${v.total.length} peticiones, ${v.teselas()} teselas, ${v.canceladas.length} canceladas` });
        expect(v.fallidas, v.fallidas.join("\n")).toEqual([]);
      }

      // Una lista de redes que llega tarde (o se refresca) no se lleva el mapa a otra parte
      await page.route("**/api/v1/redes/", async (ruta) => {
        await new Promise((r) => setTimeout(r, 4000));
        await ruta.continue().catch(() => {});
      });
      const redesTarde = page.waitForResponse((r) => r.url().endsWith("/api/v1/redes/") && r.ok());
      await page.reload();
      await esperarMapa(page);
      await page.selectOption("#plan-elegido", String(plan.id));
      await expect.poll(() => dibujadas(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBe(3);
      await redesTarde;
      await page.waitForTimeout(2500); // lo que duraría el vuelo a la red (1,5 s) y algo más
      expect(await dibujadas(page, "visitas-puntos-numero")).toBe(3);
      await page.unroute("**/api/v1/redes/");

      // Antes de crear un plan, las sugerencias ya están en el mapa (las elegidas numeradas)
      await page.getByRole("button", { name: "Nuevo plan" }).click();
      await expect(page.getByTestId("sugerencias").locator("li").first()).toBeVisible();
      await expect.poll(() => dibujadas(page, "visitas-puntos-numero"), { timeout: 15_000 }).toBeGreaterThan(0);
      await expect(page.getByTestId("numero-previo").first()).toHaveText("1");
      await page.getByRole("button", { name: "Cancelar" }).click();
    } finally {
      await api(page, `/visitas/planes/${plan.id}/cerrar`, { method: "POST", data: { confirmar_pendientes: true } });
    }
  });
});
