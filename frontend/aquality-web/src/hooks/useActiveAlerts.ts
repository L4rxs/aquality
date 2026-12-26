// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

/** Fila de GET /alerts tal como la envía la API. */
export type AlertDto = {
  id: number;
  node_id: string | null;
  type: string;
  severity: string;
  origin: string | null;
  description: string;
  created_at: string;
  lat: number | null;
  lon: number | null;
  detail: { score?: number; reference?: number; affected_nodes?: number } | null;
};

/** Alerta vigente de cualquier origen (GET /alerts?activa=true). */
export type ActiveAlert = {
  id: number;
  node_id: string | null;
  type: string;
  severity: "critical" | "warning" | "info";
  origin: string;
  description: string;
  created_at: string;
  lat: number | null;
  lon: number | null;
  /** Alerta agrupada de la simulación: cuántos nudos toca (`detalle.nodos_afectados`). */
  affected_nodes?: number | null;
};

/** Un grupo de alertas del mismo tipo, severidad y origen. */
export type AlertGroup = {
  key: string;
  type: string;
  severity: ActiveAlert["severity"];
  origin: string;
  alerts: ActiveAlert[];
  nodes: string[];
  lastOne: string;
  /** Suma de nudos de las alertas agrupadas de la simulación; null si ninguna lo dice. */
  affectedNodes: number | null;
};

const PRIORITY: Record<ActiveAlert["severity"], number> = { critical: 0, warning: 1, info: 2 };

export const TYPE_NAME: Record<string, string> = {
  presion_baja: "Presión baja",
  presion_alta: "Presión alta",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
  cloro_bajo: "Cloro bajo",
  sin_servicio: "Sin servicio",
  desviacion_telemetria: "Desviación entre telemetría y modelo",
};

/** F24c (D-M2-11): nombre para personas de un tipo de alerta; nunca el código interno. */
export function alertTypeName(type: string): string {
  if (TYPE_NAME[type]) return TYPE_NAME[type];
  const text = type.replace(/_/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const ORIGIN_NAME: Record<string, string> = {
  simulacion: "simulación",
  telemetria: "telemetría",
  ia_telemetria: "detector sobre telemetría",
  ia_sobre_simulacion: "detector sobre la simulación",
  manual: "registro manual",
};

export function severityOf(s: string, type?: string, origin?: string): ActiveAlert["severity"] {
  // F24c (D-M2-9): presión bajo la mínima del art. 61 en la simulación es alarma (■), como en
  // el mapa y la barra superior, aunque la alerta se haya emitido antes como advertencia.
  if (type === "presion_baja" && origin === "simulacion") return "critical";
  return s === "critical" || s === "alta" ? "critical" : s === "warning" ? "warning" : "info";
}

/**
 * Agrupa las alertas por tipo, severidad y origen. Orden: alarmas primero,
 * luego advertencias e informativas; dentro de cada severidad, el grupo más
 * numeroso y después el más reciente.
 */
export function groupAlerts(alerts: ActiveAlert[]): AlertGroup[] {
  const groups = new Map<string, AlertGroup>();
  for (const a of alerts) {
    const key = `${a.severity}|${a.type}|${a.origin}`;
    const g = groups.get(key) ?? {
      key,
      type: a.type,
      severity: a.severity,
      origin: a.origin,
      alerts: [],
      nodes: [],
      lastOne: a.created_at,
      affectedNodes: null,
    };
    g.alerts.push(a);
    if (a.affected_nodes != null) g.affectedNodes = (g.affectedNodes ?? 0) + a.affected_nodes;
    if (a.node_id && !g.nodes.includes(a.node_id)) g.nodes.push(a.node_id);
    if (a.created_at > g.lastOne) g.lastOne = a.created_at;
    groups.set(key, g);
  }
  return [...groups.values()].sort(
    (x, y) =>
      PRIORITY[x.severity] - PRIORITY[y.severity] ||
      y.alerts.length - x.alerts.length ||
      y.lastOne.localeCompare(x.lastOne)
  );
}

/** Alertas vigentes de la red, de todos los orígenes, para la vista agrupada. */
export function useActiveAlerts(networkId: number | null) {
  return useQuery<ActiveAlert[]>({
    queryKey: ["active-alerts", networkId],
    enabled: networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<{ alerts: AlertDto[] }>("/alerts", {
        params: { is_active: true, limit: 200, network_id: networkId },
      });
      return (data.alerts ?? []).map((a) => ({
        id: a.id,
        node_id: a.node_id ?? null,
        type: a.type,
        severity: severityOf(a.severity, a.type, a.origin ?? "manual"),
        origin: a.origin ?? "manual",
        description: a.description,
        created_at: a.created_at,
        lat: typeof a.lat === "number" ? a.lat : null,
        lon: typeof a.lon === "number" ? a.lon : null,
        affected_nodes: typeof a.detail?.affected_nodes === "number" ? a.detail.affected_nodes : null,
      }));
    },
    refetchInterval: 60_000,
    staleTime: 45_000,
  });
}
