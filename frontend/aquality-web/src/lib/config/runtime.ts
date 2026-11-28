// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Configuración del frontend leída en tiempo de ejecución (F1).
//
// Las variables NEXT_PUBLIC_* se fijan al compilar, así que obligarían a una
// imagen por cliente. En su lugar, el servidor de Next expone /config.json
// (ver src/app/config.json/route.ts) con las URLs del despliegue y el navegador
// la lee una sola vez. Así una misma imagen sirve a cualquier instalación.

export interface ConfigEjecucion {
  /** Origen del API sin /api/v1. Vacío = mismo origen (detrás de Caddy). */
  apiUrl: string;
  /** Base de las teselas de Martin. Puede ser relativa ("/tiles"). */
  martinUrl: string;
}

// Valores de desarrollo local (API en :8000, Martin en :3001 del compose de dev)
export const CONFIG_POR_DEFECTO: ConfigEjecucion = {
  apiUrl: "http://localhost:8000",
  martinUrl: "http://localhost:3001",
};

const sinBarraFinal = (url: string) => url.replace(/\/+$/, "");

/**
 * MapLibre necesita URLs absolutas para las teselas: una ruta relativa se
 * resuelve contra el origen de la página.
 */
export function urlAbsoluta(url: string): string {
  const limpia = sinBarraFinal(url.trim());
  if (typeof window === "undefined" || !limpia.startsWith("/")) return limpia;
  return `${window.location.origin}${limpia}`;
}

function normalizar(datos: Partial<ConfigEjecucion> | null): ConfigEjecucion {
  const apiUrl = typeof datos?.apiUrl === "string" ? datos.apiUrl : CONFIG_POR_DEFECTO.apiUrl;
  const martinUrl = typeof datos?.martinUrl === "string" && datos.martinUrl
    ? datos.martinUrl
    : CONFIG_POR_DEFECTO.martinUrl;
  return { apiUrl: sinBarraFinal(apiUrl.trim()), martinUrl: sinBarraFinal(martinUrl.trim()) };
}

let promesa: Promise<ConfigEjecucion> | null = null;

/** Lee /config.json una vez por carga de página (reintenta si falló). */
export function cargarConfigEjecucion(): Promise<ConfigEjecucion> {
  if (typeof window === "undefined") return Promise.resolve(CONFIG_POR_DEFECTO);
  if (!promesa) {
    promesa = fetch("/config.json", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`config.json ${r.status}`))))
      .then((datos) => normalizar(datos))
      .catch((error) => {
        console.error("[AQUALITY] No se pudo leer /config.json; se usan valores locales", error);
        promesa = null;
        return CONFIG_POR_DEFECTO;
      });
  }
  return promesa;
}
