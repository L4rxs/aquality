// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { apiClient } from "@/lib/api/client";
import { asApiError } from "@/lib/api/errors";
import { downloadName } from "@/lib/api/downloads";
import {
  TIMEOUTS_MS,
  describeWaitError,
  pollInterval,
  retryIfTransient,
  retryDelay,
  useElapsedTimeout,
} from "@/lib/tasks/wait";
import type { NetworkGeoJSON, Finding, SourceType } from "@/features/audits/store";

// ──────────────────────────────────────────────────────────────────────
// Auditoría de proyectos (Semana 3). Solo datos de la API.
// ──────────────────────────────────────────────────────────────────────

export type Problem = {
  code: string;
  severity: "bloqueante" | "advertencia";
  element_type: string;
  element_id: string;
  message: string;
  value: number | null;
};

export type Diagnosis = {
  summary: Record<string, number | string>;
  problems: Problem[];
  blockers: number;
  warnings: number;
  is_ready_for_audit: boolean;
};

export type Connection = { project_node: string; existing_node: string; distance_m: number; confirmed: boolean };

/** F27b (D-F11-8): nudo de la red existente con demanda dentro del área del proyecto. */
export type ExistingDemand = { node: string; demand_lps: number; confirmed: boolean };

export type DiagnosisResult = {
  sha256: string;
  crs: { origin: string; detected: boolean; candidates: string[] };
  diagnosis: Diagnosis;
  connections: Connection[];
  existing_demand?: ExistingDemand[];
  geojson: NetworkGeoJSON;
};

/** Error de la API con su cuerpo (p. ej. diagnóstico bloqueante o CRS ambiguo) */
export type AuditError = {
  status: number;
  detail: string;
  diagnosis?: Diagnosis;
  candidate_crs?: string[];
  requires_crs?: boolean;
};

export type Verdict = "APROBADO" | "APROBADO_CON_OBSERVACIONES" | "RECHAZADO";

/** Un escenario de la auditoría dentro del resultado de la ejecución. */
export type AuditScenario = {
  status: string;
  reason?: string | null;
  existing_users_impact?: ImpactOnExisting | null;
};

export type Execution = {
  id: number;
  status: "pendiente" | "ejecutando" | "completado" | "error";
  verdict: Verdict | null;
  fingerprint_sha256: string | null;
  pdf_sha256: string | null;
  hydraulic_mode: string | null;
  scenarios: Record<string, AuditScenario> | null;
  summary: {
    violations: number;
    warnings: number;
    rules_not_evaluated: Record<string, string>;
    pending_rules: string[];
    assumptions: string[];
    /** F24c: la excepción justificada solo cabe si lo único que rechaza son usuarios existentes */
    exception_allowed?: boolean;
  } | null;
  error: string | null;
  /** F24c: veredicto del motor cuando el ingeniero firmante emitió una excepción justificada */
  automatic_verdict?: Verdict | null;
  exception?: JustifiedException | null;
  completed_at: string | null;
  /** F27: estado de la firma electrónica del dictamen de esta ejecución */
  signature?: {
    document_id: number;
    status: "pendiente_firma" | "firmado" | "anulado";
    signature_hash: string | null;
    rules_version: string | null;
    signer: { name: string; profession: string; license_number: string } | null;
  } | null;
  findings?: Finding[];
};

/** F24c (D-M2-5): excepción justificada del ingeniero firmante. */
export type JustifiedException = {
  justification: string;
  mitigation: string;
  name: string;
  profession: string;
  license_number: string;
  issued_at: string;
  automatic_verdict: Verdict;
  existing_users: string[];
};

/** F24c (D-M2-5): un usuario existente con impacto relevante del proyecto (A sin proyecto, B con él). */
export type ImpactUser = {
  junction: string;
  pressure_a: number;
  pressure_b: number;
  variation_m: number;
  variation_pct: number | null;
  class: "despreciable" | "menor" | "requiere_revision" | "significativa";
  crosses: number[];
  prior_deficit: boolean;
  result: "rechaza" | "revision_tecnica";
  mean_a?: number;
  mean_b?: number;
  minimum_a?: number;
  minimum_b?: number;
};

export type ImpactOnExisting = {
  hour: number;
  limits_mwc: number[];
  absolute_limit_mwc: number;
  drop_thresholds_m: { menor: number; requiere_revision: number; significativa: number };
  count_by_class: Record<ImpactUser["class"], number>;
  users: ImpactUser[];
  users_listed_from: number;
  reject: number;
  preexisting_deficit: { users: number; area_fraction: number; junctions: string[] };
  bands: {
    limit: number;
    fraction_without_project: number;
    fraction_with_project: number;
    /** F24d (D-M2b-3): área nueva bajo el límite (>= en A, < en B). Antes de F24d era la resta neta. */
    increase_due_to_project: number;
    /** Área nueva bajo el límite; presente desde F24c (la fuente fiable del "aumento"). */
    fraction_added?: number;
    /** F24d: resta neta de porcentajes (con − sin proyecto); se muestra aparte. */
    net_variation?: number;
    moved_by_project: number;
  }[];
  interpretation: string;
};

export type ProjectSummary = {
  id: number;
  name: string;
  type: "diseno_nuevo" | "ampliacion";
  status: string;
  existing_network: string | null;
  node_count: number;
  pipe_count: number;
  source_crs: string;
  created_at: string;
  run_id: number | null;
  run_status: string | null;
  verdict: Verdict | null;
};

export type ProjectDetail = {
  id: number;
  name: string;
  type: "diseno_nuevo" | "ampliacion";
  status: string;
  design_population: number;
  contractor: string | null;
  supervising_engineer: string | null;
  file_name: string;
  file_sha256: string;
  source_crs: string;
  detected_crs: boolean;
  existing_network: string | null;
  diagnosis: Diagnosis;
  network_geojson: NetworkGeoJSON;
  connections: Connection[];
  /** F27b: demanda existente que el proyecto puede reemplazar (se confirma junto con los empalmes). */
  existing_demand?: ExistingDemand[];
  /** Radio con el que se buscaron los empalmes (m); 2 m por defecto desde F26. */
  connection_radius_m?: number | null;
  last_audit: Execution | null;
};

export type Rule = {
  code: string;
  name: string;
  regulation_reference: string;
  article: string | null;
  parameter: string;
  scenario: string;
  min_value: number | null;
  max_value: number | null;
  unit: string;
  confirmation_status: "confirmado" | "pendiente_revision_ingeniero";
  note: string | null;
  /** F27: normativa (con artículo; puede rechazar) o criterio (con justificación; solo observa). */
  source_type?: SourceType;
  quoted_text?: string | null;
  literal_text_checked?: boolean;
  justification?: string | null;
  zone?: string | null;
  /** Advertencia para el ingeniero (p. ej. una discrepancia con la norma); se borra al guardar la regla. */
  review_notice?: string | null;
  is_active: boolean;
  version: number;
};

function toAuditError(err: unknown): AuditError {
  const response = asApiError(err).response;
  const data = response?.data;
  if (response && data && typeof data === "object") {
    const det = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail ?? data);
    return { status: response.status, ...data, detail: det };
  }
  throw err;
}

export function useDiagnose() {
  return useMutation<DiagnosisResult, AuditError | unknown, FormData>({
    mutationFn: async (form) => {
      try {
        return (await apiClient.post("/audits/diagnosis", form, {
          headers: { "Content-Type": "multipart/form-data" },
        })).data;
      } catch (e) {
        throw toAuditError(e);
      }
    },
  });
}

export function useCreateProject() {
  const qc = useQueryClient();
  return useMutation<{ id: number }, AuditError | unknown, FormData>({
    mutationFn: async (form) => {
      try {
        return (await apiClient.post("/audits/projects", form, {
          headers: { "Content-Type": "multipart/form-data" },
        })).data;
      } catch (e) {
        throw toAuditError(e);
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["audit-projects"] }),
  });
}

export function useAuditProjects() {
  return useQuery<ProjectSummary[]>({
    queryKey: ["audit-projects"],
    queryFn: async () => (await apiClient.get("/audits/projects")).data.projects,
    staleTime: 15000,
  });
}

const AUDIT_IN_PROGRESS = new Set(["pendiente", "ejecutando"]);

/**
 * Proyecto de auditoría; mientras su última auditoría corre en el worker se
 * consulta cada 2 s. Paso 0 de F10a: reintenta solo errores transitorios, deja
 * de consultar ante un error, tiene plazo y expone `errorEspera` y `reintentar`.
 */
export function useAuditProject(id: number | null) {
  const timeout = useElapsedTimeout(id, TIMEOUTS_MS.audit);
  const watchedRun = useRef<number | null>(null);
  const query = useQuery<ProjectDetail>({
    queryKey: ["audit-project", id],
    enabled: id != null,
    queryFn: async () => {
      const p = (await apiClient.get(`/audits/projects/${id}`)).data as ProjectDetail;
      const run = p.last_audit;
      if (run && AUDIT_IN_PROGRESS.has(run.status)) {
        // Cada auditoría nueva tiene su propio plazo
        if (watchedRun.current !== run.id) {
          watchedRun.current = run.id;
          timeout.restart();
        }
        timeout.check();
      }
      return p;
    },
    retry: retryIfTransient,
    retryDelay: retryDelay,
    refetchInterval: (q) =>
      pollInterval(AUDIT_IN_PROGRESS.has(q.state.data?.last_audit?.status ?? ""), q.state.status, 2000),
  });
  const { refetch } = query;
  const retry = () => {
    timeout.restart();
    void refetch();
  };
  return {
    ...query,
    waitError: query.isError ? describeWaitError(query.error) : null,
    retry,
  };
}

export function useAuditResult(pid: number | null, runId: number | null) {
  return useQuery<Execution>({
    queryKey: ["audit-result", pid, runId],
    enabled: pid != null && runId != null,
    queryFn: async () => (await apiClient.get(`/audits/projects/${pid}/runs/${runId}`)).data,
  });
}

export function useConfirmConnections(pid: number | null) {
  const qc = useQueryClient();
  return useMutation<unknown, unknown, { confirmed: string[]; replaced_demand?: string[] }>({
    mutationFn: async (body) => (await apiClient.put(`/audits/projects/${pid}/connections`, body)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["audit-project", pid] }),
  });
}

export function useExecuteAudit(pid: number | null) {
  const qc = useQueryClient();
  return useMutation<{ run_id: number }, unknown, void>({
    mutationFn: async () => (await apiClient.post(`/audits/projects/${pid}/execute`)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["audit-project", pid] });
      qc.invalidateQueries({ queryKey: ["audit-projects"] });
    },
  });
}

export async function downloadOpinion(pid: number): Promise<string> {
  const r = await apiClient.get(`/audits/projects/${pid}/opinion.pdf`, { responseType: "blob" });
  const url = URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
  const a = document.createElement("a");
  a.href = url;
  // F11: el nombre lo da el servidor, con el identificador visible no secuencial (AUD-…)
  a.download = downloadName(r.headers["content-disposition"], `dictamen_auditoria_${pid}.pdf`);
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return String(r.headers["x-content-sha256"] ?? "");
}

export function useAuditRules() {
  return useQuery<Rule[]>({
    queryKey: ["audit-rules"],
    queryFn: async () => (await apiClient.get("/audits/rules")).data.rules,
    staleTime: 30000,
  });
}

export function useUpdateRule() {
  const qc = useQueryClient();
  return useMutation<Rule, unknown, { code: string; min_value: number | null; max_value: number | null; confirmation_status: Rule["confirmation_status"]; change_justification?: string }>({
    mutationFn: async ({ code, ...body }) => (await apiClient.put(`/audits/rules/${code}`, body)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["audit-rules"] });
      // Cambiar una regla cambia la versión del conjunto: el aval anterior deja de aplicar (F27).
      qc.invalidateQueries({ queryKey: ["endorsement-rules"] });
    },
  });
}

/** F24c: excepción justificada sobre un dictamen RECHAZADO solo por usuarios existentes (exige la contraseña). */
export function useJustifiedException(pid: number, runId: number | null) {
  const qc = useQueryClient();
  return useMutation<JustifiedException, unknown, { justification: string; mitigation: string; password: string }>({
    mutationFn: async (body) =>
      (await apiClient.post(`/audits/projects/${pid}/runs/${runId}/exception`, body)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["audit-result", pid, runId] });
      qc.invalidateQueries({ queryKey: ["audit-project", pid] });
      qc.invalidateQueries({ queryKey: ["audit-projects"] });
    },
  });
}
