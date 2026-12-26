// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AlertDto } from "@/hooks/useActiveAlerts";

// Alertas de la IA sobre telemetría real (GET /alerts?origen=ia_telemetria).
// F5: las alertas de la simulación (resultado del modelo) y las históricas de
// la IA corrida sobre la simulación no son anomalías detectadas en sensores y
// no se muestran aquí. Si la API falla, la consulta queda en error.

export type Anomaly = {
  id: number;
  node_id: string;
  type: "presion_baja" | "rotura_probable" | "demanda_anomala" | "patron_atipico";
  severity: "critical" | "warning" | "info";
  description: string;
  /** Puntaje de discordancia STUMPY (distancia del Matrix Profile) */
  discord_score: number | null;
  /** Referencia: mayor distancia dentro del patrón histórico del sensor */
  reference: number | null;
  created_at: string;
  /** Coordenadas del nodo (null si el nodo no tiene geometría) */
  lat: number | null;
  lon: number | null;
};

// Alertas de STUMPY (Matrix Profile) sobre telemetría real
export function useAnomalies(networkId: number | null) {
  return useQuery<Anomaly[]>({
    queryKey: ["anomalies", networkId],
    queryFn: async () => {
      const response = await apiClient.get<{ alerts: AlertDto[] }>("/alerts", {
        params: { is_acknowledged: false, is_active: true, limit: 100, network_id: networkId, origin: "ia_telemetria" },
      });
      return (response.data.alerts ?? [])
        .filter((a) => a.origin === "ia_telemetria")
        .filter((a) => ["presion_baja", "rotura_probable", "demanda_anomala", "patron_atipico"].includes(a.type))
        .map((a) => ({
          id: a.id,
          node_id: a.node_id ?? "",
          type: a.type as Anomaly["type"],
          severity:
            a.severity === "critical" || a.severity === "alta"
              ? "critical"
              : a.severity === "warning"
              ? "warning"
              : "info",
          description: a.description,
          discord_score: typeof a.detail?.score === "number" ? a.detail.score : null,
          reference: typeof a.detail?.reference === "number" ? a.detail.reference : null,
          created_at: a.created_at,
          lat: typeof a.lat === "number" ? a.lat : null,
          lon: typeof a.lon === "number" ? a.lon : null,
        }));
    },
    enabled: networkId != null, // sin red no se supone ninguna
    refetchInterval: 60000, // Refrescar automáticamente cada minuto (Regla R12 / Polling inteligente)
    staleTime: 45000,
  });
}
