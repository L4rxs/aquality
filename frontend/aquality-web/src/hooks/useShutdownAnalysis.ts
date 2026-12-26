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
// "Analizar un cierre" (/watermain) — F4: todo el cálculo en el backend.
//   GET  /scenarios/shutdown/pipes?red_id=…  todas las tuberías (sin límite, sin geometría)
//   GET  …/cierre/tuberias?red_id=…&geometria=true&ids=a,b  geometría solo de la elegida
//        y de las que cierra el análisis (F24b: la red se dibuja con teselas)
//   POST /scenarios/shutdown {red_id, tuberia_id} → task_id (cola simulacion_interactiva)
//   GET  /tasks/{task_id}                       sondeo hasta COMPLETED/FAILED
// El resultado trae TODOS los nodos del modelo y dice qué se cerró en
// realidad: si el modelo no tiene válvulas que aíslen el tramo, se cerró solo
// la tubería y el mensaje lo explica. Nada se calcula ni se inventa aquí.
// ──────────────────────────────────────────────────────────────────────

export type ShutdownNodeStatus =
  | "sin_servicio"
  | "bajo_minimo"
  /** Ya estaba bajo la mínima y empeora más que CAIDA_CRITICA_OPERACION (paso 0 de F6) */
  | "empeora_bajo_minimo"
  | "con_caida"
  | "ya_bajo_minimo"
  | "sin_cambio"
  | "fuente";

export type ShutdownNode = {
  id: string;
  node_type: string;
  status: ShutdownNodeStatus;
  /** sin_servicio: "sin_fuente" (topología) o "presion_nula" (≤ 0 mca con el cierre) */
  status_reason: "sin_fuente" | "presion_nula" | null;
  min_base_pressure_mwc: number | null;
  /** null en los nodos sin fuente: sin fuente no hay presión que mostrar */
  min_shutdown_pressure_mwc: number | null;
  worst_delta_mwc: number | null;
  worst_hour_h: number | null;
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
    /** Fuentes que son extremos del tramo cerrado (no las de toda la red) */
    sources_in_segment: string[];
    /** Fuentes alcanzables desde la tubería sin pasar por una válvula (sin válvulas: toda la red) */
    sources_reachable_without_valve: string[];
    message: string;
  };
  /** Paso 0A de F27: envolvente de las tuberías del segmento aislado (null sin geometría). */
  shutdown_zone?: {
    geometry: GeoJSON.Polygon | GeoJSON.MultiPolygon | null;
    pipes_with_geometry: number;
    segment_pipes: number;
    criterion: string;
  };
  minimum_pressure_mwc: number | null;
  minimum_pressure_rule: { value: number | null; rule: string | null; note: string };
  /** Caída de CAIDA_CRITICA_OPERACION (auditoria_reglas) o null sin valor */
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
  };
  simulation: {
    engine: string;
    demand_model: string;
    duration_h: number;
    steps: number;
    /** Paso 0A de F27: el cierre solo simula presiones del primer día y reutiliza la base. */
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
  /** F24b: etapa y porcentaje que publica la tarea mientras corre. */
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
  /** `geometry` es null en la lista del selector, que se pide sin geometría. */
  features: Array<{ type: "Feature"; geometry: GeoJSON.Geometry | null; properties: ShutdownPipe }>;
};

export function useShutdownAnalysis(pipeId: string | null, networkId: number | null) {
  // /watermain exige una red concreta (paso 0 de F6): la página la toma de
  // useRedObligatoria (la misma que muestra la barra superior); sin red no se
  // pide nada.

  // 1. Todas las tuberías de la red, sin geometría (selector). El mapa las dibuja con
  //    teselas: /watermain ya no descarga la geometría de toda la red (F24b).
  const pipesQuery = useQuery({
    queryKey: ["shutdown-pipes", networkId],
    queryFn: async () => {
      const { data } = await apiClient.get("/scenarios/shutdown/pipes", { params: { network_id: networkId } });
      return data as PipeCollection;
    },
    staleTime: 5 * 60_000,
    enabled: networkId != null,
  });

  // 2. Encolar el análisis al elegir una tubería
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

  // Solo vale la tarea de la tubería y la red que se ven ahora
  const isCurrent = (v?: { network: number; pipe: string } | null) =>
    !!v && v.network === networkId && v.pipe === pipeId;
  const taskId = isCurrent(queued) ? queued!.id : null;

  // 3. Sondeo de la tarea (la base manda sobre Celery, F3). Paso 0 de F10a:
  // reintenta solo errores transitorios, se detiene ante un error y tiene plazo.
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

  /** Reintentar tras un error: reenvía el encolado o vuelve a consultar la tarea. */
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

  // 4. Geometría solo de lo que se dibuja: la tubería elegida y las que cierra el análisis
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
    // Mientras llega la del análisis, se sigue viendo la tubería elegida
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
    /** Geometría de la tubería elegida y de las que cierra el análisis (no la de toda la red). */
    pipesGeoJSON: pipeId ? geometryQuery.data ?? null : null,
    isLoading: pipesQuery.isLoading,
    loadError: pipesQuery.isError ? describeApiError(pipesQuery.error) : null,
  };
}
