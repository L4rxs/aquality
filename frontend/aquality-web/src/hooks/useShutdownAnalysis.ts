// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { taskProgress } from "@/components/status/ProgressBar";
import { describeApiError } from "@/lib/api/errors";
import {
  TIMEOUTS_MS,
  describeWaitError,
  pollInterval,
  retryIfTransient,
  retryDelay,
  useElapsedTimeout,
} from "@/lib/tasks/wait";

// ──────────────────────────────────────────────────────────────────────
// "Analizar un cierre" (/watermain) — F4: the whole calculation in the backend.
//   GET  /scenarios/shutdown/pipes?network_id=…  every pipe (without limit, without geometry)
//   GET  /scenarios/shutdown/pipes?network_id=…&geometry=true&ids=a,b  geometry only of the
//        chosen one and those the analysis closes (F24b: the network is drawn with tiles)
//   POST /scenarios/shutdown {network_id, pipe_id} → task_id (simulation_interactive queue)
//   GET  /tasks/{task_id}                        polling until COMPLETED/FAILED
// The result brings EVERY node of the model and says what was really closed: if the model has no
// valves that isolate the stretch, only the pipe was closed and the message explains it. Nothing is
// computed or invented here.
// ──────────────────────────────────────────────────────────────────────

export type ShutdownNodeStatus =
  | "sin_servicio"
  | "bajo_minimo"
  /** It was already below the minimum and worsens more than CAIDA_CRITICA_OPERACION (step 0 of F6) */
  | "empeora_bajo_minimo"
  | "con_caida"
  | "ya_bajo_minimo"
  | "sin_cambio"
  | "fuente";

export type ShutdownNode = {
  id: string;
  node_type: string;
  status: ShutdownNodeStatus;
  /**
   * sin_servicio: "sin_fuente" (topology), "suministro_agotado" (the tank that was left empties) or
   * "presion_nula" (≤ 0 mca with the shutdown)
   */
  status_reason: "sin_fuente" | "suministro_agotado" | "presion_nula" | null;
  min_base_pressure_mwc: number | null;
  /** null in the nodes without a source: without a source there is no pressure to show */
  min_shutdown_pressure_mwc: number | null;
  worst_delta_mwc: number | null;
  worst_hour_h: number | null;
  /** Hour from which the node has no source (0 = from the start). Absent in old analyses. */
  supply_loss_hour_h?: number | null;
  lon: number | null;
  lat: number | null;
};

export type ClosedElement = {
  id: string;
  type: "tuberia" | "valvula" | "bomba";
  start_node: string;
  end_node: string;
  reason: string;
};

export type ShutdownResult = {
  status: "completado";
  network: { id: number; code: string; name: string };
  pipe_id: string;
  isolation: {
    mode: "valvulas_del_modelo" | "solo_tuberia";
    boundary: Omit<ClosedElement, "reason">[];
    closed_elements: ClosedElement[];
    segment: { nodes: string[]; pipes: string[] };
    /** Sources that are ends of the closed stretch (not those of the whole network) */
    sources_in_segment: string[];
    /**
     * Sources reachable from the pipe without going through a valve (without valves: the whole
     * network)
     */
    sources_reachable_without_valve: string[];
    message: string;
  };
  /** Step 0A of F27: envelope of the pipes of the isolated segment (null without geometry). */
  shutdown_zone?: {
    geometry: GeoJSON.Polygon | GeoJSON.MultiPolygon | null;
    pipes_with_geometry: number;
    segment_pipes: number;
    criterion: string;
  };
  minimum_pressure_mwc: number | null;
  minimum_pressure_rule: { value: number | null; rule: string | null; note: string };
  /** CAIDA_CRITICA_OPERACION drop (audit_rules) or null without a value */
  drop_threshold_mwc: number | null;
  drop_rule: { value: number | null; rule: string | null; note: string; status: string | null };
  summary: {
    total_nodes: number;
    nodes_in_model: number;
    by_status: Record<ShutdownNodeStatus, number>;
    /** sin_servicio + bajo_minimo + empeora_bajo_minimo */
    affected: number;
    without_service_zero_pressure: number;
    demand_without_service_ls: number | null;
    maximum_drop_mwc: number | null;
    mean_drop_affected_mwc: number | null;
    nodes_with_drop: number;
    /** Nodes that keep their service until a tank empties. Absent in old analyses. */
    without_service_supply_depleted?: number;
    first_supply_loss_hour_h?: number | null;
    emptied_tanks?: Array<{ id: string; hour_h: number }>;
  };
  simulation: {
    engine: string;
    demand_model: string;
    duration_h: number;
    steps: number;
    /**
     * Step 0A of F27: the shutdown only simulates pressures of the first day and reuses the
     * baseline.
     */
    quality_skipped?: string | null;
    model_duration_h?: number | null;
    base_reused?: boolean;
  };
  nodes: ShutdownNode[];
  nodes_without_location: number;
  affected_users: number | null;
  affected_population: number | null;
  users_note: string;
  duration_s: number;
};

export type ShutdownPipe = {
  id: string;
  start_node_id: string;
  end_node_id: string;
  diameter_mm: number | null;
  length_m: number | null;
  material: string | null;
};

type Task = {
  state: string;
  /** F24b: stage and percentage published by the task while it runs. */
  progress?: number | null;
  message?: string | null;
  db_status: string | null;
  error: string | null;
  result: (ShutdownResult | { status: "error"; message: string }) | null;
};

export type ShutdownPhase = "inactivo" | "encolando" | "simulando" | "listo" | "error";

const TERMINAL = new Set(["COMPLETED", "FAILED"]);

export type PipeCollection = {
  type: "FeatureCollection";
  count: number;
  /** `geometry` is null in the list of the selector, which is requested without geometry. */
  features: Array<{ type: "Feature"; geometry: GeoJSON.Geometry | null; properties: ShutdownPipe }>;
};

export function useShutdownAnalysis(pipeId: string | null, networkId: number | null) {
  // /watermain requires a specific network (step 0 of F6): the page takes it from
  // useRequiredNetwork (the same one the top bar shows); without a network nothing is requested.

  // 1. Every pipe of the network, without geometry (selector). The map draws them with tiles:
  //    /watermain no longer downloads the geometry of the whole network (F24b).
  const pipesQuery = useQuery({
    queryKey: ["shutdown-pipes", networkId],
    queryFn: async () => {
      const { data } = await apiClient.get("/scenarios/shutdown/pipes", { params: { network_id: networkId } });
      return data as PipeCollection;
    },
    staleTime: 5 * 60_000,
    enabled: networkId != null,
  });

  // 2. Enqueue the analysis when a pipe is chosen
  const [queued, setQueued] = useState<{ id: string; network: number; pipe: string } | null>(null);
  const enqueue = useMutation<string, unknown, { network: number; pipe: string }>({
    mutationFn: async ({ network, pipe }) => {
      const { data } = await apiClient.post("/scenarios/shutdown", { network_id: network, pipe_id: pipe });
      if (!data?.task_id) throw new Error("El servidor no devolvió un identificador de tarea");
      return data.task_id as string;
    },
    onSuccess: (id, vars) => setQueued({ id, ...vars }),
  });
  const { mutate } = enqueue;

  useEffect(() => {
    if (pipeId && networkId != null) mutate({ network: networkId, pipe: pipeId });
  }, [pipeId, networkId, mutate]);

  // Only the task of the pipe and network seen now is valid
  const isCurrent = (v?: { network: number; pipe: string } | null) =>
    !!v && v.network === networkId && v.pipe === pipeId;
  const taskId = isCurrent(queued) ? queued!.id : null;

  // 3. Polling of the task (the database rules over Celery, F3). Step 0 of F10a: it only retries
  //    transient errors, stops on an error and has a timeout.
  const timeout = useElapsedTimeout(taskId, TIMEOUTS_MS.shutdown);
  const task = useQuery<Task>({
    queryKey: ["shutdown-task", taskId],
    enabled: !!taskId,
    queryFn: async () => {
      const t = (await apiClient.get(`/tasks/${taskId}`)).data as Task;
      if (!TERMINAL.has(t.db_status ?? "")) timeout.check();
      return t;
    },
    retry: retryIfTransient,
    retryDelay: retryDelay,
    refetchInterval: (q) =>
      pollInterval(!(q.state.data && TERMINAL.has(q.state.data.db_status ?? "")), q.state.status, 1000),
  });

  /** Retry after an error: resends the enqueuing or queries the task again. */
  const { refetch } = task;
  const retry = useCallback(() => {
    if (!pipeId || networkId == null) return;
    if (!taskId || task.data?.db_status === "FAILED") {
      mutate({ network: networkId, pipe: pipeId });
    } else {
      timeout.restart();
      void refetch();
    }
  }, [pipeId, networkId, taskId, task.data?.db_status, mutate, timeout, refetch]);

  const result = useMemo<ShutdownResult | null>(() => {
    const r = task.data?.result;
    if (task.data?.db_status !== "COMPLETED" || !r || r.status !== "completado") return null;
    return r as ShutdownResult;
  }, [task.data]);

  let phase: ShutdownPhase = "inactivo";
  let error: string | null = null;
  if (pipeId) {
    if (enqueue.isError && isCurrent(enqueue.variables)) {
      phase = "error";
      error = describeWaitError(enqueue.error);
    } else if (!taskId) {
      phase = "encolando";
    } else if (task.isError) {
      phase = "error";
      error = describeWaitError(task.error);
    } else if (task.data?.db_status === "FAILED") {
      phase = "error";
      const r = task.data.result;
      error = (r && r.status === "error" ? r.message : null) ?? task.data.error ?? "El análisis terminó con error";
    } else if (result) {
      phase = "listo";
    } else {
      phase = "simulando";
    }
  }

  // 4. Geometry only of what is drawn: the chosen pipe and those the analysis closes
  const currentResult = pipeId && result?.pipe_id === pipeId ? result : null;
  const geometryIds = useMemo(() => {
    if (!pipeId) return [];
    const ids = new Set([pipeId]);
    for (const e of currentResult?.isolation.closed_elements ?? []) if (e.type === "tuberia") ids.add(e.id);
    return [...ids].sort();
  }, [pipeId, currentResult]);
  const geometryQuery = useQuery({
    queryKey: ["shutdown-geometry", networkId, geometryIds.join(",")],
    queryFn: async () => {
      const { data } = await apiClient.get("/scenarios/shutdown/pipes", {
        params: { network_id: networkId, geometry: true, ids: geometryIds.join(",") },
      });
      return data as PipeCollection;
    },
    staleTime: 5 * 60_000,
    enabled: networkId != null && geometryIds.length > 0,
    // While the geometry of the analysis arrives, the chosen pipe is still seen
    placeholderData: (preliminary) => preliminary,
  });

  const pipes = useMemo<ShutdownPipe[]>(
    () => pipesQuery.data?.features.map((f) => f.properties) ?? [],
    [pipesQuery.data]
  );

  return {
    networkId,
    phase,
    error,
    progress: taskProgress(task.data),
    retry,
    result: currentResult,
    pipes,
    /** Geometry of the chosen pipe and of those the analysis closes (not that of the whole network). */
    pipesGeoJSON: pipeId ? geometryQuery.data ?? null : null,
    isLoading: pipesQuery.isLoading,
    loadError: pipesQuery.isError ? describeApiError(pipesQuery.error) : null,
  };
}
