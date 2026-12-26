// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useMapStore, type NetworkConfig } from "@/store/mapStore";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoNetworks } from "@/lib/demo/overviewDemo";

export type AvailableNetwork = {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  /** Red de demostración: no es el modelo del operador (F25). Se muestra en la interfaz y los PDF. */
  is_demo?: boolean;
  /** Cambia en cada importación: va en la URL de las teselas de la red (paso 0A de F27). */
  tiles_version?: string;
  total_nodes: number;
  total_pipes: number;
  // bbox [minx, miny, maxx, maxy] y centro [x, y] en EPSG:4326 (null sin nodos)
  bbox: [number, number, number, number] | null;
  center: [number, number] | null;
};

export const NETWORKS_QUERY_KEY = ["redes-disponibles"];

/** Lista dinamica de redes desde GET /api/v1/networks/. */
export function useNetworks() {
  return useQuery<AvailableNetwork[]>({
    queryKey: NETWORKS_QUERY_KEY,
    queryFn: async () => {
      if (DEMO_MODE) return getDemoNetworks();

      const { data } = await apiClient.get<AvailableNetwork[]>("/networks/");
      return data;
    },
    staleTime: 60000,
  });
}

export function useInvalidateNetworks() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: NETWORKS_QUERY_KEY });
}

function zoomForBbox(bbox: [number, number, number, number] | null): number {
  if (!bbox) return 14;
  const span = Math.max(bbox[2] - bbox[0], bbox[3] - bbox[1]);
  if (span > 0.5) return 10;
  if (span > 0.2) return 11.5;
  if (span > 0.08) return 13;
  if (span > 0.03) return 14;
  return 15;
}

/** Registra las redes del backend en el store del mapa (centro real + zoom). */
export function NetworksMapSync() {
  const { data } = useNetworks();
  const register = useMapStore((s) => s.registerNetworkConfigs);
  useEffect(() => {
    if (!data) return;
    const configs: NetworkConfig[] = data.map((r) => ({
      id: r.id,
      name: r.name,
      center: r.center ?? [-75.7924, 8.8842],
      zoom: zoomForBbox(r.bbox),
      tilesVersion: r.tiles_version,
    }));
    register(configs);
  }, [data, register]);
  return null;
}

/** Código de red (p. ej. 'cerete') para un id, resuelto con las redes reales. */
export function useNetworkCode(networkId: number | null | undefined): string | null {
  const { data } = useNetworks();
  if (networkId == null) return null;
  return data?.find((r) => r.id === networkId)?.code ?? null;
}
