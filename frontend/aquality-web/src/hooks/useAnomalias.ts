// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AlertDto } from "@/hooks/useAlertasActivas";

// Alertas de la IA sobre telemetría real (GET /alertas?origen=ia_telemetria).
// F5: las alertas de la simulación (resultado del modelo) y las históricas de
// la IA corrida sobre la simulación no son anomalías detectadas en sensores y
// no se muestran aquí. Si la API falla, la consulta queda en error.

export type Anomalia = {
  id: number;
  nodo_id: string;
  tipo: "presion_baja" | "rotura_probable" | "demanda_anomala" | "patron_atipico";
  severidad: "critical" | "warning" | "info";
  descripcion: string;
  /** Puntaje de discordancia STUMPY (distancia del Matrix Profile) */
  discord_score: number | null;
  /** Referencia: mayor distancia dentro del patrón histórico del sensor */
  referencia: number | null;
  creada_en: string;
  /** Coordenadas del nodo (null si el nodo no tiene geometría) */
  lat: number | null;
  lon: number | null;
};

// Alertas de STUMPY (Matrix Profile) sobre telemetría real
export function useAnomalias(redId: number | null) {
  return useQuery<Anomalia[]>({
    queryKey: ["anomalias", redId],
    queryFn: async () => {
      const response = await apiClient.get<{ alertas: AlertDto[] }>("/alertas", {
        params: { atendida: false, activa: true, limit: 100, red_id: redId, origen: "ia_telemetria" },
      });
      return (response.data.alertas ?? [])
        .filter((a) => a.origen === "ia_telemetria")
        .filter((a) => ["presion_baja", "rotura_probable", "demanda_anomala", "patron_atipico"].includes(a.tipo))
        .map((a) => ({
          id: a.id,
          nodo_id: a.nodo_id ?? "",
          tipo: a.tipo as Anomalia["tipo"],
          severidad:
            a.severidad === "critical" || a.severidad === "alta"
              ? "critical"
              : a.severidad === "warning"
              ? "warning"
              : "info",
          descripcion: a.descripcion,
          discord_score: typeof a.detalle?.puntaje === "number" ? a.detalle.puntaje : null,
          referencia: typeof a.detalle?.referencia === "number" ? a.detalle.referencia : null,
          creada_en: a.created_at,
          lat: typeof a.lat === "number" ? a.lat : null,
          lon: typeof a.lon === "number" ? a.lon : null,
        }));
    },
    enabled: redId != null, // sin red no se supone ninguna
    refetchInterval: 60000, // Refrescar automáticamente cada minuto (Regla R12 / Polling inteligente)
    staleTime: 45000,
  });
}
