// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { apiClient } from "@/lib/api/client";
import { asApiError } from "@/lib/api/errors";
import { nombreDeDescarga } from "@/lib/api/descargas";
import {
  PLAZOS_MS,
  describirErrorEspera,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
  usePlazoEspera,
} from "@/lib/tareas/espera";
import type { GeoJSONRed, Hallazgo, TipoFuente } from "@/features/auditoria/store";

// ──────────────────────────────────────────────────────────────────────
// Auditoría de proyectos (Semana 3). Solo datos de la API.
// ──────────────────────────────────────────────────────────────────────

export type Problema = {
  codigo: string;
  severidad: "bloqueante" | "advertencia";
  elemento_tipo: string;
  elemento_id: string;
  mensaje: string;
  valor: number | null;
};

export type Diagnostico = {
  resumen: Record<string, number | string>;
  problemas: Problema[];
  bloqueantes: number;
  advertencias: number;
  apto_para_auditoria: boolean;
};

export type Empalme = { nodo_proyecto: string; nodo_existente: string; distancia_m: number; confirmado: boolean };

/** F27b (D-F11-8): nudo de la red existente con demanda dentro del área del proyecto. */
export type DemandaExistente = { nodo: string; demanda_lps: number; confirmado: boolean };

export type ResultadoDiagnostico = {
  sha256: string;
  crs: { origen: string; detectado: boolean; candidatos: string[] };
  diagnostico: Diagnostico;
  empalmes: Empalme[];
  demanda_existente?: DemandaExistente[];
  geojson: GeoJSONRed;
};

/** Error de la API con su cuerpo (p. ej. diagnóstico bloqueante o CRS ambiguo) */
export type ErrorAuditoria = {
  status: number;
  detail: string;
  diagnostico?: Diagnostico;
  crs_candidatos?: string[];
  requiere_crs?: boolean;
};

export type Veredicto = "APROBADO" | "APROBADO_CON_OBSERVACIONES" | "RECHAZADO";

/** Un escenario de la auditoría dentro del resultado de la ejecución. */
export type AuditScenario = {
  estado: string;
  motivo?: string | null;
  impacto_existentes?: ImpactoExistentes | null;
};

export type Ejecucion = {
  id: number;
  estado: "pendiente" | "ejecutando" | "completado" | "error";
  veredicto: Veredicto | null;
  huella_sha256: string | null;
  pdf_sha256: string | null;
  modo_hidraulico: string | null;
  escenarios: Record<string, AuditScenario> | null;
  resumen: {
    incumplimientos: number;
    advertencias: number;
    reglas_no_evaluadas: Record<string, string>;
    reglas_pendientes: string[];
    supuestos: string[];
    /** F24c: la excepción justificada solo cabe si lo único que rechaza son usuarios existentes */
    excepcion_posible?: boolean;
  } | null;
  error: string | null;
  /** F24c: veredicto del motor cuando el ingeniero firmante emitió una excepción justificada */
  veredicto_automatico?: Veredicto | null;
  excepcion?: ExcepcionJustificada | null;
  completado_en: string | null;
  /** F27: estado de la firma electrónica del dictamen de esta ejecución */
  firma?: {
    documento_id: number;
    estado: "pendiente_firma" | "firmado" | "anulado";
    huella_firma: string | null;
    reglas_version: string | null;
    firmante: { nombre: string; profesion: string; matricula: string } | null;
  } | null;
  hallazgos?: Hallazgo[];
};

/** F24c (D-M2-5): excepción justificada del ingeniero firmante. */
export type ExcepcionJustificada = {
  justificacion: string;
  mitigacion: string;
  nombre: string;
  profesion: string;
  matricula: string;
  emitida_en: string;
  veredicto_automatico: Veredicto;
  usuarios_existentes: string[];
};

/** F24c (D-M2-5): un usuario existente con impacto relevante del proyecto (A sin proyecto, B con él). */
export type UsuarioImpacto = {
  nudo: string;
  presion_a: number;
  presion_b: number;
  variacion_m: number;
  variacion_pct: number | null;
  clase: "despreciable" | "menor" | "requiere_revision" | "significativa";
  cruza: number[];
  deficit_previo: boolean;
  resultado: "rechaza" | "revision_tecnica";
  media_a?: number;
  media_b?: number;
  minimo_a?: number;
  minimo_b?: number;
};

export type ImpactoExistentes = {
  hora: number;
  limites_mca: number[];
  limite_absoluto_mca: number;
  umbrales_caida_m: { menor: number; requiere_revision: number; significativa: number };
  conteo_por_clase: Record<UsuarioImpacto["clase"], number>;
  usuarios: UsuarioImpacto[];
  usuarios_listados_de: number;
  rechazan: number;
  deficit_preexistente: { usuarios: number; fraccion_area: number; nudos: string[] };
  bandas: {
    limite: number;
    fraccion_sin_proyecto: number;
    fraccion_con_proyecto: number;
    /** F24d (D-M2b-3): área nueva bajo el límite (>= en A, < en B). Antes de F24d era la resta neta. */
    aumento_por_proyecto: number;
    /** Área nueva bajo el límite; presente desde F24c (la fuente fiable del "aumento"). */
    fraccion_llevada?: number;
    /** F24d: resta neta de porcentajes (con − sin proyecto); se muestra aparte. */
    variacion_neta?: number;
    llevados_por_proyecto: number;
  }[];
  interpretacion: string;
};

export type ProyectoResumen = {
  id: number;
  nombre: string;
  tipo: "diseno_nuevo" | "ampliacion";
  estado: string;
  red_existente: string | null;
  n_nodos: number;
  n_tuberias: number;
  crs_origen: string;
  creado_en: string;
  run_id: number | null;
  run_estado: string | null;
  veredicto: Veredicto | null;
};

export type ProyectoDetalle = {
  id: number;
  nombre: string;
  tipo: "diseno_nuevo" | "ampliacion";
  estado: string;
  poblacion_diseno: number;
  contratista: string | null;
  interventor: string | null;
  archivo_nombre: string;
  archivo_sha256: string;
  crs_origen: string;
  crs_detectado: boolean;
  red_existente: string | null;
  diagnostico: Diagnostico;
  geojson_red: GeoJSONRed;
  empalmes: Empalme[];
  /** F27b: demanda existente que el proyecto puede reemplazar (se confirma junto con los empalmes). */
  demanda_existente?: DemandaExistente[];
  /** Radio con el que se buscaron los empalmes (m); 2 m por defecto desde F26. */
  radio_empalme_m?: number | null;
  ultima_auditoria: Ejecucion | null;
};

export type Regla = {
  codigo: string;
  nombre: string;
  norma_referencia: string;
  articulo: string | null;
  parametro: string;
  escenario: string;
  valor_min: number | null;
  valor_max: number | null;
  unidad: string;
  estado_confirmacion: "confirmado" | "pendiente_revision_ingeniero";
  nota: string | null;
  /** F27: normativa (con artículo; puede rechazar) o criterio (con justificación; solo observa). */
  tipo_fuente?: TipoFuente;
  texto_citado?: string | null;
  texto_literal_cotejado?: boolean;
  justificacion?: string | null;
  zona?: string | null;
  /** Advertencia para el ingeniero (p. ej. una discrepancia con la norma); se borra al guardar la regla. */
  aviso_revision?: string | null;
  activo: boolean;
  version: number;
};

function aErrorAuditoria(err: unknown): ErrorAuditoria {
  const response = asApiError(err).response;
  const data = response?.data;
  if (response && data && typeof data === "object") {
    const det = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    return { status: response.status, ...data, detail: det };
  }
  throw err;
}

export function useDiagnosticar() {
  return useMutation<ResultadoDiagnostico, ErrorAuditoria | unknown, FormData>({
    mutationFn: async (form) => {
      try {
        return (await apiClient.post("/auditoria/diagnostico", form, {
          headers: { "Content-Type": "multipart/form-data" },
        })).data;
      } catch (e) {
        throw aErrorAuditoria(e);
      }
    },
  });
}

export function useCrearProyecto() {
  const qc = useQueryClient();
  return useMutation<{ id: number }, ErrorAuditoria | unknown, FormData>({
    mutationFn: async (form) => {
      try {
        return (await apiClient.post("/auditoria/proyectos", form, {
          headers: { "Content-Type": "multipart/form-data" },
        })).data;
      } catch (e) {
        throw aErrorAuditoria(e);
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auditoria-proyectos"] }),
  });
}

export function useProyectosAuditoria() {
  return useQuery<ProyectoResumen[]>({
    queryKey: ["auditoria-proyectos"],
    queryFn: async () => (await apiClient.get("/auditoria/proyectos")).data.proyectos,
    staleTime: 15000,
  });
}

const AUDITORIA_EN_CURSO = new Set(["pendiente", "ejecutando"]);

/**
 * Proyecto de auditoría; mientras su última auditoría corre en el worker se
 * consulta cada 2 s. Paso 0 de F10a: reintenta solo errores transitorios, deja
 * de consultar ante un error, tiene plazo y expone `errorEspera` y `reintentar`.
 */
export function useProyectoAuditoria(id: number | null) {
  const plazo = usePlazoEspera(id, PLAZOS_MS.auditoria);
  const runVigilado = useRef<number | null>(null);
  const consulta = useQuery<ProyectoDetalle>({
    queryKey: ["auditoria-proyecto", id],
    enabled: id != null,
    queryFn: async () => {
      const p = (await apiClient.get(`/auditoria/proyectos/${id}`)).data as ProyectoDetalle;
      const run = p.ultima_auditoria;
      if (run && AUDITORIA_EN_CURSO.has(run.estado)) {
        // Cada auditoría nueva tiene su propio plazo
        if (runVigilado.current !== run.id) {
          runVigilado.current = run.id;
          plazo.reiniciar();
        }
        plazo.comprobar();
      }
      return p;
    },
    retry: reintentarSiTransitorio,
    retryDelay: retrasoReintento,
    refetchInterval: (q) =>
      intervaloMientras(AUDITORIA_EN_CURSO.has(q.state.data?.ultima_auditoria?.estado ?? ""), q.state.status, 2000),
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

export function useResultadoAuditoria(pid: number | null, runId: number | null) {
  return useQuery<Ejecucion>({
    queryKey: ["auditoria-resultado", pid, runId],
    enabled: pid != null && runId != null,
    queryFn: async () => (await apiClient.get(`/auditoria/proyectos/${pid}/auditorias/${runId}`)).data,
  });
}

export function useConfirmarEmpalmes(pid: number | null) {
  const qc = useQueryClient();
  return useMutation<unknown, unknown, { confirmados: string[]; demanda_reemplazada?: string[] }>({
    mutationFn: async (cuerpo) => (await apiClient.put(`/auditoria/proyectos/${pid}/empalmes`, cuerpo)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auditoria-proyecto", pid] }),
  });
}

export function useEjecutarAuditoria(pid: number | null) {
  const qc = useQueryClient();
  return useMutation<{ run_id: number }, unknown, void>({
    mutationFn: async () => (await apiClient.post(`/auditoria/proyectos/${pid}/ejecutar`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["auditoria-proyecto", pid] });
      qc.invalidateQueries({ queryKey: ["auditoria-proyectos"] });
    },
  });
}

export async function descargarDictamen(pid: number): Promise<string> {
  const r = await apiClient.get(`/auditoria/proyectos/${pid}/dictamen.pdf`, { responseType: "blob" });
  const url = URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
  const a = document.createElement("a");
  a.href = url;
  // F11: el nombre lo da el servidor, con el identificador visible no secuencial (AUD-…)
  a.download = nombreDeDescarga(r.headers["content-disposition"], `dictamen_auditoria_${pid}.pdf`);
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return String(r.headers["x-content-sha256"] ?? "");
}

export function useReglasAuditoria() {
  return useQuery<Regla[]>({
    queryKey: ["auditoria-reglas"],
    queryFn: async () => (await apiClient.get("/auditoria/reglas")).data.reglas,
    staleTime: 30000,
  });
}

export function useActualizarRegla() {
  const qc = useQueryClient();
  return useMutation<Regla, unknown, { codigo: string; valor_min: number | null; valor_max: number | null; estado_confirmacion: Regla["estado_confirmacion"]; justificacion_cambio?: string }>({
    mutationFn: async ({ codigo, ...body }) => (await apiClient.put(`/auditoria/reglas/${codigo}`, body)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["auditoria-reglas"] });
      // Cambiar una regla cambia la versión del conjunto: el aval anterior deja de aplicar (F27).
      qc.invalidateQueries({ queryKey: ["aval-reglas"] });
    },
  });
}

/** F24c: excepción justificada sobre un dictamen RECHAZADO solo por usuarios existentes (exige la contraseña). */
export function useExcepcionJustificada(pid: number, runId: number | null) {
  const qc = useQueryClient();
  return useMutation<ExcepcionJustificada, unknown, { justificacion: string; mitigacion: string; password: string }>({
    mutationFn: async (body) =>
      (await apiClient.post(`/auditoria/proyectos/${pid}/auditorias/${runId}/excepcion`, body)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["auditoria-resultado", pid, runId] });
      qc.invalidateQueries({ queryKey: ["auditoria-proyecto", pid] });
      qc.invalidateQueries({ queryKey: ["auditoria-proyectos"] });
    },
  });
}
