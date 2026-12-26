// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoForecast } from "@/lib/demo/overviewDemo";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import type { SeriesPoint } from "@/hooks/useNetworkNodes";

export type HistoryPoint = {
  timestamp: string;
  demand_ls: number;
};

export type ForecastPoint = {
  timestamp: string;
  predicted_demand_ls: number;
  /** The current backend does not compute confidence intervals → null */
  interval_lower: number | null;
  interval_upper: number | null;
};

export type ForecastResponse = {
  node_id: string;
  /** false if there is no trained N-HiTS model on the server */
  model_trained: boolean;
  trained_at: string | null;
  /** Real simulated demand (simulation_results) of the last 48 h */
  history: HistoryPoint[];
  prediction: ForecastPoint[];
  modelVersion: string | null;
  /** Validation metrics: the backend does not expose them yet → null (never estimated) */
  validation_mae: number | null;
  validation_rmse: number | null;
  interval_coverage: number | null;
  /** F5: without enough flow telemetry there is no forecast */
  without_telemetry: boolean;
  message: string | null;
};

type ForecastPayload = {
  model_trained: boolean;
  trained_at?: string | null;
  without_telemetry?: boolean;
  message?: string | null;
  forecasts: Array<{ node_id: string; forecasts: Array<{ hour: number; demand_ls: number }> }>;
};

/**
 * N-HiTS forecast of the node (GET /kpis/demand-forecast?nodes=...) + real history of the node (GET
 * /network-elements/nodes/{id}/series). If there is no trained model it returns model_trained=false
 * and empty lists; if the API fails, the query stays in error. Values are never filled in.
 */
export function useForecast(nodeId: string) {
  const networkId = useActiveNetworkId();

  return useQuery<ForecastResponse>({
    queryKey: ["forecast", networkId, nodeId],
    queryFn: async () => {
      if (DEMO_MODE) return getDemoForecast(nodeId);

      const [predRes, seriesResponse] = await Promise.all([
        apiClient.get<ForecastPayload>("/kpis/demand-forecast", { params: { nodes: nodeId, network_id: networkId } }),
        apiClient.get<{ points: SeriesPoint[] }>(`/network-elements/nodes/${encodeURIComponent(nodeId)}/series`, {
          params: { network_id: networkId, hours: 48 },
        }),
      ]);

      const history: HistoryPoint[] = (seriesResponse.data?.points ?? [])
        .filter((p): p is SeriesPoint & { demand_lps: number } => typeof p.demand_lps === "number")
        .map((p) => ({ timestamp: p.timestamp, demand_ls: p.demand_lps }));

      const ofNode = predRes.data.forecasts.find((p) => p.node_id === nodeId);
      const base = history.length > 0 ? new Date(history[history.length - 1].timestamp) : null;
      const prediction: ForecastPoint[] =
        ofNode && base
          ? ofNode.forecasts.map((p) => ({
              timestamp: new Date(base.getTime() + p.hour * 3600000).toISOString(),
              predicted_demand_ls: p.demand_ls,
              interval_lower: null,
              interval_upper: null,
            }))
          : [];

      return {
        node_id: nodeId,
        model_trained: predRes.data.model_trained,
        trained_at: predRes.data.trained_at ?? null,
        history,
        prediction,
        modelVersion: predRes.data.model_trained ? "N-HiTS global" : null,
        validation_mae: null,
        validation_rmse: null,
        interval_coverage: null,
        without_telemetry: predRes.data.without_telemetry ?? false,
        message: predRes.data.message ?? null,
      };
    },
    refetchInterval: 3600000,
    staleTime: 1800000,
    enabled: !!nodeId && (DEMO_MODE || networkId != null),
  });
}
