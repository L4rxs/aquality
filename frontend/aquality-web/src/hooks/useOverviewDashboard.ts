// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoOverview } from "@/lib/demo/overviewDemo";

export type OverviewData = {
  // Pulso del gemelo
  no_data?: boolean;
  /** S0: en los indicadores, null = sin datos (nunca 0) */
  nrw_pct: number | null;
  nrw_delta: number | null;
  current_demand_lps: number | null;
  demand_trend: 'up' | 'down' | 'stable' | null;
  /** null = sin pronósticos evaluados (nunca 0) */
  ai_mape: number | null;

  // Modelo EPANET
  epanet_model: {
    nodes: number;
    pipes: number;
    tanks: number;
    pumps: number;
    mean_pressure_mwc: number | null;
    pressure_range: { min: number | null; max: number | null };
    version: string;
    is_calibrated: boolean;
    last_inp_load: string | null;
  };

  // Motor IA
  ai: {
    nhits_version: string | null;
    nhits_mape_7d: number | null;
    last_forecast: string | null;
    ai_without_data?: boolean;
    /** F5: la IA solo corre sobre telemetría real */
    detection_available?: boolean;
    forecast_available?: boolean;
    no_sensors_message?: string | null;
    /** F24c (D-M2-11): sensores con lecturas en 7 días y si son solo de prueba (sembradas) */
    telemetry_sensors?: number;
    telemetry_only_test?: boolean;
    telemetry_with_test?: boolean;
    pressure_hours?: number;
    detection_required_hours?: number;
    /** null = sin telemetría (no "0 anomalías") */
    stumpy_anomalies_7d: number | null;
    stumpy_breakdown: { critical: number; warning: number; info: number } | null;
  };

  // Balance Detallado
  balance: {
    nrw_pct: number | null;
    real_losses_pct: number | null;
    apparent_losses_pct: number | null;
    authorized_consumption_pct: number | null;
    min_night_flow_l_conn_day: number | null;
    history_7d: number[];
    recommendations: string[];
  };
  
  // Alertas
  alerts: {
    active: number;
    new_24h: number;
    recent: Array<{ id: number; type: string; severity: string; description: string }>;
  };
};

// Estado vacío (sin_datos): conteos en cero e indicadores nulos, nunca datos inventados. Usado solo para completar campos ausentes del backend
const defaultMockData: OverviewData = {
  no_data: true,
  nrw_pct: null,
  nrw_delta: null,
  current_demand_lps: null,
  demand_trend: null,
  ai_mape: null,

  epanet_model: {
    nodes: 0,
    pipes: 0,
    tanks: 0,
    pumps: 0,
    mean_pressure_mwc: null,
    pressure_range: { min: null, max: null },
    version: "Sin datos",
    is_calibrated: false,
    last_inp_load: null,
  },

  ai: {
    nhits_version: null,
    nhits_mape_7d: null,
    last_forecast: null,
    ai_without_data: true,
    detection_available: false,
    forecast_available: false,
    no_sensors_message: null,
    stumpy_anomalies_7d: null,
    stumpy_breakdown: null,
  },

  balance: {
    nrw_pct: null,
    real_losses_pct: null,
    apparent_losses_pct: null,
    authorized_consumption_pct: null,
    min_night_flow_l_conn_day: null,
    history_7d: [],
    recommendations: ["Sin datos suficientes en base de datos para generar recomendaciones."],
  },

  alerts: {
    active: 0,
    new_24h: 0,
    recent: [],
  },
};

export function useOverviewDashboard(networkId: number | null) {
  return useQuery<OverviewData>({
    queryKey: ["overview-dashboard", networkId],
    enabled: DEMO_MODE || networkId != null,
    queryFn: async () => {
      // Modo demo: datos simulados, sin llamar al backend
      if (DEMO_MODE) return getDemoOverview(networkId);

      // Si la API falla, la consulta queda en error y el dashboard muestra
      // "No se pudo cargar el estado de la red" (antes devolvía ceros como si
      // la red estuviera vacía, ocultando la caída del backend).
      const { data } = await apiClient.get<OverviewData>("/overview/dashboard", {
        params: { network_id: networkId }
      });

      // Compatibilidad de esquema: campos ausentes quedan en su estado vacío
      return {
        ...defaultMockData,
        ...data,
        epanet_model: { ...defaultMockData.epanet_model, ...(data.epanet_model || {}) },
        ai: { ...defaultMockData.ai, ...(data.ai || {}) },
        balance: { ...defaultMockData.balance, ...(data.balance || {}) },
        alerts: { ...defaultMockData.alerts, ...(data.alerts || {}) },
      };
    },
    staleTime: 60000,
    refetchInterval: 120000, // 2 mins
  });
}

/** Series horarias de la última simulación (GET /overview/series). Es el modelo, no una medición. */
export type SimulationSeries = {
  origin: "simulacion";
  no_data: boolean;
  hours: string[];
  demand_lps: (number | null)[];
  min_pressure_mwc: (number | null)[];
  mean_pressure_mwc: (number | null)[];
};

export function useSimulationSeries(networkId: number | null) {
  return useQuery<SimulationSeries>({
    queryKey: ["overview-series", networkId],
    enabled: !DEMO_MODE && networkId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<SimulationSeries>("/overview/series", { params: { network_id: networkId } });
      return data;
    },
    staleTime: 60000,
    refetchInterval: 300000,
  });
}
