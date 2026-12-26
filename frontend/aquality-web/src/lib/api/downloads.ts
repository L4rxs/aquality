// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

/**
 * Nombre de archivo de una descarga según el `Content-Disposition` del servidor.
 *
 * F11: el servidor nombra dictámenes y reportes con su identificador visible no
 * secuencial (`AUD-…`, `REP-…`); el número interno no va en el nombre. Si el
 * encabezado falta o no trae un nombre seguro, se usa `respaldo`.
 */
export function downloadName(contentDisposition: unknown, backup: string): string {
  const cd = typeof contentDisposition === "string" ? contentDisposition : "";
  const name = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd)?.[1]?.trim();
  if (!name) return backup;
  let clean = name;
  try {
    clean = decodeURIComponent(name);
  } catch {
    // nombre sin codificar: se usa tal cual
  }
  // Solo el nombre, nunca una ruta
  clean = clean.split(/[\\/]/).pop() ?? "";
  return clean && clean !== "." && clean !== ".." ? clean : backup;
}
