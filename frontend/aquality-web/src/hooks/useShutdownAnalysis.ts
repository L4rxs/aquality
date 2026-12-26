// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useCallback, useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { progresoDeTarea } from "@/components/estado/BarraProgreso";
import { describeApiError } from "@/lib/api/errors";
import {
  PLAZOS_MS,
  describirErrorEspera,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
  usePlazoEspera,
} from "@/lib/tareas/espera";

// ──────────────────────────────────────────────────────────────────────
// "Analizar un cierre" (/watermain) — F4: todo el cálculo en el backend.
//   GET  /escenarios/cierre/tuberias?red_id=…  todas las tuberías (sin límite, sin geometría)
//   GET  …/cierre/tuberias?red_id=…&geometria=true&ids=a,b  geometría solo de la elegida
//        y de las que cierra el análisis (F24b: la red se dibuja con teselas)
//   POST /escenarios/cierre {red_id, tuberia_id} → task_id (cola simulacion_interactiva)
//   GET  /tareas/{task_id}                       sondeo hasta COMPLETED/FAILED
// El resultado trae TODOS los nodos del modelo y dice qué se cerró en
// realidad: si el modelo no tiene válvulas que aíslen el tramo, se cerró solo
// la tubería y el mensaje lo explica. Nada se calcula ni se inventa aquí.
// ──────────────────────────────────────────────────────────────────────

export type EstadoNodoCierre =
  | "sin_servicio"
  | "bajo_minimo"
  /** Ya estaba bajo la mínima y empeora más que CAIDA_CRITICA_OPERACION (paso 0 de F6) */
  | "empeora_bajo_minimo"
  | "con_caida"
  | "ya_bajo_minimo"
  | "sin_cambio"
  | "fuente";

export type NodoCierre = {
  id: string;
  tipo_nodo: string;
  estado: EstadoNodoCierre;
  /** sin_servicio: "sin_fuente" (topología) o "presion_nula" (≤ 0 mca con el cierre) */
  motivo_estado: "sin_fuente" | "presion_nula" | null;
  presion_base_min_mca: number | null;
  /** null en los nodos sin fuente: sin fuente no hay presión que mostrar */
  presion_cierre_min_mca: number | null;
  delta_peor_mca: number | null;
  hora_peor_h: number | null;
  lon: number | null;
  lat: number | null;
};

export type ElementoCerrado = {
  id: string;
  tipo: "tuberia" | "valvula" | "bomba";
  nodo_inicio: string;
  nodo_fin: string;
  motivo: string;
};

export type ResultadoCierre = {
  estado: "completado";
  red: { id: number; codigo: string; nombre: string };
  tuberia_id: string;
  aislamiento: {
    modo: "valvulas_del_modelo" | "solo_tuberia";
    frontera: Omit<ElementoCerrado, "motivo">[];
    elementos_cerrados: ElementoCerrado[];
    segmento: { nodos: string[]; tuberias: string[] };
    /** Fuentes que son extremos del tramo cerrado (no las de toda la red) */
    fuentes_en_segmento: string[];
    /** Fuentes alcanzables desde la tubería sin pasar por una válvula (sin válvulas: toda la red) */
    fuentes_alcanzables_sin_valvula: string[];
    mensaje: string;
  };
  /** Paso 0A de F27: envolvente de las tuberías del segmento aislado (null sin geometría). */
  zona_cierre?: {
    geometria: GeoJSON.Polygon | GeoJSON.MultiPolygon | null;
    tuberias_con_geometria: number;
    tuberias_segmento: number;
    criterio: string;
  };
  presion_minima_mca: number | null;
  regla_presion_minima: { valor: number | null; regla: string | null; nota: string };
  /** Caída de CAIDA_CRITICA_OPERACION (auditoria_reglas) o null sin valor */
  caida_umbral_mca: number | null;
  regla_caida: { valor: number | null; regla: string | null; nota: string; estado: string | null };
  resumen: {
    total_nodos: number;
    nodos_en_modelo: number;
    por_estado: Record<EstadoNodoCierre, number>;
    /** sin_servicio + bajo_minimo + empeora_bajo_minimo */
    afectados: number;
    sin_servicio_por_presion_nula: number;
    demanda_sin_servicio_ls: number | null;
    caida_maxima_mca: number | null;
    caida_promedio_afectados_mca: number | null;
    nodos_con_caida: number;
  };
  simulacion: {
    motor: string;
    modelo_demanda: string;
    duracion_h: number;
    pasos: number;
    /** Paso 0A de F27: el cierre solo simula presiones del primer día y reutiliza la base. */
    calidad_omitida?: string | null;
    duracion_modelo_h?: number | null;
    base_reutilizada?: boolean;
  };
  nodos: NodoCierre[];
  nodos_sin_ubicacion: number;
  usuarios_afectados: number | null;
  poblacion_afectada: number | null;
  nota_usuarios: string;
  duracion_s: number;
};

export type TuberiaCierre = {
  id: string;
  nodo_inicio_id: string;
  nodo_fin_id: string;
  diametro_mm: number | null;
  longitud_m: number | null;
  material: string | null;
};

type Tarea = {
  state: string;
  /** F24b: etapa y porcentaje que publica la tarea mientras corre. */
  progress?: number | null;
  mensaje?: string | null;
  estado_db: string | null;
  error: string | null;
  result: (ResultadoCierre | { estado: "error"; mensaje: string }) | null;
};

export type FaseCierre = "inactivo" | "encolando" | "simulando" | "listo" | "error";

const TERMINALES = new Set(["COMPLETED", "FAILED"]);

export type ColeccionTuberias = {
  type: "FeatureCollection";
  count: number;
  /** `geometry` es null en la lista del selector, que se pide sin geometría. */
  features: Array<{ type: "Feature"; geometry: GeoJSON.Geometry | null; properties: TuberiaCierre }>;
};

export function useShutdownAnalysis(pipeId: string | null, redId: number | null) {
  // /watermain exige una red concreta (paso 0 de F6): la página la toma de
  // useRedObligatoria (la misma que muestra la barra superior); sin red no se
  // pide nada.

  // 1. Todas las tuberías de la red, sin geometría (selector). El mapa las dibuja con
  //    teselas: /watermain ya no descarga la geometría de toda la red (F24b).
  const tuberiasQuery = useQuery({
    queryKey: ["cierre-tuberias", redId],
    queryFn: async () => {
      const { data } = await apiClient.get("/escenarios/cierre/tuberias", { params: { red_id: redId } });
      return data as ColeccionTuberias;
    },
    staleTime: 5 * 60_000,
    enabled: redId != null,
  });

  // 2. Encolar el análisis al elegir una tubería
  const [encolada, setEncolada] = useState<{ id: string; red: number; tuberia: string } | null>(null);
  const encolar = useMutation<string, unknown, { red: number; tuberia: string }>({
    mutationFn: async ({ red, tuberia }) => {
      const { data } = await apiClient.post("/escenarios/cierre", { red_id: red, tuberia_id: tuberia });
      if (!data?.task_id) throw new Error("El servidor no devolvió un identificador de tarea");
      return data.task_id as string;
    },
    onSuccess: (id, vars) => setEncolada({ id, ...vars }),
  });
  const { mutate } = encolar;

  useEffect(() => {
    if (pipeId && redId != null) mutate({ red: redId, tuberia: pipeId });
  }, [pipeId, redId, mutate]);

  // Solo vale la tarea de la tubería y la red que se ven ahora
  const vigente = (v?: { red: number; tuberia: string } | null) =>
    !!v && v.red === redId && v.tuberia === pipeId;
  const taskId = vigente(encolada) ? encolada!.id : null;

  // 3. Sondeo de la tarea (la base manda sobre Celery, F3). Paso 0 de F10a:
  // reintenta solo errores transitorios, se detiene ante un error y tiene plazo.
  const plazo = usePlazoEspera(taskId, PLAZOS_MS.cierre);
  const tarea = useQuery<Tarea>({
    queryKey: ["cierre-tarea", taskId],
    enabled: !!taskId,
    queryFn: async () => {
      const t = (await apiClient.get(`/tareas/${taskId}`)).data as Tarea;
      if (!TERMINALES.has(t.estado_db ?? "")) plazo.comprobar();
      return t;
    },
    retry: reintentarSiTransitorio,
    retryDelay: retrasoReintento,
    refetchInterval: (q) =>
      intervaloMientras(!(q.state.data && TERMINALES.has(q.state.data.estado_db ?? "")), q.state.status, 1000),
  });

  /** Reintentar tras un error: reenvía el encolado o vuelve a consultar la tarea. */
  const { refetch } = tarea;
  const reintentar = useCallback(() => {
    if (!pipeId || redId == null) return;
    if (!taskId || tarea.data?.estado_db === "FAILED") {
      mutate({ red: redId, tuberia: pipeId });
    } else {
      plazo.reiniciar();
      void refetch();
    }
  }, [pipeId, redId, taskId, tarea.data?.estado_db, mutate, plazo, refetch]);

  const resultado = useMemo<ResultadoCierre | null>(() => {
    const r = tarea.data?.result;
    if (tarea.data?.estado_db !== "COMPLETED" || !r || r.estado !== "completado") return null;
    return r as ResultadoCierre;
  }, [tarea.data]);

  let fase: FaseCierre = "inactivo";
  let error: string | null = null;
  if (pipeId) {
    if (encolar.isError && vigente(encolar.variables)) {
      fase = "error";
      error = describirErrorEspera(encolar.error);
    } else if (!taskId) {
      fase = "encolando";
    } else if (tarea.isError) {
      fase = "error";
      error = describirErrorEspera(tarea.error);
    } else if (tarea.data?.estado_db === "FAILED") {
      fase = "error";
      const r = tarea.data.result;
      error = (r && r.estado === "error" ? r.mensaje : null) ?? tarea.data.error ?? "El análisis terminó con error";
    } else if (resultado) {
      fase = "listo";
    } else {
      fase = "simulando";
    }
  }

  // 4. Geometría solo de lo que se dibuja: la tubería elegida y las que cierra el análisis
  const resultadoVigente = pipeId && resultado?.tuberia_id === pipeId ? resultado : null;
  const idsGeometria = useMemo(() => {
    if (!pipeId) return [];
    const ids = new Set([pipeId]);
    for (const e of resultadoVigente?.aislamiento.elementos_cerrados ?? []) if (e.tipo === "tuberia") ids.add(e.id);
    return [...ids].sort();
  }, [pipeId, resultadoVigente]);
  const geometriaQuery = useQuery({
    queryKey: ["cierre-geometria", redId, idsGeometria.join(",")],
    queryFn: async () => {
      const { data } = await apiClient.get("/escenarios/cierre/tuberias", {
        params: { red_id: redId, geometria: true, ids: idsGeometria.join(",") },
      });
      return data as ColeccionTuberias;
    },
    staleTime: 5 * 60_000,
    enabled: redId != null && idsGeometria.length > 0,
    // Mientras llega la del análisis, se sigue viendo la tubería elegida
    placeholderData: (previo) => previo,
  });

  const tuberias = useMemo<TuberiaCierre[]>(
    () => tuberiasQuery.data?.features.map((f) => f.properties) ?? [],
    [tuberiasQuery.data]
  );

  return {
    redId,
    fase,
    error,
    progreso: progresoDeTarea(tarea.data),
    reintentar,
    resultado: resultadoVigente,
    tuberias,
    /** Geometría de la tubería elegida y de las que cierra el análisis (no la de toda la red). */
    tuberiasGeoJSON: pipeId ? geometriaQuery.data ?? null : null,
    isLoading: tuberiasQuery.isLoading,
    loadError: tuberiasQuery.isError ? describeApiError(tuberiasQuery.error) : null,
  };
}
