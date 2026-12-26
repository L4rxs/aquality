// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import type { PressureThresholds, ValidationThresholds } from "@/lib/maplibre/styles";

// F5: los umbrales de presión del mapa salen de auditoria_reglas (mínima del
// Art. 61 según la población de la red y máxima estática del Art. 62).
// Sin regla, el valor llega null y no se marca ningún nodo.

type Threshold = { value: number | null; rule: string | null; note: string; status: string | null };
export type ThresholdsResponse = {
  network_id: number;
  minimum: Threshold;
  maximum: Threshold;
  /** F6: |medido − simulado| de la validación de campo (▲ advertencia, ■ alarma) */
  validation?: { warning: Threshold; alarm: Threshold };
};

// En la demostración no hay API: se usan los valores de la Res. 0330 rotulados como demo.
const DEMO: ThresholdsResponse = {
  network_id: 0,
  minimum: { value: 15, rule: "P_MIN_DIN_MAS_12500 (demo)", note: "Res. 0330 de 2017 Art. 61", status: "confirmado" },
  maximum: { value: 50, rule: "P_MAX_EST (demo)", note: "Res. 0330 de 2017 Art. 62", status: "confirmado" },
  validation: {
    warning: { value: 2, rule: "VALIDACION_DELTA_ADVERTENCIA (demo)", note: "Criterio de operación", status: "pendiente_revision_ingeniero" },
    alarm: { value: 5, rule: "VALIDACION_DELTA_ALARMA (demo)", note: "Criterio de operación", status: "pendiente_revision_ingeniero" },
  },
};

export function usePressureThresholds(networkId: number | null | undefined) {
  const q = useQuery<ThresholdsResponse>({
    queryKey: ["pressure-thresholds", networkId],
    queryFn: async () =>
      DEMO_MODE
        ? DEMO
        : (await apiClient.get<ThresholdsResponse>("/network-elements/pressure-thresholds", { params: { network_id: networkId } })).data,
    enabled: networkId != null,
    staleTime: 300000,
  });
  const minimum = q.data?.minimum.value ?? null;
  const maximum = q.data?.maximum.value ?? null;
  // Objeto estable mientras no cambien los valores (dependencia de efectos)
  const thresholds: PressureThresholds = useMemo(() => ({ minimum, maximum }), [minimum, maximum]);
  return { ...q, thresholds };
}

/** Umbrales de validación de campo de auditoria_reglas (F6), con el mismo pedido que los de presión. */
export function useValidationThresholds(networkId: number | null | undefined) {
  const q = usePressureThresholds(networkId);
  const warning = q.data?.validation?.warning.value ?? null;
  const alarm = q.data?.validation?.alarm.value ?? null;
  const validation: ValidationThresholds = useMemo(() => ({ warning, alarm }), [warning, alarm]);
  return { ...q, validation };
}
