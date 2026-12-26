// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AlertDto } from "@/hooks/useActiveAlerts";

// AI alerts over real telemetry (GET /alerts?origin=ia_telemetria). F5: the alerts of the
// simulation (result of the model) and the historical ones of the AI run over the simulation are
// not anomalies detected in sensors and are not shown here. If the API fails, the query stays in
// error.

export type Anomaly = {
  id: number;
  node_id: string;
  type: "presion_baja" | "rotura_probable" | "demanda_anomala" | "patron_atipico";
  severity: "critical" | "warning" | "info";
  description: string;
  /** STUMPY discord score (Matrix Profile distance) */
  discord_score: number | null;
  /** Reference: largest distance within the historical pattern of the sensor */
  reference: number | null;
  created_at: string;
  /** Coordinates of the node (null if the node has no geometry) */
  lat: number | null;
  lon: number | null;
};

// STUMPY alerts (Matrix Profile) over real telemetry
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
    enabled: networkId != null, // without a network none is assumed
    refetchInterval: 60000, // Refresh automatically every minute (rule R12 / smart polling)
    staleTime: 45000,
  });
}
