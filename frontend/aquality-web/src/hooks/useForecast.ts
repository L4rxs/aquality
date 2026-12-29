// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoForecast } from "@/lib/demo/overviewDemo";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import type { SeriesPoint } from "@/hooks/useNetworkNodes";
import { forecastModelName } from "@/lib/forecastModels";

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
  /** false if there is no valid forecast of the node; `message` says why */
  model_trained: boolean;
  trained_at: string | null;
  /** Real simulated demand (simulation_results) of the last 48 h */
  history: HistoryPoint[];
  prediction: ForecastPoint[];
  modelVersion: string | null;
  /** Mean absolute error of the published model over the validation windows, in L/s */
  validation_mae: number | null;
  /** Mean absolute error of repeating last week, over the same windows */
  baseline_mae: number | null;
  /** null = there is no forecast */
  beats_baseline: boolean | null;
  /** The backend does not compute them → null (never estimated) */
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
  forecasts: Array<{
    node_id: string;
    model: string;
    mae: number;
    baseline_mae: number;
    beats_baseline: boolean;
    message?: string | null;
    forecasts: Array<{ hour: number; demand_ls: number; timestamp: string }>;
  }>;
};

/**
 * Forecast of the flow measured at the node (GET /kpis/demand-forecast?nodes=...) + demand simulated at
 * the node (GET /network-elements/nodes/{id}/series). They are different things: one is never joined to
 * the other. Each forecast hour keeps the time the server gives it. Without a valid forecast it returns
 * model_trained=false, no hours and the reason; if the API fails, the query stays in error.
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
      const prediction: ForecastPoint[] = (ofNode?.forecasts ?? []).map((p) => ({
        timestamp: p.timestamp,
        predicted_demand_ls: p.demand_ls,
        interval_lower: null,
        interval_upper: null,
      }));

      return {
        node_id: nodeId,
        model_trained: predRes.data.model_trained,
        trained_at: predRes.data.trained_at ?? null,
        history,
        prediction,
        modelVersion: ofNode ? forecastModelName(ofNode.model) : null,
        validation_mae: ofNode?.mae ?? null,
        baseline_mae: ofNode?.baseline_mae ?? null,
        beats_baseline: ofNode?.beats_baseline ?? null,
        validation_rmse: null,
        interval_coverage: null,
        without_telemetry: predRes.data.without_telemetry ?? false,
        message: ofNode?.message ?? predRes.data.message ?? null,
      };
    },
    refetchInterval: 3600000,
    staleTime: 1800000,
    enabled: !!nodeId && (DEMO_MODE || networkId != null),
  });
}
