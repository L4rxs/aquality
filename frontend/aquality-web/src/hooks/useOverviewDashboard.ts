// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoOverview } from "@/lib/demo/overviewDemo";

export type OverviewData = {
  // Pulso del gemelo
  sin_datos?: boolean;
  /** S0: en los indicadores, null = sin datos (nunca 0) */
  ianc_pct: number | null;
  ianc_delta: number | null;
  demanda_actual_lps: number | null;
  demanda_tendencia: 'up' | 'down' | 'stable' | null;
  /** null = sin pronósticos evaluados (nunca 0) */
  ia_precision_mape: number | null;

  // Modelo EPANET
  modelo_epanet: {
    nodos: number;
    tuberias: number;
    tanques: number;
    bombas: number;
    presion_media_mca: number | null;
    rango_presion: { min: number | null; max: number | null };
    version: string;
    calibrado: boolean;
    ultima_carga_inp: string | null;
  };

  // Motor IA
  ia: {
    nhits_version: string | null;
    nhits_mape_7d: number | null;
    ultima_prediccion: string | null;
    ia_sin_datos?: boolean;
    /** F5: la IA solo corre sobre telemetría real */
    deteccion_disponible?: boolean;
    pronostico_disponible?: boolean;
    mensaje_sin_sensores?: string | null;
    /** F24c (D-M2-11): sensores con lecturas en 7 días y si son solo de prueba (sembradas) */
    telemetria_sensores?: number;
    telemetria_solo_prueba?: boolean;
    telemetria_con_prueba?: boolean;
    horas_presion?: number;
    horas_requeridas_deteccion?: number;
    /** null = sin telemetría (no "0 anomalías") */
    stumpy_anomalias_7d: number | null;
    stumpy_breakdown: { critical: number; warning: number; info: number } | null;
  };

  // Balance Detallado
  balance: {
    ianc_pct: number | null;
    perdidas_reales_pct: number | null;
    perdidas_aparentes_pct: number | null;
    consumo_autorizado_pct: number | null;
    cmn_l_con_dia: number | null;
    historial_7d: number[];
    recomendaciones: string[];
  };
  
  // Alertas
  alertas: {
    activas: number;
    nuevas_24h: number;
    recientes: Array<{ id: number; tipo: string; severidad: string; descripcion: string }>;
  };
};

// Estado vacío (sin_datos): conteos en cero e indicadores nulos, nunca datos inventados. Usado solo para completar campos ausentes del backend
const defaultMockData: OverviewData = {
  sin_datos: true,
  ianc_pct: null,
  ianc_delta: null,
  demanda_actual_lps: null,
  demanda_tendencia: null,
  ia_precision_mape: null,

  modelo_epanet: {
    nodos: 0,
    tuberias: 0,
    tanques: 0,
    bombas: 0,
    presion_media_mca: null,
    rango_presion: { min: null, max: null },
    version: "Sin datos",
    calibrado: false,
    ultima_carga_inp: null,
  },

  ia: {
    nhits_version: null,
    nhits_mape_7d: null,
    ultima_prediccion: null,
    ia_sin_datos: true,
    deteccion_disponible: false,
    pronostico_disponible: false,
    mensaje_sin_sensores: null,
    stumpy_anomalias_7d: null,
    stumpy_breakdown: null,
  },

  balance: {
    ianc_pct: null,
    perdidas_reales_pct: null,
    perdidas_aparentes_pct: null,
    consumo_autorizado_pct: null,
    cmn_l_con_dia: null,
    historial_7d: [],
    recomendaciones: ["Sin datos suficientes en base de datos para generar recomendaciones."],
  },

  alertas: {
    activas: 0,
    nuevas_24h: 0,
    recientes: [],
  },
};

export function useOverviewDashboard(redId: number | null) {
  return useQuery<OverviewData>({
    queryKey: ["overview-dashboard", redId],
    enabled: DEMO_MODE || redId != null,
    queryFn: async () => {
      // Modo demo: datos simulados, sin llamar al backend
      if (DEMO_MODE) return getDemoOverview(redId);

      // Si la API falla, la consulta queda en error y el dashboard muestra
      // "No se pudo cargar el estado de la red" (antes devolvía ceros como si
      // la red estuviera vacía, ocultando la caída del backend).
      const { data } = await apiClient.get<OverviewData>("/overview/dashboard", {
        params: { red_id: redId }
      });

      // Compatibilidad de esquema: campos ausentes quedan en su estado vacío
      return {
        ...defaultMockData,
        ...data,
        modelo_epanet: { ...defaultMockData.modelo_epanet, ...(data.modelo_epanet || {}) },
        ia: { ...defaultMockData.ia, ...(data.ia || {}) },
        balance: { ...defaultMockData.balance, ...(data.balance || {}) },
        alertas: { ...defaultMockData.alertas, ...(data.alertas || {}) },
      };
    },
    staleTime: 60000,
    refetchInterval: 120000, // 2 mins
  });
}

/** Series horarias de la última simulación (GET /overview/series). Es el modelo, no una medición. */
export type SeriesSimulacion = {
  origen: "simulacion";
  sin_datos: boolean;
  horas: string[];
  demanda_lps: (number | null)[];
  presion_min_mca: (number | null)[];
  presion_media_mca: (number | null)[];
};

export function useSeriesSimulacion(redId: number | null) {
  return useQuery<SeriesSimulacion>({
    queryKey: ["overview-series", redId],
    enabled: !DEMO_MODE && redId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<SeriesSimulacion>("/overview/series", { params: { red_id: redId } });
      return data;
    },
    staleTime: 60000,
    refetchInterval: 300000,
  });
}
