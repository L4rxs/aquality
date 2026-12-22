// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import {
  PLAZOS_MS,
  describirErrorEspera,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
  usePlazoEspera,
} from "@/lib/tareas/espera";

// ──────────────────────────────────────────────────────────────────────
// Pantalla de calibración (F6). Todo sale del backend:
//   POST /calibracion/upload?red_id=…       CSV de facturación → task_id
//   GET  /tareas/{task_id}                   sondeo (la base manda, F3)
//   GET  /calibracion/historial?red_id=…     calibraciones de la red
//   GET  /calibracion/historial/{id}         candidato frente al modelo activo
//   POST /calibracion/{id}/aprobar           aprobación humana registrada
//   GET  /calibracion/versiones?red_id=…     versiones del modelo activo
// Nada se calcula ni se supone aquí: sin MAE se muestra "Sin datos".
// ──────────────────────────────────────────────────────────────────────

export type EstadoCalibracion =
  | "ejecutando"
  | "pendiente_aprobacion"
  | "calibrado_solo_facturacion"
  | "pechoso"
  | "aprobado"
  | "error"
  | string;

export type CalibracionResumen = {
  id: number;
  periodo: string;
  nodos_ajustados: number | null;
  mae_antes: number | null;
  mae_despues: number | null;
  pares_validados: number | null;
  estado: EstadoCalibracion;
  mensaje: string | null;
  advertencia: string | null;
  ejecutado_por_usuario: string | null;
  aprobado_por_usuario: string | null;
  aprobado_en: string | null;
  task_id: string | null;
  fecha: string | null;
};

export type NodoAjustado = {
  nodo_id: string;
  tipo: string | null;
  demanda_antes_lps: number | null;
  demanda_despues_lps: number | null;
  factor_aplicado: number | null;
  factor_calculado: number | null;
  /** null en calibraciones anteriores a F6 (no se sabe; no se supone) */
  fue_limitado: boolean | null;
  lon: number | null;
  lat: number | null;
};

export type DetalleCalibracion = {
  id: number;
  red: { id: number; codigo: string; nombre: string };
  periodo: string;
  estado: EstadoCalibracion;
  mensaje: string | null;
  advertencia: string | null;
  metricas: {
    mae_antes_mca: number | null;
    mae_despues_mca: number | null;
    mejora_mca: number | null;
    criterio_mae_mca: number;
    pares_validados: number | null;
    nodos_ajustados: number | null;
    factor_promedio: number | null;
  };
  factores: {
    rango: [number, number];
    aplicados: number;
    limitados: number | null;
    sin_dato_de_limite: number;
    minimo: number | null;
    maximo: number | null;
  };
  nodos: NodoAjustado[];
  nodos_sin_ubicacion: number;
  modelo: {
    activo_sha256: string | null;
    base_sha256: string | null;
    candidato_sha256: string | null;
    aprobado_sha256: string | null;
    candidato_existe: boolean;
    obsoleto: boolean;
  };
  aprobable: boolean;
  requiere_frase: boolean;
  frase_confirmacion: string | null;
  ejecutado_por_usuario: string | null;
  aprobado_por_usuario: string | null;
  aprobado_en: string | null;
  ejecutado_en: string | null;
};

export type VersionModelo = {
  calibracion_id: number;
  aprobado_en: string | null;
  aprobado_por: string | null;
  periodo: string;
  sha256_anterior: string | null;
  sha256: string | null;
  respaldo_anterior: string | null;
  validado_en_campo: boolean;
  sin_validacion_confirmado: string | null;
  mae_antes: number | null;
  mae_despues: number | null;
  nodos_ajustados: number | null;
  es_activo: boolean;
};

export type Versiones = {
  red: { id: number; codigo: string; nombre: string };
  activo: { archivo: string; sha256: string; modificado_en: string; tamano_bytes: number } | null;
  activo_desde_calibracion: number | null;
  versiones: VersionModelo[];
  nota: string;
};

export type TareaCalibracion = {
  state: string;
  estado_db: string | null;
  error: string | null;
  intentos?: number;
  /** F24b: etapa y porcentaje que publica la tarea mientras corre. */
  progress?: number | null;
  mensaje?: string | null;
  result: { estado: string; calibracion_id?: number | null; mensaje?: string; advertencia?: string | null } | null;
};

const TERMINALES = new Set(["COMPLETED", "FAILED"]);

export function useHistorialCalibracion(redId: number | null) {
  return useQuery<{ red_id: number | null; total: number; calibraciones: CalibracionResumen[] }>({
    queryKey: ["calibracion-historial", redId],
    enabled: redId != null,
    queryFn: async () =>
      (await apiClient.get("/calibracion/historial", { params: { red_id: redId, limite: 50 } })).data,
  });
}

export function useDetalleCalibracion(id: number | null) {
  return useQuery<DetalleCalibracion>({
    queryKey: ["calibracion-detalle", id],
    enabled: id != null,
    queryFn: async () => (await apiClient.get(`/calibracion/historial/${id}`)).data,
  });
}

export function useVersionesModelo(redId: number | null) {
  return useQuery<Versiones>({
    queryKey: ["calibracion-versiones", redId],
    enabled: redId != null,
    queryFn: async () => (await apiClient.get("/calibracion/versiones", { params: { red_id: redId } })).data,
  });
}

/** Sube el CSV de facturación; devuelve el task_id de la calibración. */
export function useSubirCalibracion(redId: number | null) {
  return useMutation<{ task_id: string; registros: number; filas_descartadas: number }, unknown, File>({
    mutationFn: async (archivo) => {
      const form = new FormData();
      form.append("file", archivo);
      const { data } = await apiClient.post("/calibracion/upload", form, {
        params: { red_id: redId },
        headers: { "Content-Type": "multipart/form-data" },
      });
      if (!data?.task_id) throw new Error("El servidor no devolvió un identificador de tarea");
      return data;
    },
  });
}

/**
 * Sondeo de la tarea de calibración hasta COMPLETED o FAILED. Paso 0 de F10a:
 * reintenta solo errores transitorios, se detiene ante un error, tiene plazo y
 * expone `errorEspera` y `reintentar` para que la pantalla nunca quede esperando.
 */
export function useTareaCalibracion(taskId: string | null) {
  const plazo = usePlazoEspera(taskId, PLAZOS_MS.calibracion);
  const consulta = useQuery<TareaCalibracion>({
    queryKey: ["calibracion-tarea", taskId],
    enabled: !!taskId,
    queryFn: async () => {
      const t = (await apiClient.get(`/tareas/${taskId}`)).data as TareaCalibracion;
      if (!TERMINALES.has(t.estado_db ?? "")) plazo.comprobar();
      return t;
    },
    retry: reintentarSiTransitorio,
    retryDelay: retrasoReintento,
    refetchInterval: (q) =>
      intervaloMientras(!(q.state.data && TERMINALES.has(q.state.data.estado_db ?? "")), q.state.status, 1500),
  });
  const { refetch } = consulta;
  const reintentar = () => {
    plazo.reiniciar();
    void refetch();
  };
  return {
    ...consulta,
    errorEspera: consulta.isError ? describirErrorEspera(consulta.error) : null,
    reintentar,
  };
}

export function useAprobarCalibracion(redId: number | null) {
  const qc = useQueryClient();
  return useMutation<
    { calibracion_id: number; estado: string; modelo_sha256: string; respaldo: string; validado_en_campo: boolean },
    unknown,
    { id: number; frase: string | null }
  >({
    mutationFn: async ({ id, frase }) =>
      (
        await apiClient.post(`/calibracion/${id}/aprobar`, {
          confirmar_sin_validacion: frase != null,
          confirmacion_texto: frase,
        })
      ).data,
    onSuccess: (_d, { id }) => {
      qc.invalidateQueries({ queryKey: ["calibracion-historial", redId] });
      qc.invalidateQueries({ queryKey: ["calibracion-detalle", id] });
      qc.invalidateQueries({ queryKey: ["calibracion-versiones", redId] });
      qc.invalidateQueries({ queryKey: ["nodos-red", redId] });
    },
  });
}
