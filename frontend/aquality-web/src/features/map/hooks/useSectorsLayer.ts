// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import { MAP_SOURCES } from "@/lib/maplibre/styles";

/** Contorno neutro de los sectores: un sector no es un estado anormal (DESIGN.md). */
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
        // A lo largo del contorno (convención cartográfica): el centro del sector
        // suele caer sobre su tanque o su pozo, y el nombre taparía el icono.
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

/** Polígonos de los sectores de la red (`GET /networks/{id}/sectors`): pocos y pequeños. */
export function useNetworkSectors(networkId: number | null) {
  return useQuery<GeoJSON.FeatureCollection>({
    queryKey: ["network-sectors", networkId],
    enabled: networkId != null,
    staleTime: 5 * 60_000,
    queryFn: async () => (await apiClient.get<GeoJSON.FeatureCollection>(`/networks/${networkId}/sectors`)).data,
  });
}

/** Dibuja los sectores de la red elegida (F24a) con contorno discontinuo neutro y su nombre. */
export function useSectorsLayer(map: maplibregl.Map | null, networkId: number | null, visible = true): void {
  const { data } = useNetworkSectors(networkId);
  const collection = useMemo(() => (visible && data && data.features.length > 0 ? data : null), [visible, data]);
  useGeoJSONLayer(map, { source: "sectores", data: collection, layers: SECTOR_LAYERS });
}
