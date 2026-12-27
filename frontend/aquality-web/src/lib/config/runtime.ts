// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Frontend configuration read at run time (F1).
//
// The NEXT_PUBLIC_* variables are fixed at build time, so they would force one image per customer.
// Instead, the Next server exposes /config.json (see src/app/config.json/route.ts) with the URLs of
// the deployment and the browser reads it only once. This way a single image serves any
// installation.

export interface ExecutionConfig {
  /** Origin of the API without /api/v1. Empty = same origin (behind Caddy). */
  apiUrl: string;
  /** Base of the map tiles, served by the API (E0b); the name predates it. It can be relative ("/tiles"). */
  martinUrl: string;
}

// Local development values (API on :8000, which also serves the tiles)
export const DEFAULT_CONFIG: ExecutionConfig = {
  apiUrl: "http://localhost:8000",
  martinUrl: "http://localhost:8000/api/v1/tiles",
};

const withoutFinalBar = (url: string) => url.replace(/\/+$/, "");

/**
 * MapLibre needs absolute URLs for the tiles: a relative path is resolved against the origin of the
 * page.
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

/** Reads /config.json once per page load (it retries if it failed). */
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
