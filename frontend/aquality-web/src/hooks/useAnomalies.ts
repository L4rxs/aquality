// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { AlertDto } from "@/hooks/useActiveAlerts";

// Alerts over real telemetry: STUMPY (origin=ia_telemetria) and E1b analytics (origin=analitica).
// Alerts of the simulation are not telemetry anomalies and are not shown here.

const TELEMETRY_TYPES = [
  "presion_baja",
  "rotura_probable",
  "demanda_anomala",
  "patron_atipico",
  "caudal_nocturno_alto",
  "residuo_persistente",
];

export type Anomaly = {
  id: number;
  node_id: string;
  origin: "ia_telemetria" | "analitica";
  type:
    | "presion_baja"
    | "rotura_probable"
    | "demanda_anomala"
    | "patron_atipico"
    | "caudal_nocturno_alto"
    | "residuo_persistente";
  severity: "critical" | "warning" | "info";
  description: string;
  /** STUMPY discord score or analytics CUSUM value */
  discord_score: number | null;
  /** Reference: pattern distance reference (STUMPY) or CUSUM limit h (analytics) */
  reference: number | null;
  created_at: string;
  /** Coordinates of the node (null if the node has no geometry) */
  lat: number | null;
  lon: number | null;
};

function mapAlert(a: AlertDto, fallbackOrigin: Anomaly["origin"]): Anomaly {
  const origin: Anomaly["origin"] = a.origin === "analitica" ? "analitica" : fallbackOrigin;
  const detail = a.detail;
  const score =
    typeof detail?.score === "number"
      ? detail.score
      : typeof detail?.evidence?.cusum === "number"
      ? detail.evidence.cusum
      : typeof detail?.cusum === "number"
      ? detail.cusum
      : null;
  const reference =
    typeof detail?.reference === "number"
      ? detail.reference
      : typeof detail?.parameters?.h === "number"
      ? detail.parameters.h
      : typeof detail?.limit === "number"
      ? detail.limit
      : null;

  return {
    id: a.id,
    node_id: a.node_id ?? "",
    origin,
    type: a.type as Anomaly["type"],
    severity:
      a.severity === "critical" || a.severity === "alta"
        ? "critical"
        : a.severity === "warning"
        ? "warning"
        : "info",
    description: a.description,
    discord_score: score,
    reference,
    created_at: a.created_at,
    lat: typeof a.lat === "number" ? a.lat : null,
    lon: typeof a.lon === "number" ? a.lon : null,
  };
}

// STUMPY and analytics alerts over real telemetry
export function useAnomalies(networkId: number | null) {
  return useQuery<Anomaly[]>({
    queryKey: ["anomalies", networkId],
    queryFn: async () => {
      const common = { is_acknowledged: false, is_active: true, limit: 100, network_id: networkId };
      const [aiRes, analyticsRes] = await Promise.all([
        apiClient.get<{ alerts: AlertDto[] }>("/alerts", {
          params: { ...common, origin: "ia_telemetria" },
        }),
        apiClient.get<{ alerts: AlertDto[] }>("/alerts", {
          params: { ...common, origin: "analitica" },
        }),
      ]);

      const merged = [
        ...(aiRes.data.alerts ?? [])
          .filter((a) => a.origin === "ia_telemetria")
          .filter((a) => TELEMETRY_TYPES.includes(a.type))
          .map((a) => mapAlert(a, "ia_telemetria")),
        ...(analyticsRes.data.alerts ?? [])
          .filter((a) => a.origin === "analitica")
          .filter((a) => TELEMETRY_TYPES.includes(a.type))
          .map((a) => mapAlert(a, "analitica")),
      ];

      const seen = new Set<number>();
      return merged.filter((a) => {
        if (seen.has(a.id)) return false;
        seen.add(a.id);
        return true;
      });
    },
    enabled: networkId != null, // without a network none is assumed
    refetchInterval: 60000, // Refresh automatically every minute (rule R12 / smart polling)
    staleTime: 45000,
  });
}
