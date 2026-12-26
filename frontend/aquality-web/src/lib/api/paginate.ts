// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { apiClient } from "@/lib/api/client";

/** Tamaño de página de /network-elements/nodes y /network-elements/pipes (el backend admite hasta 10 000). */
export const PAGE_SIZE = 5000;

/** Tope de seguridad: una red con más páginas que esto indica un cursor que no avanza. */
const MAX_PAGES = 1000;

/** Feature GeoJSON de un listado de la API: `P` son sus propiedades. */
export type ApiFeature<P> = { geometry: GeoJSON.Geometry | null; properties: P };

type GeoJSONPage<P> = {
  features?: ApiFeature<P>[];
  next?: string | null;
};

/**
 * Trae TODAS las páginas de un listado GeoJSON paginado por cursor (F25).
 *
 * Sustituye los topes fijos de 5 000 nodos y 1 000 válvulas: pide páginas de
 * `TAMANO_PAGINA` siguiendo `siguiente` hasta que el backend devuelve `null`.
 */
export async function fetchAllPages<P>(
  url: string,
  params: Record<string, unknown>,
  size: number = PAGE_SIZE
): Promise<ApiFeature<P>[]> {
  const all: ApiFeature<P>[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < MAX_PAGES; page++) {
    const response: { data: GeoJSONPage<P> | undefined } = await apiClient.get<GeoJSONPage<P>>(url, {
      params: { ...params, limit: size, ...(cursor ? { after: cursor } : {}) },
    });
    const data = response.data;
    const features = data?.features ?? [];
    all.push(...features);
    const next: string | null = data?.next ?? null;
    if (!next || next === cursor || features.length === 0) return all;
    cursor = next;
  }
  throw new Error(`El listado ${url} no terminó tras ${MAX_PAGES} páginas`);
}
