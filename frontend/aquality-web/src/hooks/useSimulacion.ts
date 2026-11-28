// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// Escenarios What-If — solo datos del backend (Semana 1, auditoría R4).
// Sin escenarios en memoria ni deltas de ejemplo: si la API falla, la
// mutación/consulta queda en error y la UI lo informa.
// ──────────────────────────────────────────────────────────────────────

/** Tipos de modificación que ofrece la UI. */
export type Modificacion = {
  tipo:
    | "VALVE_STATUS"
    | "PIPE_STATUS"
    | "PUMP_STATUS"
    | "PIPE_DIAMETER"
    | "NODE_DEMAND"
    | "TANK_LEVEL"
    | "PIPE_ADD"
    | "PUMP_SPEED";
  elemento_id: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  parametros: Record<string, any>;
};

/** Tipos que el motor (api/tasks/scenarios.py) sabe aplicar hoy. */
export const TIPOS_SOPORTADOS: ReadonlySet<Modificacion["tipo"]> = new Set([
  "VALVE_STATUS",
  "PIPE_STATUS",
  "PUMP_STATUS",
  "PIPE_DIAMETER",
  "NODE_DEMAND",
]);

export type EscenarioPayload = {
  nombre: string;
  municipio_codigo: string;
  modificaciones: Modificacion[];
};

export type EscenarioResultPoint = {
  nodo_id: string;
  hora_simulacion: number | null;
  presion_mca: number | null;
  presion_delta_mca: number;
  lat: number | null;
  lon: number | null;
};

export type ResumenEscenario = {
  total_nodos: number;
  nodos_mejoran: number;
  /** Delta entre -5 y 0 mca (incluye nodos sin cambio) */
  nodos_empeoran_leve: number;
  nodos_empeoran_critico: number;
  delta_min_mca: number | null;
  delta_max_mca: number | null;
  presion_promedio_delta: number | null;
};

export type Escenario = {
  id: number;
  nombre: string;
  estado: "borrador" | "simulando" | "completado" | "error";
  simulado_en: string | null;
  notas_resultado: string | null;
  municipio_codigo: string;
  resultados?: EscenarioResultPoint[];
  resumen?: ResumenEscenario | null;
};

/** Traduce una modificación de la UI al vocabulario del backend. */
export function aModificacionBackend(m: Modificacion) {
  const cerrar = m.parametros?.nuevo_estado === "closed";
  switch (m.tipo) {
    case "VALVE_STATUS":
    case "PIPE_STATUS":
      return { tipo: cerrar ? "cerrar_valvula" : "abrir_valvula", elemento_id: m.elemento_id, parametros: {} };
    case "PUMP_STATUS":
      // El motor abre cualquier enlace con 'abrir_valvula' (LinkStatus.Open)
      return { tipo: cerrar ? "cerrar_bomba" : "abrir_valvula", elemento_id: m.elemento_id, parametros: {} };
    case "PIPE_DIAMETER":
      return { tipo: "cambiar_diametro", elemento_id: m.elemento_id, parametros: { diametro_mm: m.parametros.diametro_mm } };
    case "NODE_DEMAND":
      return { tipo: "agregar_demanda", elemento_id: m.elemento_id, parametros: { demanda_ls: m.parametros.demanda_ls } };
    default:
      throw new Error(`La modificación "${m.tipo}" aún no está soportada por el motor hidráulico.`);
  }
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function mapEscenario(data: any): Escenario {
  const r = data?.resumen_resultados;
  return {
    id: data.id,
    nombre: data.nombre,
    estado: data.estado,
    simulado_en: data.simulado_en ?? null,
    notas_resultado: data.notas_resultado ?? null,
    municipio_codigo: data.municipio_codigo,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    resultados: (data.resultados ?? []).map((x: any) => ({
      nodo_id: x.nodo_id,
      hora_simulacion: x.hora ?? null,
      presion_mca: x.presion_modificada_mca ?? null,
      presion_delta_mca: x.delta_presion_mca,
      lat: x.lat ?? null,
      lon: x.lon ?? null,
    })),
    resumen: r
      ? {
          total_nodos: r.total_nodos ?? 0,
          nodos_mejoran: r.nodos_mejoran_verde ?? 0,
          nodos_empeoran_leve: r.nodos_leve_amarillo ?? 0,
          nodos_empeoran_critico: r.nodos_criticos_rojo ?? 0,
          delta_min_mca: r.delta_min_mca ?? null,
          delta_max_mca: r.delta_max_mca ?? null,
          presion_promedio_delta: r.delta_promedio_mca ?? null,
        }
      : null,
  };
}

export function useSimulacion() {
  const queryClient = useQueryClient();

  const crearMutation = useMutation<Escenario, unknown, EscenarioPayload>({
    mutationFn: async (payload) => {
      const modificaciones = payload.modificaciones.map(aModificacionBackend);
      const { data } = await apiClient.post("/escenarios", {
        nombre: payload.nombre,
        municipio_codigo: payload.municipio_codigo,
        modificaciones,
      });
      return mapEscenario(data);
    },
  });

  const simularMutation = useMutation<{ task_id: string }, unknown, number>({
    mutationFn: async (escenarioId) => {
      const { data } = await apiClient.post<{ task_id: string }>(`/escenarios/${escenarioId}/simular`);
      return data;
    },
    onSuccess: (_, escenarioId) => {
      queryClient.invalidateQueries({ queryKey: ["escenario", escenarioId] });
    },
  });

  return {
    crearEscenario: crearMutation.mutateAsync,
    isCreando: crearMutation.isPending,
    simularEscenario: simularMutation.mutateAsync,
    isSimulando: simularMutation.isPending,
  };
}

/** Estado del escenario con polling cada 2 s mientras simula. */
export function useEscenarioStatus(id: number | null) {
  return useQuery<Escenario | null>({
    queryKey: ["escenario", id],
    queryFn: async () => {
      if (!id) return null;
      const { data } = await apiClient.get(`/escenarios/${id}`);
      return mapEscenario(data);
    },
    enabled: !!id,
    refetchInterval: (query) => {
      const data = query.state.data as Escenario | null;
      return data && data.estado === "simulando" ? 2000 : false;
    },
    staleTime: 500,
  });
}

/** Resumen comparativo: sale del mismo detalle del escenario (resumen_resultados). */
export function useEscenarioComparacion(id: number | null) {
  const status = useEscenarioStatus(id);
  return { ...status, data: status.data?.resumen ?? null };
}
