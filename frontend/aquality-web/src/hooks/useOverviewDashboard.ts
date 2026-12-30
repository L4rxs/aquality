// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoOverview } from "@/lib/demo/overviewDemo";

export type OverviewData = {
  // Pulse of the twin
  no_data?: boolean;
  /** S0: in the indicators, null = no data (never 0) */
  nrw_pct: number | null;
  nrw_limit_pct: number | null;
  nrw_delta: number | null;
  current_demand_lps: number | null;
  demand_trend: 'up' | 'down' | 'stable' | null;
  /** null = no evaluated forecasts (never 0) */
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

  // AI engine
  ai: {
    /** Model of the current forecasts (E1a); null if there is none or the sensors use different ones */
    forecast_model: string | null;
    /** Mean WAPE of the validation of the current forecasts, in % */
    forecast_error_pct: number | null;
    last_forecast: string | null;
    ai_without_data?: boolean;
    /** F5: the AI only runs over real telemetry */
    detection_available?: boolean;
    forecast_available?: boolean;
    no_sensors_message?: string | null;
    /** F24c (D-M2-11): sensors with readings in 7 days and whether they are only test ones (seeded) */
    telemetry_sensors?: number;
    telemetry_only_test?: boolean;
    telemetry_with_test?: boolean;
    pressure_hours?: number;
    detection_required_hours?: number;
    /** null = no telemetry (not "0 anomalías") */
    stumpy_anomalies_7d: number | null;
    stumpy_breakdown: { critical: number; warning: number; info: number } | null;
  };

  // Detailed balance
  balance: {
    nrw_pct: number | null;
    real_losses_pct: number | null;
    apparent_losses_pct: number | null;
    authorized_consumption_pct: number | null;
    min_night_flow_l_conn_day: number | null;
    simulated_min_demand_lps?: number | null;
    history_7d: number[];
    recommendations: string[];
  };
  
  // Alerts
  alerts: {
    active: number;
    new_24h: number;
    recent: Array<{ id: number; type: string; severity: string; description: string }>;
  };
};

// Empty state (no_data): counts at zero and null indicators, never invented data. Used only to
// complete fields missing from the backend
const defaultMockData: OverviewData = {
  no_data: true,
  nrw_pct: null,
  nrw_limit_pct: null,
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
    forecast_model: null,
    forecast_error_pct: null,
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
    simulated_min_demand_lps: null,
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
      // Demo mode: simulated data, without calling the backend
      if (DEMO_MODE) return getDemoOverview(networkId);

      // If the API fails, the query stays in error and the dashboard shows "No se pudo cargar el
      // estado de la red" (it used to return zeros as if the network were empty, hiding that the
      // backend was down).
      const { data } = await apiClient.get<OverviewData>("/overview/dashboard", {
        params: { network_id: networkId }
      });

      // Schema compatibility: missing fields stay in their empty state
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

/** Hourly series of the last simulation (GET /overview/series). It is the model, not a measurement. */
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
