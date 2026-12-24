// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

/**
 * Losses per stretch between bulk meters (E0n). Inflow and outflow are measured, consumption
 * is estimated by the model. `null` means a reading is missing: it is never a zero.
 */
export type ZoneState = "loss" | "within_tolerance" | "negative" | "no_tolerance" | "no_data" | "invalid";
export type Direction = "in" | "out";
export type ZoneMeter = { node_id: string; pipe_id: string; direction: Direction; reading_interval_min: number };

type Flows = {
  inflow_lps: number | null;
  outflow_lps: number | null;
  consumption_lps: number | null;
  loss_lps: number | null;
};
export type PeriodBalance = Flows & {
  hours: number;
  hours_with_data: number;
  loss_m3: number | null;
  loss_pct: number | null;
};

export type FlowZone = {
  id: number;
  name: string;
  state: ZoneState;
  problem: string | null;
  tolerance_pct: number | null;
  tolerance_set_by: string | null;
  tolerance_set_at: string | null;
  nodes: number;
  closed_boundaries: string[];
  test_data: boolean;
  no_consumption: boolean;
  meters: (ZoneMeter & { hours_without_data: number | null; clock_offset_min: number | null })[];
  last_24h: PeriodBalance;
  hourly: (Flows & { start: string })[];
  daily: (PeriodBalance & { date: string })[];
};

export type FlowBalance = {
  network_id: number;
  until: string;
  consumption_simulated_at: string | null;
  zones: FlowZone[];
};

export type ZonePipeProperties = { zone_id: number; pipe_id: string; role: "inside" | Direction };

export const EDITOR_ROLES = ["admin", "ingeniero"];

export function useFlowZones(networkId: number | null) {
  return useQuery<FlowBalance>({
    queryKey: ["flow-zones", networkId],
    enabled: networkId != null,
    queryFn: async () => (await apiClient.get<FlowBalance>("/flow-zones", { params: { network_id: networkId } })).data,
    refetchInterval: 10 * 60_000, // the balance moves once per hour
    staleTime: 5 * 60_000,
  });
}

export function useFlowZonePipes(networkId: number | null, enabled: boolean) {
  return useQuery<GeoJSON.FeatureCollection<GeoJSON.LineString, ZonePipeProperties>>({
    queryKey: ["flow-zones", networkId, "map"],
    enabled: enabled && networkId != null,
    queryFn: async () => (await apiClient.get("/flow-zones/map", { params: { network_id: networkId } })).data,
    staleTime: 5 * 60_000,
  });
}

export function useAvailableMeters(networkId: number | null, enabled: boolean) {
  return useQuery<{ node_id: string; pipes: string[] }[]>({
    queryKey: ["flow-zones", networkId, "meters"],
    enabled: enabled && networkId != null,
    queryFn: async () => (await apiClient.get("/flow-zones/meters", { params: { network_id: networkId } })).data.meters,
    staleTime: 60_000,
  });
}

export function useFlowZoneActions(networkId: number | null) {
  const client = useQueryClient();
  const onSuccess = () => client.invalidateQueries({ queryKey: ["flow-zones", networkId] });
  return {
    create: useMutation<unknown, unknown, { name: string; meters: ZoneMeter[] }>({
      mutationFn: (zone) => apiClient.post("/flow-zones", { network_id: networkId, ...zone }),
      onSuccess,
    }),
    setTolerance: useMutation<unknown, unknown, { id: number; tolerance_pct: number | null }>({
      mutationFn: ({ id, tolerance_pct }) => apiClient.put(`/flow-zones/${id}/tolerance`, { tolerance_pct }),
      onSuccess,
    }),
    remove: useMutation<unknown, unknown, number>({
      mutationFn: (id) => apiClient.delete(`/flow-zones/${id}`),
      onSuccess,
    }),
  };
}
