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
  /** El backend actual no calcula intervalos de confianza → null */
  interval_lower: number | null;
  interval_upper: number | null;
};

export type ForecastResponse = {
  node_id: string;
  /** false si no existe un modelo N-HiTS entrenado en el servidor */
  model_trained: boolean;
  trained_at: string | null;
  /** Demanda simulada real (resultados_simulacion) de las últimas 48 h */
  history: HistoryPoint[];
  prediction: ForecastPoint[];
  modelVersion: string | null;
  /** Métricas de validación: el backend aún no las expone → null (nunca se estiman) */
  validation_mae: number | null;
  validation_rmse: number | null;
  interval_coverage: number | null;
  /** F5: sin telemetría de caudal suficiente no hay pronóstico */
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
 * Predicción N-HiTS del nodo (GET /kpis/demand-forecast?nodos=...) + histórico
 * real del nodo (GET /network-elements/nodes/{id}/series). Si no hay modelo entrenado se
 * devuelve modelo_entrenado=false y listas vacías; si la API falla, la consulta
 * queda en error. Nunca se rellenan valores.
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
