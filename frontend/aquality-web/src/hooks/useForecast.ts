// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoForecast } from "@/lib/demo/overviewDemo";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";

export type HistoricoPoint = {
  timestamp: string;
  demanda_ls: number;
};

export type PrediccionPoint = {
  timestamp: string;
  demanda_pred_ls: number;
  /** El backend actual no calcula intervalos de confianza → null */
  lower_ic: number | null;
  upper_ic: number | null;
};

export type ForecastResponse = {
  nodo_id: string;
  /** false si no existe un modelo N-HiTS entrenado en el servidor */
  modelo_entrenado: boolean;
  fecha_entrenamiento: string | null;
  /** Demanda simulada real (resultados_simulacion) de las últimas 48 h */
  historico: HistoricoPoint[];
  prediccion: PrediccionPoint[];
  modelo_version: string | null;
  /** Métricas de validación: el backend aún no las expone → null (nunca se estiman) */
  mae_validacion: number | null;
  rmse_validacion: number | null;
  cobertura_ic: number | null;
  /** F5: sin telemetría de caudal suficiente no hay pronóstico */
  sin_telemetria: boolean;
  mensaje: string | null;
};

type RespuestaPrediccion = {
  modelo_entrenado: boolean;
  fecha_entrenamiento?: string | null;
  sin_telemetria?: boolean;
  mensaje?: string | null;
  predicciones: Array<{ nodo_id: string; predicciones: Array<{ hora: number; demanda_ls: number }> }>;
};

/**
 * Predicción N-HiTS del nodo (GET /kpis/prediccion_demanda?nodos=...) + histórico
 * real del nodo (GET /red/nodos/{id}/serie). Si no hay modelo entrenado se
 * devuelve modelo_entrenado=false y listas vacías; si la API falla, la consulta
 * queda en error. Nunca se rellenan valores.
 */
export function useForecast(nodoId: string) {
  const redId = useActiveNetworkId();

  return useQuery<ForecastResponse>({
    queryKey: ["forecast", redId, nodoId],
    queryFn: async () => {
      if (DEMO_MODE) return getDemoForecast(nodoId);

      const [predRes, serieRes] = await Promise.all([
        apiClient.get<RespuestaPrediccion>("/kpis/prediccion_demanda", { params: { nodos: nodoId, red_id: redId } }),
        apiClient.get(`/red/nodos/${encodeURIComponent(nodoId)}/serie`, {
          params: { red_id: redId, horas: 48 },
        }),
      ]);

      const historico: HistoricoPoint[] = (serieRes.data?.puntos ?? [])
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        .filter((p: any) => typeof p.demanda_lps === "number")
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        .map((p: any) => ({ timestamp: p.timestamp, demanda_ls: p.demanda_lps }));

      const delNodo = predRes.data.predicciones.find((p) => p.nodo_id === nodoId);
      const base = historico.length > 0 ? new Date(historico[historico.length - 1].timestamp) : null;
      const prediccion: PrediccionPoint[] =
        delNodo && base
          ? delNodo.predicciones.map((p) => ({
              timestamp: new Date(base.getTime() + p.hora * 3600000).toISOString(),
              demanda_pred_ls: p.demanda_ls,
              lower_ic: null,
              upper_ic: null,
            }))
          : [];

      return {
        nodo_id: nodoId,
        modelo_entrenado: predRes.data.modelo_entrenado,
        fecha_entrenamiento: predRes.data.fecha_entrenamiento ?? null,
        historico,
        prediccion,
        modelo_version: predRes.data.modelo_entrenado ? "N-HiTS global" : null,
        mae_validacion: null,
        rmse_validacion: null,
        cobertura_ic: null,
        sin_telemetria: predRes.data.sin_telemetria ?? false,
        mensaje: predRes.data.mensaje ?? null,
      };
    },
    refetchInterval: 3600000,
    staleTime: 1800000,
    enabled: !!nodoId && (DEMO_MODE || redId != null),
  });
}
