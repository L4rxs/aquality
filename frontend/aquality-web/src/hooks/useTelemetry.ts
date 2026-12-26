// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

/** Estado de un sensor frente a su banda normal (GET /telemetry/sensors). */
export type SensorStatus = "normal" | "bajo" | "alto" | "sin_conexion";

export type Sensor = {
  node_id: string;
  type: "presion" | "caudal" | "cloro";
  name: string;
  unit: string;
  value: number | null;
  last_reading: string;
  /** 24 valores horarios; null = hora sin lectura (no se interpola). */
  series: (number | null)[];
  minimum_24h: number | null;
  maximum_24h: number | null;
  hourly_trend: number | null;
  band: { min: number | null; max: number | null; source: string | null };
  status: SensorStatus;
  lon: number | null;
  lat: number | null;
};

export type TelemetrySummary = {
  no_data: boolean;
  message: string | null;
  hours: string[];
  sensors: Sensor[];
};

/** Tarjetas de sensor de la red: solo mediciones reales, nunca series de ejemplo. */
export function useTelemetry(networkId: number | null) {
  return useQuery<TelemetrySummary>({
    queryKey: ["telemetry-sensors", networkId],
    enabled: networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<TelemetrySummary>("/telemetry/sensors", { params: { network_id: networkId } });
      return data;
    },
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
}
