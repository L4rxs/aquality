// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

/** Estado de un sensor frente a su banda normal (GET /telemetria/sensores). */
export type EstadoSensor = "normal" | "bajo" | "alto" | "sin_conexion";

export type Sensor = {
  nodo_id: string;
  tipo: "presion" | "caudal" | "cloro";
  nombre: string;
  unidad: string;
  valor: number | null;
  ultima_lectura: string;
  /** 24 valores horarios; null = hora sin lectura (no se interpola). */
  serie: (number | null)[];
  minimo_24h: number | null;
  maximo_24h: number | null;
  tendencia_por_hora: number | null;
  banda: { min: number | null; max: number | null; fuente: string | null };
  estado: EstadoSensor;
  lon: number | null;
  lat: number | null;
};

export type ResumenTelemetria = {
  sin_datos: boolean;
  mensaje: string | null;
  horas: string[];
  sensores: Sensor[];
};

/** Tarjetas de sensor de la red: solo mediciones reales, nunca series de ejemplo. */
export function useTelemetria(redId: number | null) {
  return useQuery<ResumenTelemetria>({
    queryKey: ["telemetria-sensores", redId],
    enabled: redId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<ResumenTelemetria>("/telemetria/sensores", { params: { red_id: redId } });
      return data;
    },
    refetchInterval: 60_000,
    staleTime: 30_000,
  });
}
