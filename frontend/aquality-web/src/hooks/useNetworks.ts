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
  /**
   * Demonstration network: it is not the operator's model (F25). It is shown in the interface and
   * the PDFs.
   */
  is_demo?: boolean;
  /** It changes on each import: it goes in the URL of the network tiles (step 0A of F27). */
  tiles_version?: string;
  total_nodes: number;
  total_pipes: number;
  // bbox [minx, miny, maxx, maxy] and centre [x, y] in EPSG:4326 (null without nodes)
  bbox: [number, number, number, number] | null;
  center: [number, number] | null;
};

export const NETWORKS_QUERY_KEY = ["redes-disponibles"];

/** Dynamic list of networks from GET /api/v1/networks/. */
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

/** Registers the networks of the backend in the map store (real centre + zoom). */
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

/** Network code (e.g. 'cerete') for an id, resolved with the real networks. */
export function useNetworkCode(networkId: number | null | undefined): string | null {
  const { data } = useNetworks();
  if (networkId == null) return null;
  return data?.find((r) => r.id === networkId)?.code ?? null;
}
