// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// What-If scenarios — only data from the backend (Week 1, R4 audit). Without scenarios in memory or
// example deltas: if the API fails, the mutation/query stays in error and the UI reports it.
// ──────────────────────────────────────────────────────────────────────

/** Parameters of a modification; each type uses its own. */
export type ScenarioParameters = {
  new_status?: "open" | "closed";
  diameter_mm?: number;
  demand_ls?: number;
  level_m?: number;
  velocity?: number;
  start_node?: string;
  end_node?: string;
  length_m?: number;
};

/** Modification types offered by the UI. */
export type Modification = {
  type:
    | "VALVE_STATUS"
    | "PIPE_STATUS"
    | "PUMP_STATUS"
    | "PIPE_DIAMETER"
    | "NODE_DEMAND"
    | "TANK_LEVEL"
    | "PIPE_ADD"
    | "PUMP_SPEED";
  element_id: string;
  parameters: ScenarioParameters;
};

/** Types the engine (api/tasks/scenarios.py) knows how to apply today. */
export const SUPPORTED_TYPES: ReadonlySet<Modification["type"]> = new Set([
  "VALVE_STATUS",
  "PIPE_STATUS",
  "PUMP_STATUS",
  "PIPE_DIAMETER",
  "NODE_DEMAND",
]);

export type ScenarioPayload = {
  name: string;
  network_code: string;
  changes: Modification[];
};

export type ScenarioResultPoint = {
  node_id: string;
  simulation_hour: number | null;
  pressure_mwc: number | null;
  pressure_delta_mwc: number;
  lat: number | null;
  lon: number | null;
  node_type: string | null;
  elevation: number | null;
  base_demand: number | null;
};

export type ScenarioSummary = {
  total_nodes: number;
  improved_nodes: number;
  /** Delta between -5 and 0 mca (it includes nodes without change) */
  mildly_worsened_nodes: number;
  critically_worsened_nodes: number;
  min_delta_mwc: number | null;
  max_delta_mwc: number | null;
  mean_pressure_delta: number | null;
};

export type Scenario = {
  id: number;
  name: string;
  status: "borrador" | "simulando" | "completado" | "error";
  simulated_at: string | null;
  result_notes: string | null;
  network_code: string;
  results?: ScenarioResultPoint[];
  summary?: ScenarioSummary | null;
};

/** Translates a modification of the UI into the vocabulary of the backend. */
export function toBackendChange(m: Modification) {
  const close = m.parameters?.new_status === "closed";
  switch (m.type) {
    case "VALVE_STATUS":
    case "PIPE_STATUS":
      return { type: close ? "cerrar_valvula" : "abrir_valvula", element_id: m.element_id, parameters: {} };
    case "PUMP_STATUS":
      // The engine opens any link with 'abrir_valvula' (LinkStatus.Open)
      return { type: close ? "cerrar_bomba" : "abrir_valvula", element_id: m.element_id, parameters: {} };
    case "PIPE_DIAMETER":
      return { type: "cambiar_diametro", element_id: m.element_id, parameters: { diameter_mm: m.parameters.diameter_mm } };
    case "NODE_DEMAND":
      return { type: "agregar_demanda", element_id: m.element_id, parameters: { demand_ls: m.parameters.demand_ls } };
    default:
      throw new Error(`La modificación "${m.type}" aún no está soportada por el motor hidráulico.`);
  }
}

/** Scenario as the API sends it (POST /scenarios and GET /scenarios/{id}). */
type ScenarioDto = {
  id: number;
  name: string;
  status: Scenario["status"];
  simulated_at?: string | null;
  result_notes?: string | null;
  network_code: string;
  results?: Array<{
    node_id: string;
    hour?: number | null;
    modified_pressure_mwc?: number | null;
    pressure_delta_mwc: number;
    lat?: number | null;
    lon?: number | null;
    node_type?: string | null;
    elevation?: number | null;
    base_demand?: number | null;
  }>;
  results_summary?: {
    total_nodes: number;
    improved_nodes_green: number;
    mild_nodes_yellow: number;
    critical_nodes_red: number;
    min_delta_mwc?: number | null;
    max_delta_mwc?: number | null;
    mean_delta_mwc?: number | null;
  } | null;
};

function scenarioMap(data: ScenarioDto): Scenario {
  const r = data.results_summary;
  return {
    id: data.id,
    name: data.name,
    status: data.status,
    simulated_at: data.simulated_at ?? null,
    result_notes: data.result_notes ?? null,
    network_code: data.network_code,
    results: (data.results ?? []).map((x) => ({
      node_id: x.node_id,
      simulation_hour: x.hour ?? null,
      pressure_mwc: x.modified_pressure_mwc ?? null,
      pressure_delta_mwc: x.pressure_delta_mwc,
      lat: x.lat ?? null,
      lon: x.lon ?? null,
      node_type: x.node_type ?? null,
      elevation: x.elevation ?? null,
      base_demand: x.base_demand ?? null,
    })),
    summary: r
      ? {
          total_nodes: r.total_nodes,
          improved_nodes: r.improved_nodes_green,
          mildly_worsened_nodes: r.mild_nodes_yellow,
          critically_worsened_nodes: r.critical_nodes_red,
          min_delta_mwc: r.min_delta_mwc ?? null,
          max_delta_mwc: r.max_delta_mwc ?? null,
          mean_pressure_delta: r.mean_delta_mwc ?? null,
        }
      : null,
  };
}

export function useSimulation() {
  const queryClient = useQueryClient();

  const createMutation = useMutation<Scenario, unknown, ScenarioPayload>({
    mutationFn: async (payload) => {
      const changes = payload.changes.map(toBackendChange);
      const { data } = await apiClient.post<ScenarioDto>("/scenarios", {
        name: payload.name,
        network_code: payload.network_code,
        changes,
      });
      return scenarioMap(data);
    },
  });

  const simulateMutation = useMutation<{ task_id: string }, unknown, number>({
    mutationFn: async (scenarioId) => {
      const { data } = await apiClient.post<{ task_id: string }>(`/scenarios/${scenarioId}/simulate`);
      return data;
    },
    onSuccess: (_, scenarioId) => {
      queryClient.invalidateQueries({ queryKey: ["scenario", scenarioId] });
    },
  });

  return {
    createScenario: createMutation.mutateAsync,
    isCreating: createMutation.isPending,
    simulateScenario: simulateMutation.mutateAsync,
    isSimulating: simulateMutation.isPending,
  };
}

/** Status of the scenario with polling every 2 s while it simulates. */
export function useScenarioStatus(id: number | null) {
  return useQuery<Scenario | null>({
    queryKey: ["scenario", id],
    queryFn: async () => {
      if (!id) return null;
      const { data } = await apiClient.get<ScenarioDto>(`/scenarios/${id}`);
      return scenarioMap(data);
    },
    enabled: !!id,
    refetchInterval: (query) => {
      const data = query.state.data as Scenario | null;
      return data && data.status === "simulando" ? 2000 : false;
    },
    staleTime: 500,
  });
}

/** Comparative summary: it comes from the same detail of the scenario (results_summary). */
export function useScenarioComparison(id: number | null) {
  const status = useScenarioStatus(id);
  return { ...status, data: status.data?.summary ?? null };
}
