// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.

/**
 * File name of a download according to the `Content-Disposition` of the server.
 *
 * F11: the server names opinions and reports with their non-sequential visible identifier (`AUD-…`,
 * `REP-…`); the internal number does not go in the name. If the header is missing or brings no safe
 * name, `fallback` is used.
 */
export function downloadName(contentDisposition: unknown, backup: string): string {
  const cd = typeof contentDisposition === "string" ? contentDisposition : "";
  const name = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd)?.[1]?.trim();
  if (!name) return backup;
  let clean = name;
  try {
    clean = decodeURIComponent(name);
  } catch {
    // unencoded name: used as it is
  }
  // Only the name, never a path
  clean = clean.split(/[\\/]/).pop() ?? "";
  return clean && clean !== "." && clean !== ".." ? clean : backup;
}
