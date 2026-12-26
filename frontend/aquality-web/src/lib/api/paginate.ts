// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { apiClient } from "@/lib/api/client";

/**
 * Page size of /network-elements/nodes and /network-elements/pipes (the backend allows up to 10
 * 000).
 */
export const PAGE_SIZE = 5000;

/** Safety cap: a network with more pages than this means a cursor that does not advance. */
const MAX_PAGES = 1000;

/** GeoJSON feature of an API listing: `P` are its properties. */
export type ApiFeature<P> = { geometry: GeoJSON.Geometry | null; properties: P };

type GeoJSONPage<P> = {
  features?: ApiFeature<P>[];
  next?: string | null;
};

/**
 * Brings EVERY page of a GeoJSON listing paginated by cursor (F25).
 *
 * It replaces the fixed caps of 5 000 nodes and 1 000 valves: it asks for pages of `PAGE_SIZE`
 * following `next` until the backend returns `null`.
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
