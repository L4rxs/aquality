// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

// Estado de presión de la red según la última simulación (paso 0 de F9).
// Única fuente del panel de /mapa, del contador de la barra superior y de los
// ■/▲ de presión en el mapa: las alertas agrupadas vigentes de F5 con sus
// nodos y los umbrales de auditoria_reglas (GET /network-elements/pressure-status).

export type NodeOutside = { node_id: string; pressure_mwc: number };

export type PressureSummary = {
  /** Nodos fuera del umbral; `null` si no hay regla (p. ej. red sin población). */
  count: number | null;
  without_rule: boolean;
  note?: string | null;
  evaluated: number | null;
  threshold_mwc: number | null;
  period: { start: string; end: string } | null;
  nodes: NodeOutside[];
  /** false si los resultados del periodo cambiaron después de la alerta (el mapa marca los actuales). */
  nodes_match?: boolean;
};

export type PressureAlert = {
  id: number;
  type: "presion_baja" | "presion_alta";
  severity: string;
  description: string;
  suggested_action: string | null;
  created_at: string;
  period: { start: string; end: string } | null;
  affected_nodes: number | null;
  worst: NodeOutside[];
};

export type PressureStatus = {
  network_id: number;
  source: string;
  thresholds: { minimum: number | null; maximum: number | null };
  below_minimum: PressureSummary;
  above_maximum: PressureSummary;
  alerts: PressureAlert[];
};

export function usePressureStatus(networkId: number | null | undefined) {
  return useQuery<PressureStatus>({
    queryKey: ["pressure-status", networkId],
    queryFn: async () =>
      (await apiClient.get<PressureStatus>("/network-elements/pressure-status", { params: { network_id: networkId } })).data,
    // Sin red elegida no hay estado (nunca una red supuesta); la demo no tiene API.
    enabled: networkId != null && !DEMO_MODE,
    // La simulación es horaria: refrescar cada 5 min basta.
    refetchInterval: 300_000,
    staleTime: 60_000,
  });
}
