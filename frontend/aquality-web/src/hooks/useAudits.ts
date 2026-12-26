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
// Project audit (Week 3). Only data from the API.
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

/** F27b (D-F11-8): node of the existing network with demand inside the project area. */
export type ExistingDemand = { node: string; demand_lps: number; confirmed: boolean };

export type DiagnosisResult = {
  sha256: string;
  crs: { origin: string; detected: boolean; candidates: string[] };
  diagnosis: Diagnosis;
  connections: Connection[];
  existing_demand?: ExistingDemand[];
  geojson: NetworkGeoJSON;
};

/** API error with its body (e.g. blocking diagnosis or ambiguous CRS) */
export type AuditError = {
  status: number;
  detail: string;
  diagnosis?: Diagnosis;
  candidate_crs?: string[];
  requires_crs?: boolean;
};

export type Verdict = "APROBADO" | "APROBADO_CON_OBSERVACIONES" | "RECHAZADO";

/** A scenario of the audit inside the result of the run. */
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
    /** F24c: the justified exception only fits if existing users are the only thing that rejects */
    exception_allowed?: boolean;
  } | null;
  error: string | null;
  /** F24c: verdict of the engine when the signing engineer issued a justified exception */
  automatic_verdict?: Verdict | null;
  exception?: JustifiedException | null;
  completed_at: string | null;
  /** F27: status of the electronic signature of the opinion of this run */
  signature?: {
    document_id: number;
    status: "pendiente_firma" | "firmado" | "anulado";
    signature_hash: string | null;
    rules_version: string | null;
    signer: { name: string; profession: string; license_number: string } | null;
  } | null;
  findings?: Finding[];
};

/** F24c (D-M2-5): justified exception by the signing engineer. */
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

/**
 * F24c (D-M2-5): an existing user with relevant impact from the project (A without the project, B
 * with it).
 */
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
    /**
     * F24d (D-M2b-3): new area below the limit (>= in A, < in B). Before F24d it was the net
     * difference.
     */
    increase_due_to_project: number;
    /** New area below the limit; present since F24c (the reliable source of the "increase"). */
    fraction_added?: number;
    /** F24d: net difference of percentages (with − without project); shown apart. */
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
  /** F27b: existing demand the project may replace (confirmed together with the connections). */
  existing_demand?: ExistingDemand[];
  /** Radius used to look for the connections (m); 2 m by default since F26. */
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
  /**
   * F27: regulation (with an article; it can reject) or criterion (with a justification; it only
   * remarks).
   */
  source_type?: SourceType;
  quoted_text?: string | null;
  literal_text_checked?: boolean;
  justification?: string | null;
  zone?: string | null;
  /**
   * Warning for the engineer (e.g. a discrepancy with the standard); it is cleared when the rule is
   * saved.
   */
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
 * Audit project; while its last audit runs in the worker it is queried every 2 s. Step 0 of F10a:
 * it only retries transient errors, stops querying on an error, has a timeout and exposes
 * `waitError` and `retry`.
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
        // Each new audit has its own timeout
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
  // F11: the server gives the name, with the non-sequential visible identifier (AUD-…)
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
      // Changing a rule changes the version of the set: the previous endorsement no longer applies
      // (F27).
      qc.invalidateQueries({ queryKey: ["endorsement-rules"] });
    },
  });
}

/**
 * F24c: justified exception over an opinion REJECTED only by existing users (it requires the
 * password).
 */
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
