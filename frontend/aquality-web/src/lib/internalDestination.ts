// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

/**
 * Internal route to go back to after the login; "/overview" if `next` is missing or leads
 * elsewhere.
 *
 * It is resolved as the browser would do it: "//site", "/\site" and "/<tab>/site" are another
 * origin even if they start with "/" (open redirect; S0, P3-03).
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
