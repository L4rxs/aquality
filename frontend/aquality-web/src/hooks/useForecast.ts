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
  analytics_enabled: boolean;
  trained_at: string | null;
  /** Real simulated demand (simulation_results) of the last 48 h */
  history: HistoryPoint[];
  prediction: ForecastPoint[];
  modelVersion: string | null;
  baselineModel: string | null;
  /** Mean absolute error of the published model over the validation windows, in L/s */
  validation_mae: number | null;
  /** Mean absolute error of repeating last week, over the same windows */
  baseline_mae: number | null;
  /** Validation WAPE as percentage (0-100); null if flow is zero or no run */
  validation_wape_pct: number | null;
  /** Validation sMAPE as percentage (0-100); null if unavailable */
  validation_smape_pct: number | null;
  /** Relative error vs repeating last week (< 1 is better) */
  validation_mase: number | null;
  validation_windows: number | null;
  /** null = there is no forecast */
  beats_baseline: boolean | null;
  /** The backend does not compute them → null (never estimated) */
  validation_rmse: number | null;
  interval_coverage: number | null;
  /** F5: without enough flow telemetry there is no forecast */
  without_telemetry: boolean;
  message: string | null;
};

type AnalyticsForecastErrors = {
  mae?: number | null;
  smape?: number | null;
  wape?: number | null;
  mase?: number | null;
};

type AnalyticsForecastRun = {
  id: number;
  node_id: string;
  model: string;
  baseline_model: string;
  validation_windows: number;
  mae: number;
  baseline_mae: number;
  beats_baseline: boolean;
  message?: string | null;
  metrics: Record<string, AnalyticsForecastErrors>;
  created_at: string;
};

type AnalyticsForecastPayload = {
  network_id: number;
  is_available: boolean;
  analytics_enabled: boolean;
  message?: string | null;
  sensors: Array<{
    node_id: string;
    run: AnalyticsForecastRun | null;
    hours: Array<{ timestamp: string; demand_ls: number }>;
    message?: string | null;
  }>;
};

function toPct(fraction: number | null | undefined): number | null {
  return typeof fraction === "number" && Number.isFinite(fraction) ? fraction * 100 : null;
}

/**
 * Forecast of the flow measured at the node (GET /analytics/forecast) + demand simulated at
 * the node (GET /network-elements/nodes/{id}/series). They are different things: one is never joined to
 * the other. Each forecast hour keeps the time the server gives it. Accessible to all 4 roles.
 */
export function useForecast(nodeId: string) {
  const networkId = useActiveNetworkId();

  return useQuery<ForecastResponse>({
    queryKey: ["forecast", networkId, nodeId],
    queryFn: async () => {
      if (DEMO_MODE) return getDemoForecast(nodeId);

      const [predRes, seriesResponse] = await Promise.all([
        apiClient.get<AnalyticsForecastPayload>("/analytics/forecast", {
          params: { node_id: nodeId, network_id: networkId },
        }),
        apiClient.get<{ points: SeriesPoint[] }>(`/network-elements/nodes/${encodeURIComponent(nodeId)}/series`, {
          params: { network_id: networkId, hours: 48 },
        }),
      ]);

      const history: HistoryPoint[] = (seriesResponse.data?.points ?? [])
        .filter((p): p is SeriesPoint & { demand_lps: number } => typeof p.demand_lps === "number")
        .map((p) => ({ timestamp: p.timestamp, demand_ls: p.demand_lps }));

      const sensor = predRes.data.sensors.find((s) => s.node_id === nodeId);
      const run = sensor?.run ?? null;
      const hours = sensor?.hours ?? [];
      const prediction: ForecastPoint[] = hours.map((p) => ({
        timestamp: p.timestamp,
        predicted_demand_ls: p.demand_ls,
        interval_lower: null,
        interval_upper: null,
      }));
      const modelMetrics = run ? run.metrics?.[run.model] : undefined;
      const message = sensor?.message ?? predRes.data.message ?? null;
      const withoutTelemetry =
        hours.length === 0 &&
        !!message &&
        message.startsWith("Sin datos de sensores");

      return {
        node_id: nodeId,
        model_trained: Boolean(run && hours.length > 0),
        analytics_enabled: Boolean(predRes.data.analytics_enabled),
        trained_at: run?.created_at ?? null,
        history,
        prediction,
        modelVersion: run ? forecastModelName(run.model) : null,
        baselineModel: run ? forecastModelName(run.baseline_model) : null,
        validation_mae: run?.mae ?? null,
        baseline_mae: run?.baseline_mae ?? null,
        validation_wape_pct: toPct(modelMetrics?.wape),
        validation_smape_pct: toPct(modelMetrics?.smape),
        validation_mase: modelMetrics?.mase ?? null,
        validation_windows: run?.validation_windows ?? null,
        beats_baseline: run?.beats_baseline ?? null,
        validation_rmse: null,
        interval_coverage: null,
        without_telemetry: withoutTelemetry,
        message,
      };
    },
    refetchInterval: 3600000,
    staleTime: 1800000,
    enabled: !!nodeId && (DEMO_MODE || networkId != null),
  });
}
