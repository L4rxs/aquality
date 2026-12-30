// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { asApiError, describeApiError } from "@/lib/api/errors";

// ── Types (mirror src/api/schemas/analytics.py) ──────────────────────

export type DetectionBaseline = {
  median: number;
  sigma: number;
  days: number;
  since: string;
  until: string;
};

export type NightFlowPoint = {
  night: string;
  min_flow: number | null;
  min_flow_at: string | null;
  measured_hours: number;
  required_hours: number;
  window_start_hour: number;
  window_end_hour: number;
  reason: string | null;
  cusum: number | null;
};

export type SensorNightFlow = {
  node_id: string;
  baseline: DetectionBaseline | null;
  is_over_limit: boolean | null;
  first_day_over_limit: string | null;
  message: string | null;
  nights: NightFlowPoint[];
};

export type NetworkNightFlow = {
  network_id: number;
  analytics_enabled: boolean;
  unit: string;
  cusum_k: number | null;
  cusum_h: number | null;
  message: string | null;
  sensors: SensorNightFlow[];
};

export type UsedRule = {
  code: string;
  min_value: number | null;
  max_value: number | null;
  version: number;
  confirmation_status: string;
};

export type AnalyticsDetection = {
  id: number;
  node_id: string;
  sensor_type: string;
  method: "cusum_mnf" | "cusum_residuo" | string;
  day: string;
  cusum: number;
  cusum_h: number;
  is_anomaly: boolean;
  parameters: {
    k: number;
    h: number;
    rules: UsedRule[];
    window: { start_hour: number; end_hour: number; min_hours: number } | null;
  };
  evidence: {
    unit: string;
    baseline: DetectionBaseline;
    evaluation: { since: string; until: string; days: number };
    last_value: number;
    cusum: number;
    first_day_over_limit: string | null;
    model_sha256: string | null;
  };
  created_at: string;
};

export type AnalyticsNotEvaluated = {
  node_id: string;
  sensor_type: string;
  method: string;
  reason: string;
};

export type DetectionsResponse = {
  network_id: number;
  analytics_enabled: boolean;
  total: number;
  detections: AnalyticsDetection[];
  last_run_at: string | null;
  not_evaluated: AnalyticsNotEvaluated[];
  message: string | null;
};

/** What the form sends; the network is added by the hook. */
export type IpufBalanceInput = Omit<IpufBalanceCreate, "network_id">;

export type IpufBalanceCreate = {
  network_id: number;
  sector_id?: number | null;
  period_start: string;
  period_end: string;
  inflow_m3: number;
  inflow_source: "macromedicion";
  billed_m3: number;
  billed_subscribers: number;
  replaces_id?: number | null;
  note?: string | null;
};

export type IpufBalanceRecord = {
  id: number;
  network_id: number;
  sector_id: number | null;
  sector_name: string | null;
  period_start: string;
  period_end: string;
  inflow_m3: number;
  inflow_source: string;
  billed_m3: number;
  billed_subscribers: number;
  ipuf: number | null;
  formula_version: string | null;
  ipuf_reference: number | null;
  reference_rule: string | null;
  replaces_id: number | null;
  replaced_by_id: number | null;
  is_current: boolean;
  note: string | null;
  created_by: number;
  created_at: string;
  message: string;
};

export type IpufBalancesResponse = {
  network_id: number;
  analytics_enabled: boolean;
  formula_available: boolean;
  message: string;
  balances: IpufBalanceRecord[];
};

export type ForecastRequestedResponse = {
  task_id: string;
  message: string;
};

// ── Error classification ─────────────────────────────────────────────

export type AnalyticsErrorKind = "forbidden" | "disabled" | "error";

export function classifyAnalyticsError(err: unknown): { kind: AnalyticsErrorKind; message: string } {
  const status = asApiError(err).response?.status;
  const message = describeApiError(err);
  if (status === 403) return { kind: "forbidden", message };
  if (status === 409 && /apagad/i.test(message)) return { kind: "disabled", message };
  return { kind: "error", message };
}

// ── Queries & mutations ──────────────────────────────────────────────

export function useNightFlow(networkId: number | null, nodeId?: string, days = 90) {
  return useQuery<NetworkNightFlow>({
    queryKey: ["analytics-night-flow", networkId, nodeId ?? null, days],
    enabled: networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<NetworkNightFlow>("/analytics/night-flow", {
        params: {
          network_id: networkId,
          ...(nodeId ? { node_id: nodeId } : {}),
          days,
        },
      });
      return data;
    },
    staleTime: 60_000,
  });
}

export function useAnalyticsDetections(
  networkId: number | null,
  options?: { method?: "cusum_mnf" | "cusum_residuo"; nodeId?: string; isAnomaly?: boolean; limit?: number }
) {
  const method = options?.method;
  const nodeId = options?.nodeId;
  const isAnomaly = options?.isAnomaly;
  const limit = options?.limit ?? 50;
  return useQuery<DetectionsResponse>({
    queryKey: ["analytics-detections", networkId, method ?? null, nodeId ?? null, isAnomaly ?? null, limit],
    enabled: networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<DetectionsResponse>("/analytics/detections", {
        params: {
          network_id: networkId,
          ...(method ? { method } : {}),
          ...(nodeId ? { node_id: nodeId } : {}),
          ...(isAnomaly !== undefined ? { is_anomaly: isAnomaly } : {}),
          limit,
        },
      });
      return data;
    },
    staleTime: 60_000,
  });
}

export function useIpufBalances(networkId: number | null, includeReplaced = false, sectorId?: number | null) {
  return useQuery<IpufBalancesResponse>({
    queryKey: ["analytics-ipuf-balance", networkId, includeReplaced, sectorId ?? null],
    enabled: networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<IpufBalancesResponse>("/analytics/ipuf-balance", {
        params: {
          network_id: networkId,
          include_replaced: includeReplaced,
          ...(sectorId != null ? { sector_id: sectorId } : {}),
        },
      });
      return data;
    },
    staleTime: 30_000,
  });
}

export function useCreateIpufBalance(networkId: number | null) {
  const queryClient = useQueryClient();
  return useMutation<IpufBalanceRecord, unknown, IpufBalanceInput>({
    mutationFn: async (body) => {
      if (networkId == null) throw new Error("Elija una red antes de registrar el balance IPUF.");
      const { data } = await apiClient.post<IpufBalanceRecord>("/analytics/ipuf-balance", {
        network_id: networkId,
        ...body,
      });
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["analytics-ipuf-balance", networkId] });
    },
  });
}

export function useExecuteForecast(networkId: number | null) {
  const queryClient = useQueryClient();
  return useMutation<ForecastRequestedResponse, unknown, void>({
    mutationFn: async () => {
      if (networkId == null) throw new Error("Elija una red antes de ejecutar el pronóstico.");
      const { data } = await apiClient.post<ForecastRequestedResponse>("/analytics/forecast/execute", null, {
        params: { network_id: networkId },
      });
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["forecast", networkId] });
    },
  });
}
