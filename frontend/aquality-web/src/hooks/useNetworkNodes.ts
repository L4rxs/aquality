// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { fetchAllPages } from "@/lib/api/paginate";

export type ConfidenceLevel = 0 | 1 | 2 | 3;

export type NetworkNode = {
  id: string;
  type: string;
  elevation: number | null;
  base_demand: number | null;
  lat: number | null;
  lon: number | null;
  // Hydraulic confidence (Week 2)
  level: ConfidenceLevel;
  confidence_level: "topologia" | "simulado" | "calibrado_facturacion" | "validado_campo";
  confidence_computed: boolean;
  estimated_min_pressure: number | null;
  estimated_max_pressure: number | null;
  reference_pressure: number | null;
  reference_hour: number | null;
  last_validation: string | null;
  delta_mwc: number | null;
};

/** Properties of each feature of GET /network-elements/nodes. */
type NodeProperties = Omit<Partial<NetworkNode>, "id" | "lat" | "lon" | "level"> & { id: string | number; level?: number | null };

const num = (v: unknown) => (typeof v === "number" ? v : null);

/**
 * REAL nodes of the active network (GET /network-elements/nodes), every page: without a size cap
 * (F25).
 */
export function useNetworkNodes(networkId: number | null) {
  return useQuery<NetworkNode[]>({
    queryKey: ["network-nodes", networkId],
    enabled: networkId != null,
    queryFn: async () => {
      const features = await fetchAllPages<NodeProperties>("/network-elements/nodes", { network_id: networkId });
      return features.map((f) => {
        const p = f.properties;
        const c = f.geometry?.type === "Point" ? f.geometry.coordinates : null;
        return {
          id: String(p.id),
          type: String(p.type ?? "junction"),
          elevation: num(p.elevation),
          base_demand: num(p.base_demand),
          lon: Array.isArray(c) ? Number(c[0]) : null,
          lat: Array.isArray(c) ? Number(c[1]) : null,
          level: (typeof p.level === "number" ? p.level : 0) as ConfidenceLevel,
          confidence_level: p.confidence_level ?? "topologia",
          confidence_computed: !!p.confidence_computed,
          estimated_min_pressure: num(p.estimated_min_pressure),
          estimated_max_pressure: num(p.estimated_max_pressure),
          reference_pressure: num(p.reference_pressure),
          reference_hour: num(p.reference_hour),
          last_validation: p.last_validation ?? null,
          delta_mwc: num(p.delta_mwc),
        };
      });
    },
    staleTime: 300000,
  });
}

export type SeriesPoint = { timestamp: string; pressure_mwc: number | null; demand_lps: number | null };

/** REAL simulated hourly series of the node (GET /network-elements/nodes/{id}/series). */
export function useNodeSeries(nodeId: string | null, networkId: number | null, hours = 24) {
  return useQuery<SeriesPoint[]>({
    queryKey: ["node-series", networkId, nodeId, hours],
    enabled: !!nodeId && networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<{ points: SeriesPoint[] }>(`/network-elements/nodes/${encodeURIComponent(nodeId!)}/series`, {
        params: { network_id: networkId, hours },
      });
      return data?.points ?? [];
    },
    staleTime: 300000,
  });
}
