// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// F5: la IA solo trabaja sobre telemetría real. GET /ia/estado dice, por red,
// si hay sensores suficientes para detectar anomalías y para pronosticar.

export const SIN_SENSORES_DETECCION = "Sin datos de sensores: la detección requiere telemetría real";
export const SIN_SENSORES_PRONOSTICO = "Sin datos de sensores: el pronóstico requiere telemetría real";

type Cobertura = {
  sensores: number;
  sensores_suficientes: number;
  horas_max: number;
  horas_requeridas: number;
  ventana_dias: number;
  desde: string | null;
  hasta: string | null;
};

export type EstadoIA = {
  red_id: number;
  fuente: string;
  deteccion: { disponible: boolean; mensaje: string | null; presion: Cobertura };
  pronostico: { disponible: boolean; mensaje: string | null; caudal: Cobertura };
};

export function useEstadoIA(redId: number | null | undefined) {
  return useQuery<EstadoIA>({
    queryKey: ["estado-ia", redId],
    queryFn: async () => (await apiClient.get<EstadoIA>("/ia/estado", { params: { red_id: redId } })).data,
    enabled: redId != null,
    refetchInterval: 300000,
    staleTime: 120000,
  });
}
