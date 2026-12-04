// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { apiClient } from "@/lib/api/client";

/** Tamaño de página de /red/nodos y /red/tuberias (el backend admite hasta 10 000). */
export const TAMANO_PAGINA = 5000;

/** Tope de seguridad: una red con más páginas que esto indica un cursor que no avanza. */
const PAGINAS_MAXIMAS = 1000;

type PaginaGeoJSON = {
  features?: unknown[];
  siguiente?: string | null;
};

/**
 * Trae TODAS las páginas de un listado GeoJSON paginado por cursor (F25).
 *
 * Sustituye los topes fijos de 5 000 nodos y 1 000 válvulas: pide páginas de
 * `TAMANO_PAGINA` siguiendo `siguiente` hasta que el backend devuelve `null`.
 */
export async function traerTodasLasPaginas(
  url: string,
  params: Record<string, unknown>,
  tamano: number = TAMANO_PAGINA
): Promise<unknown[]> {
  const todas: unknown[] = [];
  let cursor: string | null = null;
  for (let pagina = 0; pagina < PAGINAS_MAXIMAS; pagina++) {
    const respuesta: { data: PaginaGeoJSON | undefined } = await apiClient.get<PaginaGeoJSON>(url, {
      params: { ...params, limit: tamano, ...(cursor ? { despues_de: cursor } : {}) },
    });
    const data = respuesta.data;
    const features = data?.features ?? [];
    todas.push(...features);
    const siguiente: string | null = data?.siguiente ?? null;
    if (!siguiente || siguiente === cursor || features.length === 0) return todas;
    cursor = siguiente;
  }
  throw new Error(`El listado ${url} no terminó tras ${PAGINAS_MAXIMAS} páginas`);
}
