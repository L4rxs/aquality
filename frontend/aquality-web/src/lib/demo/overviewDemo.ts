// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// SIMULATED data of the overview, networks, timeline and forecast for the demo mode. The figures
// are consistent with the existing contingency mocks (balance: ~147 L/s of inflow, non-revenue
// water ~31 %) and with the synthetic network of the map.
import type { OverviewData } from "@/hooks/useOverviewDashboard";
import type { TimelineEvent } from "@/hooks/useTimeline";
import type { ForecastResponse } from "@/hooks/useForecast";
import type { AvailableNetwork } from "@/hooks/useNetworks";
import { DEMO_NETWORKS, getDemoNetwork } from "./networkDemo";

const minutesAgo = (min: number) => new Date(Date.now() - min * 60000).toISOString();

// Smooth variation per network so changing the network changes the figures
const factor = (id: number) => 1 - (id - 1) * 0.17;

export function getDemoNetworks(): AvailableNetwork[] {
  return DEMO_NETWORKS.map((r) => {
    const { stats } = getDemoNetwork(r.id);
    return {
      id: r.id,
      code: r.code,
      name: r.name,
      is_active: true,
      total_nodes: stats.nodes,
      total_pipes: stats.pipes,
      bbox: stats.bbox,
      center: r.center,
    };
  });
}

export function getDemoOverview(networkId: number | null): OverviewData {
  const id = networkId || 1;
  const { stats } = getDemoNetwork(id);
  const f = factor(id);
  const nrwPct = Number((30.96 + (id - 1) * 1.9).toFixed(2));

  return {
    no_data: false,
    nrw_pct: nrwPct,
    // Demo mode simulates the API's seeded IANC_TECNICO_CRITICO rule (not a hardcoded UI limit).
    nrw_limit_pct: 30,
    nrw_delta: -1.4,
    current_demand_lps: Number((147.39 * f).toFixed(1)),
    demand_trend: "up",
    ai_mape: 6.8,

    epanet_model: {
      nodes: stats.nodes,
      pipes: stats.pipes,
      tanks: stats.tanks,
      pumps: stats.pumps,
      mean_pressure_mwc: stats.averagePressure,
      pressure_range: { min: stats.minPressure, max: stats.maxPressure },
      version: "EPANET 2.2 · modelo demo",
      is_calibrated: true,
      last_inp_load: minutesAgo(60 * 26),
    },

    ai: {
      forecast_model: "mstl",
      forecast_error_pct: 6.8,
      last_forecast: minutesAgo(18),
      ai_without_data: false,
      stumpy_anomalies_7d: 7,
      stumpy_breakdown: { critical: 2, warning: 3, info: 2 },
    },

    balance: {
      nrw_pct: nrwPct,
      real_losses_pct: Number((nrwPct * 0.64).toFixed(1)),
      apparent_losses_pct: Number((nrwPct * 0.36).toFixed(1)),
      authorized_consumption_pct: Number((100 - nrwPct).toFixed(1)),
      min_night_flow_l_conn_day: 118,
      simulated_min_demand_lps: 118,
      history_7d: [33.4, 32.9, 32.6, 32.1, 31.8, 31.2, nrwPct],
      recommendations: [
        "Indicador técnico del modelo (simulado): revisar sector Norte en demostración.",
        "Demanda mínima simulada elevada en demostración: revisar horarios entre 1:00 y 4:00 a. m.",
        "Programar verificación de micromedición en el Sector Oriente.",
      ],
    },

    alerts: {
      active: 3,
      new_24h: 2,
      recent: [
        { id: 9001, type: "presion", severity: "critical", description: "Caída de presión sostenida en Sector Norte" },
        { id: 9002, type: "caudal", severity: "critical", description: "Caudal nocturno anómalo — posible fuga" },
        { id: 9003, type: "presion", severity: "warning", description: "Presión por debajo de 15 mca en extremo de red" },
      ],
    },
  };
}

export function getDemoTimeline(): TimelineEvent[] {
  return [
    { id: "demo-1", type: "forecast", message: "Pronóstico de demanda a 24 h actualizado", timestamp: minutesAgo(18), metadata: "Error 6.8 % (demo)" },
    { id: "demo-2", type: "stumpy", message: "Anomalía crítica detectada en Sector Norte", timestamp: minutesAgo(47), metadata: "Caída de presión" },
    { id: "demo-3", type: "simulacion", message: "Simulación EPANET completada: cierre de válvula", timestamp: minutesAgo(95), metadata: "214 usuarios afectados" },
    { id: "demo-4", type: "balance", message: "Balance hídrico diario calculado", timestamp: minutesAgo(180), metadata: "IANC 30.96 %" },
    { id: "demo-5", type: "stumpy", message: "Patrón de consumo nocturno inusual", timestamp: minutesAgo(320), metadata: "Sector Oriente" },
    { id: "demo-6", type: "forecast", message: "Pronóstico de demanda generado", timestamp: minutesAgo(60 * 22), metadata: "Para 4 sensores (demo)" },
    { id: "demo-7", type: "simulacion", message: "Escenario de ampliación de red evaluado", timestamp: minutesAgo(60 * 27), metadata: "Presión mínima 14.2 mca" },
  ];
}

// Typical daily demand curve: peaks in the morning and at dusk
function curve(hour: number) {
  const peak = (h: number, center: number, width: number) => Math.exp(-((h - center) ** 2) / (2 * width ** 2));
  return 0.55 + 0.75 * peak(hour, 7, 2) + 0.35 * peak(hour, 12.5, 1.8) + 0.6 * peak(hour, 19, 2.2);
}

export function getDemoForecast(nodeId: string): ForecastResponse {
  // Stable scale per node (simple hash of the id)
  let h = 0;
  for (const ch of nodeId) h = (h * 31 + ch.charCodeAt(0)) % 9973;
  const base = 2.2 + (h % 40) / 10;
  const noise = (i: number) => Math.sin(i * 12.9898 + h) * 0.5;

  const now = new Date();
  now.setMinutes(0, 0, 0);
  const point = (offsetH: number) => new Date(now.getTime() + offsetH * 3600000);

  const history = Array.from({ length: 48 }, (_, i) => {
    const t = point(i - 47);
    return {
      timestamp: t.toISOString(),
      demand_ls: Number((base * curve(t.getHours()) * (1 + noise(i) * 0.12)).toFixed(3)),
    };
  });

  const prediction = Array.from({ length: 24 }, (_, i) => {
    const t = point(i + 1);
    const y = base * curve(t.getHours());
    const band = y * (0.06 + i * 0.004);
    return {
      timestamp: t.toISOString(),
      predicted_demand_ls: Number(y.toFixed(3)),
      interval_lower: Number((y - band).toFixed(3)),
      interval_upper: Number((y + band).toFixed(3)),
    };
  });

  return {
    node_id: nodeId,
    history,
    prediction,
    model_trained: true,
    analytics_enabled: true,
    trained_at: null,
    modelVersion: "Estacional diario y semanal (demo)",
    baselineModel: "Repetir la semana anterior",
    validation_mae: Number((base * 0.05).toFixed(3)),
    baseline_mae: Number((base * 0.08).toFixed(3)),
    validation_wape_pct: 6.8,
    validation_smape_pct: 7.1,
    validation_mase: 0.63,
    validation_windows: 7,
    beats_baseline: true,
    validation_rmse: Number((base * 0.07).toFixed(3)),
    interval_coverage: 0.93,
    without_telemetry: false,
    message: null,
  };
}
