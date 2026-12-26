// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

/**
 * Ruta interna a la que volver tras el login; "/overview" si `next` falta o lleva a otro sitio.
 *
 * Se resuelve como lo haría el navegador: "//sitio", "/\sitio" y "/<tabulador>/sitio" son otro
 * origen aunque empiecen por "/" (redirección abierta; S0, P3-03).
 */
export function internalDestination(next: string | null, origin: string = window.location.origin): string {
  const defaultValue = "/overview";
  if (!next?.startsWith("/")) return defaultValue;
  try {
    const url = new URL(next, origin);
    return url.origin === origin ? url.pathname + url.search + url.hash : defaultValue;
  } catch {
    return defaultValue;
  }
}
