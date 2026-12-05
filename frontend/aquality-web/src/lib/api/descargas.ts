// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

/**
 * Nombre de archivo de una descarga según el `Content-Disposition` del servidor.
 *
 * F11: el servidor nombra dictámenes y reportes con su identificador visible no
 * secuencial (`AUD-…`, `REP-…`); el número interno no va en el nombre. Si el
 * encabezado falta o no trae un nombre seguro, se usa `respaldo`.
 */
export function nombreDeDescarga(contentDisposition: unknown, respaldo: string): string {
  const cd = typeof contentDisposition === "string" ? contentDisposition : "";
  const nombre = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd)?.[1]?.trim();
  if (!nombre) return respaldo;
  let limpio = nombre;
  try {
    limpio = decodeURIComponent(nombre);
  } catch {
    // nombre sin codificar: se usa tal cual
  }
  // Solo el nombre, nunca una ruta
  limpio = limpio.split(/[\\/]/).pop() ?? "";
  return limpio && limpio !== "." && limpio !== ".." ? limpio : respaldo;
}
