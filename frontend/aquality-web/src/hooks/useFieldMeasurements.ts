// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// Confianza hidráulica y mediciones de campo (Semana 2). Solo datos de la
// API; errores y vacíos se muestran tal cual en la UI.
// ──────────────────────────────────────────────────────────────────────

export type ConteoNiveles = {
  topologia: number;
  simulado: number;
  calibrado_facturacion: number;
  validado_campo: number;
};

export type ResumenConfianza = {
  red_id: number;
  total_nodos: number;
  conteo: ConteoNiveles;
  porcentaje: ConteoNiveles;
  porcentaje_validado_campo: number;
  calculado_en: string | null;
  supuestos_banda: {
    muestras: number;
    variacion_rugosidad_c: number;
    variacion_demanda_por_nivel: Record<string, number>;
    hora_referencia: number;
    nota: string;
  } | null;
};

export function useResumenConfianza(redId: number | null) {
  return useQuery<ResumenConfianza>({
    queryKey: ["confianza-resumen", redId],
    enabled: redId != null,
    queryFn: async () =>
      (await apiClient.get("/red/confianza/resumen", { params: { red_id: redId } })).data,
    staleTime: 60000,
  });
}

export type MetricasCampo = {
  mediciones: number;
  comparadas: number;
  mae_mca: number | null;
  rmse_mca: number | null;
  sesgo_mca: number | null;
  nodos_medidos: number;
  total_nodos: number;
  porcentaje_nodos_medidos: number;
  /** % de comparaciones con |Δ| dentro del umbral de advertencia / alarma de auditoria_reglas (F6) */
  pct_dentro_advertencia: number | null;
  pct_dentro_alarma: number | null;
  umbrales_validacion: {
    advertencia: { valor: number | null; regla: string | null; nota: string; estado: string | null };
    alarma: { valor: number | null; regla: string | null; nota: string; estado: string | null };
  };
};

export function useMetricasCampo(redId: number | null) {
  return useQuery<MetricasCampo>({
    queryKey: ["campo-metricas", redId],
    enabled: redId != null,
    queryFn: async () =>
      (await apiClient.get("/campo/metricas", { params: { red_id: redId } })).data,
    staleTime: 30000,
  });
}

export type MedicionCampo = {
  id: number;
  nodo_id: string;
  fecha_hora: string;
  presion_mca: number;
  tipo_captura: "manometro_puntual" | "datalogger_csv";
  instrumento_codigo: string;
  observaciones: string | null;
  distancia_nodo_m: number | null;
  presion_simulada_mca: number | null;
  delta_mca: number | null;
  error_porcentual: number | null;
  operario: string | null;
};

export function useMedicionesCampo(redId: number | null) {
  return useQuery<MedicionCampo[]>({
    queryKey: ["campo-mediciones", redId],
    enabled: redId != null,
    queryFn: async () =>
      (await apiClient.get("/campo/mediciones", { params: { red_id: redId, limit: 50 } }))
        .data.mediciones,
    staleTime: 15000,
  });
}

type NivelNodo = { nivel: number; nivel_confianza: string } | null;

export type ResultadoPuntual = {
  id: number | null;
  nodo_id: string;
  fecha_hora: string;
  presion_mca: number;
  distancia_nodo_m: number | null;
  presion_simulada_mca: number | null;
  delta_mca: number | null;
  error_porcentual: number | null;
  comparada: boolean;
  motivo_sin_comparacion: string | null;
  confianza_antes: NivelNodo;
  confianza_despues: NivelNodo;
};

export type ResultadoDatalogger = {
  lote_id: string;
  nodo_id: string;
  filas_csv: number;
  insertadas: number;
  duplicadas: number;
  rechazadas: Array<{ linea: number; error: string }>;
  comparadas: number;
  sin_simulacion: number;
  mae_mca: number | null;
  sesgo_mca: number | null;
  desde: string | null;
  hasta: string | null;
  confianza_antes: NivelNodo;
  confianza_despues: NivelNodo;
};

export type PayloadPuntual = {
  red_id: number;
  nodo_id?: string;
  lat?: number;
  lon?: number;
  presion: number;
  unidad: string;
  fecha_hora: string;
  instrumento_codigo: string;
  observaciones?: string;
  /** F12: plan de visita contra el que se registra la lectura */
  plan_visita_id?: number;
};

function invalidarCampo(qc: ReturnType<typeof useQueryClient>) {
  for (const k of ["campo-metricas", "campo-mediciones", "confianza-resumen", "nodos-red", "visitas"]) {
    qc.invalidateQueries({ queryKey: [k] });
  }
}

export function useRegistrarPuntual() {
  const qc = useQueryClient();
  return useMutation<ResultadoPuntual, unknown, PayloadPuntual>({
    mutationFn: async (body) => (await apiClient.post("/campo/mediciones/puntual", body)).data,
    onSuccess: () => invalidarCampo(qc),
  });
}

export function useSubirDatalogger() {
  const qc = useQueryClient();
  return useMutation<ResultadoDatalogger, unknown, FormData>({
    mutationFn: async (form) =>
      (await apiClient.post("/campo/mediciones/datalogger", form, {
        headers: { "Content-Type": "multipart/form-data" },
      })).data,
    onSuccess: () => invalidarCampo(qc),
  });
}
