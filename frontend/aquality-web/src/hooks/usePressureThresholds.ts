// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import type { PressureThresholds, ValidationThresholds } from "@/lib/maplibre/styles";

// F5: the pressure thresholds of the map come from audit_rules (minimum of Art. 61 according to the
// population of the network and static maximum of Art. 62). Without a rule the value arrives null
// and no node is marked.

type Threshold = { value: number | null; rule: string | null; note: string; status: string | null };
export type ThresholdsResponse = {
  network_id: number;
  minimum: Threshold;
  maximum: Threshold;
  /** F6: |measured − simulated| of the field validation (▲ warning, ■ alarm) */
  validation?: { warning: Threshold; alarm: Threshold };
};

// In the demonstration there is no API: the values of Res. 0330 labelled as demo are used.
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
  // Stable object while the values do not change (dependency of effects)
  const thresholds: PressureThresholds = useMemo(() => ({ minimum, maximum }), [minimum, maximum]);
  return { ...q, thresholds };
}

/** Field validation thresholds of audit_rules (F6), with the same request as the pressure ones. */
export function useValidationThresholds(networkId: number | null | undefined) {
  const q = usePressureThresholds(networkId);
  const warning = q.data?.validation?.warning.value ?? null;
  const alarm = q.data?.validation?.alarm.value ?? null;
  const validation: ValidationThresholds = useMemo(() => ({ warning, alarm }), [warning, alarm]);
  return { ...q, validation };
}
