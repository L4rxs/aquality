// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// F5: la IA solo trabaja sobre telemetría real. GET /ai/status dice, por red,
// si hay sensores suficientes para detectar anomalías y para pronosticar.

export const NO_DETECTION_SENSORS = "Sin datos de sensores: la detección requiere telemetría real";
export const NO_FORECAST_SENSORS = "Sin datos de sensores: el pronóstico requiere telemetría real";

type Coverage = {
  sensors: number;
  enough_sensors: number;
  max_hours: number;
  required_hours: number;
  window_days: number;
  since: string | null;
  until: string | null;
};

export type AiStatus = {
  network_id: number;
  source: string;
  detection: { is_available: boolean; message: string | null; pressure: Coverage };
  forecast: { is_available: boolean; message: string | null; flow: Coverage };
};

export function useAiStatus(networkId: number | null | undefined) {
  return useQuery<AiStatus>({
    queryKey: ["ai-status", networkId],
    queryFn: async () => (await apiClient.get<AiStatus>("/ai/status", { params: { network_id: networkId } })).data,
    enabled: networkId != null,
    refetchInterval: 300000,
    staleTime: 120000,
  });
}
