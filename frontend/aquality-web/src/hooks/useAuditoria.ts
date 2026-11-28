// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import type { GeoJSONRed, Hallazgo } from "@/features/auditoria/store";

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

export type ResultadoDiagnostico = {
  sha256: string;
  crs: { origen: string; detectado: boolean; candidatos: string[] };
  diagnostico: Diagnostico;
  empalmes: Empalme[];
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

export type Ejecucion = {
  id: number;
  estado: "pendiente" | "ejecutando" | "completado" | "error";
  veredicto: Veredicto | null;
  huella_sha256: string | null;
  pdf_sha256: string | null;
  modo_hidraulico: string | null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  escenarios: Record<string, any> | null;
  resumen: {
    incumplimientos: number;
    advertencias: number;
    reglas_no_evaluadas: Record<string, string>;
    reglas_pendientes: string[];
    supuestos: string[];
  } | null;
  error: string | null;
  completado_en: string | null;
  hallazgos?: Hallazgo[];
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
  activo: boolean;
  version: number;
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function aErrorAuditoria(err: any): ErrorAuditoria {
  const data = err?.response?.data;
  if (data && typeof data === "object") {
    const det = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    return { status: err.response.status, ...data, detail: det };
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

export function useProyectoAuditoria(id: number | null) {
  return useQuery<ProyectoDetalle>({
    queryKey: ["auditoria-proyecto", id],
    enabled: id != null,
    queryFn: async () => (await apiClient.get(`/auditoria/proyectos/${id}`)).data,
    // Mientras la auditoría corre en el worker, consultar cada 2 s
    refetchInterval: (q) => {
      const est = q.state.data?.ultima_auditoria?.estado;
      return est === "pendiente" || est === "ejecutando" ? 2000 : false;
    },
  });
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
  return useMutation<unknown, unknown, string[]>({
    mutationFn: async (confirmados) =>
      (await apiClient.put(`/auditoria/proyectos/${pid}/empalmes`, { confirmados })).data,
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
  a.download = `dictamen_auditoria_${pid}.pdf`;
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
  return useMutation<Regla, unknown, { codigo: string; valor_min: number | null; valor_max: number | null; estado_confirmacion: Regla["estado_confirmacion"] }>({
    mutationFn: async ({ codigo, ...body }) => (await apiClient.put(`/auditoria/reglas/${codigo}`, body)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["auditoria-reglas"] }),
  });
}
