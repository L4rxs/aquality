// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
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
// Planes de visita de campo preparados desde la oficina (F12).
//   GET    /visits/suggestions?red_id=       puntos sugeridos con su porqué
//   GET    /visits/plans?red_id=            planes de la red
//   POST   /visits/plans                    crear
//   GET    /visits/plans/{id}               detalle
//   PATCH  /visits/plans/{id}               nombre, fecha/hora, notas
//   POST/PATCH/DELETE /visits/plans/{id}/points[/{pid}]
//   POST   /visits/plans/{id}/links       enlace de solo lectura (token una vez)
//   POST   /visits/plans/{id}/links/{eid}/revoke
//   POST   /visits/plans/{id}/links/renew  generar enlace nuevo (revoca los vigentes)
//   POST   /visits/plans/{id}/pdf           hoja imprimible con QR
//   POST   /visits/plans/{id}/close        cierre con su resumen de confianza
// Nada se estima aquí: sin simulación a la hora de la visita el backend
// devuelve el motivo ("Sin simulación para esa hora").
// ──────────────────────────────────────────────────────────────────────

export type Reason = { type: string; text: string; severity?: string; level?: number };

export type Suggestion = {
  node_id: string;
  score: number;
  reasons: Reason[];
  level: number | null;
  lat: number | null;
  lon: number | null;
  /** F27b: nodos a pocos metros agrupados en este punto (una sola medición en campo). */
  nearby?: { node_id: string; distance_m: number }[];
};

export type Reading = {
  measurement_id: number;
  measured_at: string;
  pressure_mwc: number | null;
  simulated_pressure_mwc: number | null;
  delta_mwc: number | null;
  instrument_code: string;
  capture_type: string;
  field_operator: string | null;
  readings: number;
};

export type PlanPoint = {
  id: number;
  number: number;
  node_id: string;
  origin: "sugerido" | "manual";
  reasons: Reason[];
  access: string | null;
  instrument: string;
  lat: number | null;
  lon: number | null;
  expected_pressure_mwc: number | null;
  band_min_mwc: number | null;
  band_max_mwc: number | null;
  without_simulation: string | null;
  initial_level: number | null;
  current_level: number | null;
  reading: Reading | null;
};

export type PlanLink = {
  id: number;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
  use_count: number;
  created_by: string | null;
  is_current: boolean;
};

export type ShutdownSummary = {
  points: number;
  covered: number;
  pending: string[];
  compared: number;
  not_compared: string[];
  new_n3: string[];
  at_n3: number;
  mae_mwc: number | null;
  bias_mwc: number | null;
  by_point: {
    node_id: string;
    initial_level: number | null;
    final_level: number | null;
    covered: boolean;
    compared: boolean;
    delta_mwc: number | null;
  }[];
  network_before: Record<string, number> | null;
  network_after: Record<string, number>;
  n3_percentage_before: number | null;
  n3_percentage_after: number;
  note: string;
};

export type PlanDetail = {
  id: number;
  name: string;
  notes: string | null;
  status: "abierto" | "cerrado";
  network: { id: number; code: string; name: string };
  visit_date: string;
  local_hour: number;
  created_by: string | null;
  created_at: string;
  closed_by: string | null;
  closed_at: string | null;
  simulation: {
    status: "pendiente" | "ejecutando" | "lista" | "error";
    hour: number;
    model_sha256: string | null;
    computed_at: string | null;
    is_current: boolean;
    reason: string | null;
  };
  points: PlanPoint[];
  coverage: { total: number; covered: number; pending: number };
  closing_summary: ShutdownSummary | null;
  links: PlanLink[];
};

export type PlanSummary = {
  id: number;
  name: string;
  visit_date: string;
  status: "abierto" | "cerrado";
  simulation_status: string;
  created_at: string;
  closed_at: string | null;
  created_by: string | null;
  points: number;
  covered: number;
};

export type CreatedLink = { id: number; token: string; url: string; expires_at: string; notice?: string };

const K = "visits";

export function useSuggestions(networkId: number | null, isActive: boolean) {
  return useQuery({
    queryKey: [K, "suggestions", networkId],
    queryFn: async () => (await apiClient.get(`/visits/suggestions`, { params: { network_id: networkId, limit: 60 } })).data as {
      suggestions: Suggestion[];
      candidates: number;
      nodes_with_band: number;
      criterion: string;
    },
    enabled: networkId != null && isActive,
    staleTime: 30_000,
  });
}

export function usePlans(networkId: number | null) {
  return useQuery({
    queryKey: [K, "plans", networkId],
    queryFn: async () =>
      ((await apiClient.get(`/visits/plans`, { params: { network_id: networkId } })).data as { plans: PlanSummary[] }).plans,
    enabled: networkId != null,
  });
}

const SIMULATION_IN_PROGRESS = new Set(["pendiente", "ejecutando"]);

/**
 * Detalle de un plan; mientras la simulación a la hora de la visita está en
 * curso, se sondea. Paso 0 de F10a: reintenta solo errores transitorios, deja de
 * sondear ante un error, tiene plazo y expone `errorEspera` y `reintentar`.
 */
export function usePlan(planId: number | null) {
  const timeout = useElapsedTimeout(planId, TIMEOUTS_MS.visit);
  const watchedTask = useRef<string | null>(null);
  const query = useQuery({
    queryKey: [K, "plan", planId],
    queryFn: async () => {
      const d = (await apiClient.get(`/visits/plans/${planId}`)).data as PlanDetail;
      if (SIMULATION_IN_PROGRESS.has(d.simulation.status)) {
        // Cada simulación nueva tiene su propio plazo
        const key = `${d.simulation.computed_at ?? ""}:${d.simulation.hour}`;
        if (watchedTask.current !== key) {
          watchedTask.current = key;
          timeout.restart();
        }
        timeout.check();
      } else {
        watchedTask.current = null;
      }
      return d;
    },
    enabled: planId != null,
    retry: retryIfTransient,
    retryDelay: retryDelay,
    refetchInterval: (q) => {
      const d = q.state.data as PlanDetail | undefined;
      return pollInterval(!!d && SIMULATION_IN_PROGRESS.has(d.simulation.status), q.state.status, 2000);
    },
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

function useInvalidate() {
  const qc = useQueryClient();
  return (plan?: PlanDetail) => {
    if (plan) qc.setQueryData([K, "plan", plan.id], plan);
    qc.invalidateQueries({ queryKey: [K, "plans"] });
  };
}

export function useCreatePlan() {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async (body: { network_id: number; name: string; visit_date: string; notes?: string; nodes: string[] }) =>
      (await apiClient.post(`/visits/plans`, body)).data as PlanDetail,
    onSuccess: inv,
  });
}

export function useEditPlan(planId: number) {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async (body: { name?: string; visit_date?: string; notes?: string | null }) =>
      (await apiClient.patch(`/visits/plans/${planId}`, body)).data as PlanDetail,
    onSuccess: inv,
  });
}

export function useAddPoint(planId: number) {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async (body: { node_id: string; access?: string; instrument?: string }) =>
      (await apiClient.post(`/visits/plans/${planId}/points`, body)).data as PlanDetail,
    onSuccess: inv,
  });
}

export function useEditPoint(planId: number) {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async ({ id, ...body }: { id: number; access?: string; instrument?: string }) =>
      (await apiClient.patch(`/visits/plans/${planId}/points/${id}`, body)).data as PlanDetail,
    onSuccess: inv,
  });
}

export function useRemovePoint(planId: number) {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async (id: number) => (await apiClient.delete(`/visits/plans/${planId}/points/${id}`)).data as PlanDetail,
    onSuccess: inv,
  });
}

export function useSimulatePlan(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => (await apiClient.post(`/visits/plans/${planId}/simulate`)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

export function useCreateLink(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (days: number) =>
      (await apiClient.post(`/visits/plans/${planId}/links`, { days })).data as CreatedLink,
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

/**
 * "Generar enlace nuevo" (paso 0 de F10a): revoca los enlaces vigentes del plan
 * y crea uno. Queda en la bitácora de accesos.
 */
export function useRenewLink(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (days: number) =>
      (await apiClient.post(`/visits/plans/${planId}/links/renew`, { days })).data as CreatedLink & {
        revoked: number[];
      },
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

export function useRevokeLink(planId: number) {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async (linkId: number) =>
      (await apiClient.post(`/visits/plans/${planId}/links/${linkId}/revoke`)).data as PlanDetail,
    onSuccess: inv,
  });
}

/**
 * Descarga la hoja imprimible y devuelve el enlace de su QR. Paso 0 de F10a:
 * si el plan ya tiene un enlace vigente, el servidor lo reutiliza (`nuevo:
 * false`); solo crea uno si no hay ninguno.
 */
export function useDownloadPdf(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (days: number) => {
      const r = await apiClient.post(`/visits/plans/${planId}/pdf`, { days }, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `plan_visita_${planId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      return {
        link: (r.headers["x-visit-link"] as string | undefined) ?? null,
        newItem: r.headers["x-visit-link-new"] === "1",
      };
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

export function useClosePlan(planId: number) {
  const inv = useInvalidate();
  return useMutation({
    mutationFn: async (confirm_pending: boolean) =>
      (await apiClient.post(`/visits/plans/${planId}/close`, { confirm_pending })).data as PlanDetail,
    onSuccess: inv,
  });
}
