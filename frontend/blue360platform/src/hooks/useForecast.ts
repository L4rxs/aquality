import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoForecast } from "@/lib/demo/overviewDemo";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { toast } from "sonner";

export type HistoricoPoint = {
  timestamp: string;
  demanda_ls: number;
};

export type PrediccionPoint = {
  timestamp: string;
  demanda_pred_ls: number;
  lower_ic: number;
  upper_ic: number;
};

export type ForecastResponse = {
  nodo_id: string;
  historico: HistoricoPoint[];
  prediccion: PrediccionPoint[];
  modelo_version: string;
  mae_validacion: number;
  rmse_validacion: number;
  cobertura_ic: number;
};

// Hook useForecast para cargar la predicción N-HiTS de un nodo específico
export function useForecast(nodoId: string) {
  return useQuery<ForecastResponse>({
    queryKey: ["forecast", nodoId],
    queryFn: async () => {
      if (!nodoId) {
        throw new Error("nodo_id es requerido para cargar predicciones N-HiTS");
      }

      if (DEMO_MODE) return getDemoForecast(nodoId);

      console.log(`[BLUE360] Consultando predicción N-HiTS para el nodo: ${nodoId}...`);
      
      try {
        const response = await apiClient.get<ForecastResponse>("/kpis/prediccion_demanda", {
          params: {
            nodo_id: nodoId,
            horas: 24,
          },
        });

        console.log(`[BLUE360] Predicciones de demanda obtenidas exitosamente del backend para el nodo: ${nodoId}.`);
        return response.data;
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      } catch (error) {
        console.warn(`[BLUE360] Conexión rechazada en useForecast para el nodo ${nodoId} (Redirigiendo o backend offline).`);
        return {
          nodo_id: nodoId,
          historico: [],
          prediccion: [],
          modelo_version: "offline",
          mae_validacion: 0,
          rmse_validacion: 0,
          cobertura_ic: 0
        };
      }
    },
    refetchInterval: 3600000, // Refrescar cada hora (N-HiTS corre en bloques horarios - R12)
    staleTime: 1800000,
    enabled: !!nodoId, // Solo disparar cuando haya un nodo activo
  });
}
