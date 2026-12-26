// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// Confianza hidráulica y mediciones de campo (Semana 2). Solo datos de la
// API; errores y vacíos se muestran tal cual en la UI.
// ──────────────────────────────────────────────────────────────────────

export type LevelCount = {
  topologia: number;
  simulado: number;
  calibrado_facturacion: number;
  validado_campo: number;
};

export type ConfidenceSummary = {
  network_id: number;
  total_nodes: number;
  count: LevelCount;
  percentage: LevelCount;
  field_validated_percentage: number;
  computed_at: string | null;
  band_assumptions: {
    samples: number;
    roughness_variation_c: number;
    demand_variation_by_level: Record<string, number>;
    reference_hour: number;
    note: string;
  } | null;
};

export function useConfidenceSummary(networkId: number | null) {
  return useQuery<ConfidenceSummary>({
    queryKey: ["confidence-summary", networkId],
    enabled: networkId != null,
    queryFn: async () =>
      (await apiClient.get("/network-elements/confidence/summary", { params: { network_id: networkId } })).data,
    staleTime: 60000,
  });
}

export type FieldMetrics = {
  measurements: number;
  compared: number;
  mae_mwc: number | null;
  rmse_mwc: number | null;
  bias_mwc: number | null;
  measured_nodes: number;
  total_nodes: number;
  measured_nodes_percentage: number;
  /** % de comparaciones con |Δ| dentro del umbral de advertencia / alarma de auditoria_reglas (F6) */
  pct_within_warning: number | null;
  pct_within_alarm: number | null;
  validation_thresholds: {
    warning: { value: number | null; rule: string | null; note: string; status: string | null };
    alarm: { value: number | null; rule: string | null; note: string; status: string | null };
  };
};

export function useFieldMetrics(networkId: number | null) {
  return useQuery<FieldMetrics>({
    queryKey: ["field-metrics", networkId],
    enabled: networkId != null,
    queryFn: async () =>
      (await apiClient.get("/field-measurements/metrics", { params: { network_id: networkId } })).data,
    staleTime: 30000,
  });
}

export type FieldMeasurement = {
  id: number;
  node_id: string;
  measured_at: string;
  pressure_mwc: number;
  capture_type: "manometro_puntual" | "datalogger_csv";
  instrument_code: string;
  remarks: string | null;
  node_distance_m: number | null;
  simulated_pressure_mwc: number | null;
  delta_mwc: number | null;
  error_pct: number | null;
  field_operator: string | null;
};

export function useFieldMeasurements(networkId: number | null) {
  return useQuery<FieldMeasurement[]>({
    queryKey: ["field-measurements", networkId],
    enabled: networkId != null,
    queryFn: async () =>
      (await apiClient.get("/field-measurements", { params: { network_id: networkId, limit: 50 } }))
        .data.measurements,
    staleTime: 15000,
  });
}

type NodeLevel = { level: number; confidence_level: string } | null;

export type SpotResult = {
  id: number | null;
  node_id: string;
  measured_at: string;
  pressure_mwc: number;
  node_distance_m: number | null;
  simulated_pressure_mwc: number | null;
  delta_mwc: number | null;
  error_pct: number | null;
  compared: boolean;
  not_compared_reason: string | null;
  confidence_before: NodeLevel;
  confidence_after: NodeLevel;
};

export type DataloggerResult = {
  batch_id: string;
  node_id: string;
  csv_rows: number;
  inserted: number;
  duplicates: number;
  rejected: Array<{ line: number; error: string }>;
  compared: number;
  without_simulation: number;
  mae_mwc: number | null;
  bias_mwc: number | null;
  since: string | null;
  until: string | null;
  confidence_before: NodeLevel;
  confidence_after: NodeLevel;
};

export type SpotPayload = {
  network_id: number;
  node_id?: string;
  lat?: number;
  lon?: number;
  pressure: number;
  unit: string;
  measured_at: string;
  instrument_code: string;
  remarks?: string;
  /** F12: plan de visita contra el que se registra la lectura */
  visit_plan_id?: number;
};

function invalidateField(qc: ReturnType<typeof useQueryClient>) {
  for (const k of ["field-metrics", "field-measurements", "confidence-summary", "network-nodes", "visits"]) {
    qc.invalidateQueries({ queryKey: [k] });
  }
}

export function useRegisterSpot() {
  const qc = useQueryClient();
  return useMutation<SpotResult, unknown, SpotPayload>({
    mutationFn: async (body) => (await apiClient.post("/field-measurements/spot", body)).data,
    onSuccess: () => invalidateField(qc),
  });
}

export function useUploadDatalogger() {
  const qc = useQueryClient();
  return useMutation<DataloggerResult, unknown, FormData>({
    mutationFn: async (form) =>
      (await apiClient.post("/field-measurements/datalogger", form, {
        headers: { "Content-Type": "multipart/form-data" },
      })).data,
    onSuccess: () => invalidateField(qc),
  });
}
