// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { progresoDeTarea } from "@/components/estado/BarraProgreso";
import {
  PLAZOS_MS,
  describirErrorEspera,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
  usePlazoEspera,
} from "@/lib/tareas/espera";

/**
 * Contingency mode (E0m). The backend simulates the failure on a copy of the active
 * model; here it is only requested, polled and shown.
 */
export type ElementType = "pump" | "reservoir" | "tank" | "pipe";
export type Failure = { element_type: ElementType; element_ids: string[]; start_hour: number; duration_h: number };

export type ContingencyNode = {
  id: string;
  sector: string | null;
  /** Same states as the shutdown analysis, plus "ya_sin_servicio" (not caused by the failure). */
  state: string;
  first_out_clock: string | null;
  hours_out: number;
  undelivered_m3: number | null;
  failure_min_pressure_mwc: number | null;
  lon: number | null;
  lat: number | null;
};

export type ContingencySector = {
  /** null: nodes the model does not assign to a sector. */
  name: string | null;
  nodes: number;
  nodes_without_service: number;
  nodes_low_pressure: number;
  first_out_clock: string | null;
  max_hours_out: number;
  undelivered_m3: number | null;
};

export type ContingencyTank = {
  id: string;
  outcome: "empties" | "lasts" | "no_data" | "failed";
  reserve_h: number | null;
  usable_volume_m3?: number | null;
  empty_at_clock?: string;
};

export type ContingencyResult = {
  estado: "completado";
  network: { id: number; code: string; name: string };
  failure: {
    element_type: ElementType;
    element_ids: string[];
    start_clock: string;
    end_clock: string;
    duration_h: number;
    isolation_messages: string[];
  };
  summary: {
    nodes: number;
    without_service: number;
    low_pressure: number;
    already_without_service: number;
    undelivered_m3: number | null;
    first_out_clock: string | null;
  };
  sectors: ContingencySector[];
  tanks: ContingencyTank[];
  restoration: {
    criterion: string;
    endorsed: boolean;
    order: { position: number; name: string | null; undelivered_m3: number | null; first_out_clock: string }[];
  };
  notice: string | null;
  nodes: ContingencyNode[];
  min_pressure_mwc: number | null;
  model: { version: number | null; sha256: string; simulated_at: string };
  confidence: { total: number; levels: Record<string, number> };
  simulation: { engine: string; demand_model: string; full_demand_pressure_mwc: number | null; unconverged_hours: string[] };
};

type Task = {
  state: string;
  progress?: number | null;
  mensaje?: string | null;
  estado_db: string | null;
  error: string | null;
  result: ContingencyResult | { estado: "error"; mensaje: string } | null;
};

const DONE = new Set(["COMPLETED", "FAILED"]);

export function useContingency(networkId: number | null) {
  const elements = useQuery({
    queryKey: ["contingency-elements", networkId],
    queryFn: async () =>
      (
        await apiClient.get<{ elements: { type: ElementType; id: string }[] }>("/contingency/elements", {
          params: { network_id: networkId },
        })
      ).data.elements,
    enabled: networkId != null,
    staleTime: 5 * 60_000,
  });

  const [queued, setQueued] = useState<{ taskId: string; networkId: number } | null>(null);
  const run = useMutation<string, unknown, { networkId: number; failure: Failure }>({
    mutationFn: async (v) =>
      (await apiClient.post<{ task_id: string }>("/contingency", { network_id: v.networkId, ...v.failure })).data.task_id,
    onMutate: () => setQueued(null),
    onSuccess: (taskId, v) => setQueued({ taskId, networkId: v.networkId }),
  });
  // Another network was chosen meanwhile: its analysis is not this one
  const current = run.variables?.networkId === networkId;
  const taskId = queued?.networkId === networkId ? queued.taskId : null;

  const deadline = usePlazoEspera(taskId, PLAZOS_MS.contingency);
  const task = useQuery<Task>({
    queryKey: ["contingency-task", taskId],
    enabled: !!taskId,
    queryFn: async () => {
      const t = (await apiClient.get<Task>(`/tareas/${taskId}`)).data;
      if (!DONE.has(t.estado_db ?? "")) deadline.comprobar();
      return t;
    },
    retry: reintentarSiTransitorio,
    retryDelay: retrasoReintento,
    refetchInterval: (q) => intervaloMientras(!DONE.has(q.state.data?.estado_db ?? ""), q.state.status, 1000),
  });

  const r = task.data?.result;
  const finished = DONE.has(task.data?.estado_db ?? "");
  const result = task.data?.estado_db === "COMPLETED" && r?.estado === "completado" ? r : null;
  let error: string | null = null;
  if (current && run.isError) error = describirErrorEspera(run.error);
  else if (task.isError) error = describirErrorEspera(task.error);
  else if (finished && !result)
    error = (r?.estado === "error" ? r.mensaje : null) ?? task.data?.error ?? "El análisis terminó con error";

  return {
    elements: elements.data ?? [],
    elementsLoading: elements.isLoading,
    elementsError: elements.isError ? describirErrorEspera(elements.error) : null,
    simulate: (failure: Failure) => networkId != null && run.mutate({ networkId, failure }),
    retry: () => {
      if (!taskId || finished) {
        if (current && run.variables) run.mutate(run.variables);
      } else {
        deadline.reiniciar();
        void task.refetch();
      }
    },
    busy: !error && !result && ((current && run.isPending) || !!taskId),
    progress: progresoDeTarea(task.data),
    error,
    result,
  };
}
