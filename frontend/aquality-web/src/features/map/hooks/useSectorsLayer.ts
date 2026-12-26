// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import { MAP_SOURCES } from "@/lib/maplibre/styles";

/** Neutral outline of the sectors: a sector is not an abnormal state (DESIGN.md). */
const SECTOR_COLOR = "#868E97";

export const SECTOR_LAYERS: GroupedLayer[] = [
  {
    group: "red",
    spec: {
      id: "sectores-contorno",
      type: "line",
      source: "sectores",
      paint: { "line-color": SECTOR_COLOR, "line-width": 1.5, "line-dasharray": [3, 2], "line-opacity": 0.9 },
    },
  },
  {
    group: "resultados",
    spec: {
      id: "sectores-nombre",
      type: "symbol",
      source: "sectores",
      layout: {
        // Along the outline (cartographic convention): the centre of the sector usually falls on
        // its tank or its well, and the name would cover the icon.
        "symbol-placement": "line",
        "symbol-spacing": 420,
        "text-max-angle": 30,
        "text-offset": [0, -0.9],
        "text-field": ["get", "name"],
        "text-font": MAP_SOURCES.bold as unknown as string[],
        "text-size": 13,
        "text-letter-spacing": 0.02,
        "text-optional": true,
      },
      paint: { "text-color": "#A8AFB7", "text-halo-color": "#141618", "text-halo-width": 2 },
    },
  },
];

/** Polygons of the sectors of the network (`GET /networks/{id}/sectors`): few and small. */
export function useNetworkSectors(networkId: number | null) {
  return useQuery<GeoJSON.FeatureCollection>({
    queryKey: ["network-sectors", networkId],
    enabled: networkId != null,
    staleTime: 5 * 60_000,
    queryFn: async () => (await apiClient.get<GeoJSON.FeatureCollection>(`/networks/${networkId}/sectors`)).data,
  });
}

/** Draws the sectors of the chosen network (F24a) with a neutral dashed outline and their name. */
export function useSectorsLayer(map: maplibregl.Map | null, networkId: number | null, visible = true): void {
  const { data } = useNetworkSectors(networkId);
  const collection = useMemo(() => (visible && data && data.features.length > 0 ? data : null), [visible, data]);
  useGeoJSONLayer(map, { source: "sectores", data: collection, layers: SECTOR_LAYERS });
}
