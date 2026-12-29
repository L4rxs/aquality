// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import {
  TIMEOUTS_MS,
  describeWaitError,
  pollInterval,
  retryIfTransient,
  retryDelay,
  useElapsedTimeout,
} from "@/lib/tasks/wait";

// ──────────────────────────────────────────────────────────────────────
// Calibration screen (F6). Everything comes from the backend:
//   POST /calibrations/upload?network_id=…    billing CSV → task_id
//   GET  /tasks/{task_id}                     polling (the database rules, F3)
//   GET  /calibrations/history?network_id=…   calibrations of the network
//   GET  /calibrations/history/{id}           candidate against the active model
//   POST /calibrations/{id}/approve           recorded human approval
//   POST /calibrations/{id}/roughness         roughness on a demand calibration (E1c)
//   GET  /calibrations/{id}/groups            groups of pipes and error of the three models (E1c)
//   GET  /calibrations/versions?network_id=…  versions of the active model
// Nothing is computed or assumed here: without MAE it shows "Sin datos".
// ──────────────────────────────────────────────────────────────────────

export type CalibrationStatus =
  | "ejecutando"
  | "pendiente_aprobacion"
  | "calibrado_solo_facturacion"
  | "pechoso"
  | "aprobado"
  | "error"
  | string;

/** E1c: demanda scales the demands with the billing; rugosidad starts from one of those. */
export type CalibrationType = "demanda" | "rugosidad";

export type CalibrationSummary = {
  id: number;
  type: CalibrationType;
  base_calibration_id: number | null;
  period: string;
  adjusted_nodes: number | null;
  mae_before: number | null;
  mae_after: number | null;
  validated_pairs: number | null;
  status: CalibrationStatus;
  message: string | null;
  warning: string | null;
  executed_by_user: string | null;
  approved_by_user: string | null;
  approved_at: string | null;
  task_id: string | null;
  date: string | null;
};

export type AdjustedNode = {
  node_id: string;
  type: string | null;
  demand_before_lps: number | null;
  demand_after_lps: number | null;
  applied_factor: number | null;
  computed_factor: number | null;
  /** null in calibrations before F6 (unknown; not assumed) */
  was_clamped: boolean | null;
  lon: number | null;
  lat: number | null;
};

export type CalibrationDetail = {
  id: number;
  type: CalibrationType;
  base_calibration_id: number | null;
  task_id: string | null;
  network: { id: number; code: string; name: string };
  period: string;
  status: CalibrationStatus;
  message: string | null;
  warning: string | null;
  metrics: {
    mae_before_mwc: number | null;
    mae_after_mwc: number | null;
    improvement_mwc: number | null;
    mae_criterion_mwc: number;
    validated_pairs: number | null;
    adjusted_nodes: number | null;
    mean_factor: number | null;
  };
  factors: {
    range: [number, number];
    applied: number;
    clamped: number | null;
    without_clamp_data: number;
    minimum: number | null;
    maximum: number | null;
  };
  nodes: AdjustedNode[];
  nodes_without_location: number;
  model: {
    active_sha256: string | null;
    base_sha256: string | null;
    candidate_sha256: string | null;
    approved_sha256: string | null;
    candidate_exists: boolean;
    is_obsolete: boolean;
  };
  can_approve: boolean;
  can_calibrate_roughness: boolean;
  roughness_message: string | null;
  requires_phrase: boolean;
  confirmation_phrase: string | null;
  executed_by_user: string | null;
  approved_by_user: string | null;
  approved_at: string | null;
  executed_at: string | null;
};

export type RoughnessErrors = {
  points: number;
  pairs: number | null;
  active_mae_mwc: number;
  demand_mae_mwc: number;
  roughness_mae_mwc: number;
};

export type RoughnessGroup = {
  name: string;
  material: string | null;
  decade: number | null;
  min_diameter_mm: number;
  max_diameter_mm: number;
  pipe_count: number;
  length_m: number;
  min_factor: number;
  max_factor: number;
  factor: number;
  sensitivity_mwc: number | null;
  is_identifiable: boolean;
  is_at_limit: boolean;
  note: string | null;
};

export type RoughnessGroups = {
  calibration_id: number;
  base_calibration_id: number;
  status: CalibrationStatus;
  message: string | null;
  warning: string | null;
  fit: RoughnessErrors | null;
  holdout: RoughnessErrors | null;
  holdout_points: string[];
  seed: number | null;
  noise_mwc: number | null;
  required_improvement_mwc: number | null;
  groups: RoughnessGroup[];
};

export type ModelVersion = {
  calibration_id: number;
  type: CalibrationType;
  approved_at: string | null;
  approved_by: string | null;
  period: string;
  previous_sha256: string | null;
  sha256: string | null;
  previous_backup: string | null;
  field_validated: boolean;
  confirmed_without_validation: string | null;
  mae_before: number | null;
  mae_after: number | null;
  adjusted_nodes: number | null;
  is_active: boolean;
};

export type Versions = {
  network: { id: number; code: string; name: string };
  active_model: { file: string; sha256: string; modified_at: string; size_bytes: number } | null;
  active_since_calibration: number | null;
  versions: ModelVersion[];
  note: string;
};

export type CalibrationTask = {
  state: string;
  db_status: string | null;
  error: string | null;
  attempts?: number;
  /** F24b: stage and percentage published by the task while it runs. */
  progress?: number | null;
  message?: string | null;
  result: { status: string; calibration_id?: number | null; message?: string; warning?: string | null } | null;
};

const TERMINAL = new Set(["COMPLETED", "FAILED"]);

export function useCalibrationHistory(networkId: number | null) {
  return useQuery<{ network_id: number | null; total: number; calibrations: CalibrationSummary[] }>({
    queryKey: ["calibration-history", networkId],
    enabled: networkId != null,
    queryFn: async () =>
      (await apiClient.get("/calibrations/history", { params: { network_id: networkId, limit: 50 } })).data,
  });
}

export function useCalibrationDetail(id: number | null) {
  return useQuery<CalibrationDetail>({
    queryKey: ["calibration-detail", id],
    enabled: id != null,
    queryFn: async () => (await apiClient.get(`/calibrations/history/${id}`)).data,
  });
}

export function useRoughnessGroups(id: number | null) {
  return useQuery<RoughnessGroups>({
    queryKey: ["roughness-groups", id],
    enabled: id != null,
    queryFn: async () => (await apiClient.get(`/calibrations/${id}/groups`)).data,
  });
}

/** Creates a roughness calibration on the demand one with that id. */
export function useRequestRoughness(networkId: number | null) {
  const qc = useQueryClient();
  return useMutation<{ task_id: string; calibration_id: number; message: string }, unknown, number>({
    mutationFn: async (id) => (await apiClient.post(`/calibrations/${id}/roughness`)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["calibration-history", networkId] }),
  });
}

export function useModelVersions(networkId: number | null) {
  return useQuery<Versions>({
    queryKey: ["calibration-versions", networkId],
    enabled: networkId != null,
    queryFn: async () => (await apiClient.get("/calibrations/versions", { params: { network_id: networkId } })).data,
  });
}

/** Uploads the billing CSV; returns the task_id of the calibration. */
export function useUploadCalibration(networkId: number | null) {
  return useMutation<{ task_id: string; records: number; discarded_rows: number }, unknown, File>({
    mutationFn: async (file) => {
      const form = new FormData();
      form.append("file", file);
      const { data } = await apiClient.post("/calibrations/upload", form, {
        params: { network_id: networkId },
        headers: { "Content-Type": "multipart/form-data" },
      });
      if (!data?.task_id) throw new Error("El servidor no devolvió un identificador de tarea");
      return data;
    },
  });
}

/**
 * Polling of the calibration task until COMPLETED or FAILED. Step 0 of F10a: it only retries
 * transient errors, stops on an error, has a timeout and exposes `waitError` and `retry` so the
 * screen is never left waiting.
 */
export function useCalibrationTask(taskId: string | null, timeoutMs: number = TIMEOUTS_MS.calibration) {
  const timeout = useElapsedTimeout(taskId, timeoutMs);
  const query = useQuery<CalibrationTask>({
    queryKey: ["calibration-task", taskId],
    enabled: !!taskId,
    queryFn: async () => {
      const t = (await apiClient.get(`/tasks/${taskId}`)).data as CalibrationTask;
      if (!TERMINAL.has(t.db_status ?? "")) timeout.check();
      return t;
    },
    retry: retryIfTransient,
    retryDelay: retryDelay,
    refetchInterval: (q) =>
      pollInterval(!(q.state.data && TERMINAL.has(q.state.data.db_status ?? "")), q.state.status, 1500),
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

export function useApproveCalibration(networkId: number | null) {
  const qc = useQueryClient();
  return useMutation<
    { calibration_id: number; status: string; model_sha256: string; backup: string; field_validated: boolean },
    unknown,
    { id: number; phrase: string | null; password: string }
  >({
    mutationFn: async ({ id, phrase, password }) =>
      (
        await apiClient.post(`/calibrations/${id}/approve`, {
          confirm_without_validation: phrase != null,
          confirmation_text: phrase,
          password,
        })
      ).data,
    onSuccess: (_d, { id }) => {
      qc.invalidateQueries({ queryKey: ["calibration-history", networkId] });
      qc.invalidateQueries({ queryKey: ["calibration-detail", id] });
      qc.invalidateQueries({ queryKey: ["calibration-versions", networkId] });
      qc.invalidateQueries({ queryKey: ["network-nodes", networkId] });
    },
  });
}
