// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

// Pressure status of the network according to the last simulation (step 0 of F9). Single source of
// the /map panel, of the counter of the top bar and of the pressure ■/▲ on the map: the active
// grouped alerts of F5 with their nodes and the thresholds of audit_rules (GET
// /network-elements/pressure-status).

export type NodeOutside = { node_id: string; pressure_mwc: number };

export type PressureSummary = {
  /** Nodes outside the threshold; `null` if there is no rule (e.g. a network without population). */
  count: number | null;
  without_rule: boolean;
  note?: string | null;
  evaluated: number | null;
  threshold_mwc: number | null;
  period: { start: string; end: string } | null;
  nodes: NodeOutside[];
  /** false if the results of the period changed after the alert (the map marks the current ones). */
  nodes_match?: boolean;
};

export type PressureAlert = {
  id: number;
  type: "presion_baja" | "presion_alta";
  severity: string;
  description: string;
  suggested_action: string | null;
  created_at: string;
  period: { start: string; end: string } | null;
  affected_nodes: number | null;
  worst: NodeOutside[];
};

export type PressureStatus = {
  network_id: number;
  source: string;
  thresholds: { minimum: number | null; maximum: number | null };
  below_minimum: PressureSummary;
  above_maximum: PressureSummary;
  alerts: PressureAlert[];
};

export function usePressureStatus(networkId: number | null | undefined) {
  return useQuery<PressureStatus>({
    queryKey: ["pressure-status", networkId],
    queryFn: async () =>
      (await apiClient.get<PressureStatus>("/network-elements/pressure-status", { params: { network_id: networkId } })).data,
    // Without a chosen network there is no status (never an assumed network); the demo has no API.
    enabled: networkId != null && !DEMO_MODE,
    // The simulation is hourly: refreshing every 5 min is enough.
    refetchInterval: 300_000,
    staleTime: 60_000,
  });
}
