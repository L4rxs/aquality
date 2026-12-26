// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Configuración del frontend leída en tiempo de ejecución (F1).
//
// Las variables NEXT_PUBLIC_* se fijan al compilar, así que obligarían a una
// imagen por cliente. En su lugar, el servidor de Next expone /config.json
// (ver src/app/config.json/route.ts) con las URLs del despliegue y el navegador
// la lee una sola vez. Así una misma imagen sirve a cualquier instalación.

export interface ExecutionConfig {
  /** Origen del API sin /api/v1. Vacío = mismo origen (detrás de Caddy). */
  apiUrl: string;
  /** Base de las teselas de Martin. Puede ser relativa ("/tiles"). */
  martinUrl: string;
}

// Valores de desarrollo local (API en :8000, Martin en :3001 del compose de dev)
export const DEFAULT_CONFIG: ExecutionConfig = {
  apiUrl: "http://localhost:8000",
  martinUrl: "http://localhost:3001",
};

const withoutFinalBar = (url: string) => url.replace(/\/+$/, "");

/**
 * MapLibre necesita URLs absolutas para las teselas: una ruta relativa se
 * resuelve contra el origen de la página.
 */
export function absoluteUrl(url: string): string {
  const clean = withoutFinalBar(url.trim());
  if (typeof window === "undefined" || !clean.startsWith("/")) return clean;
  return `${window.location.origin}${clean}`;
}

function normalize(data: Partial<ExecutionConfig> | null): ExecutionConfig {
  const apiUrl = typeof data?.apiUrl === "string" ? data.apiUrl : DEFAULT_CONFIG.apiUrl;
  const martinUrl = typeof data?.martinUrl === "string" && data.martinUrl
    ? data.martinUrl
    : DEFAULT_CONFIG.martinUrl;
  return { apiUrl: withoutFinalBar(apiUrl.trim()), martinUrl: withoutFinalBar(martinUrl.trim()) };
}

let promise: Promise<ExecutionConfig> | null = null;

/** Lee /config.json una vez por carga de página (reintenta si falló). */
export function loadExecutionConfig(): Promise<ExecutionConfig> {
  if (typeof window === "undefined") return Promise.resolve(DEFAULT_CONFIG);
  if (!promise) {
    promise = fetch("/config.json", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`config.json ${r.status}`))))
      .then((data) => normalize(data))
      .catch((error) => {
        console.error("[AQUALITY] No se pudo leer /config.json; se usan valores locales", error);
        promise = null;
        return DEFAULT_CONFIG;
      });
  }
  return promise;
}
