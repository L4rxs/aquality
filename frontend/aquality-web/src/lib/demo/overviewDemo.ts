// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Datos SIMULADOS del Overview, redes, timeline y pronóstico para el modo demo.
// Las cifras son coherentes con los mocks de contingencia existentes
// (Balance: ~147 L/s de entrada, IANC ~31 %) y con la red sintética del mapa.
import type { OverviewData } from "@/hooks/useOverviewDashboard";
import type { TimelineEvent } from "@/hooks/useTimeline";
import type { ForecastResponse } from "@/hooks/useForecast";
import type { RedDisponible } from "@/hooks/useRedes";
import { DEMO_REDES, getDemoNetwork } from "./networkDemo";

const haceMin = (min: number) => new Date(Date.now() - min * 60000).toISOString();

// Variación suave por municipio para que cambiar de red cambie las cifras
const factor = (id: number) => 1 - (id - 1) * 0.17;

export function getDemoRedes(): RedDisponible[] {
  return DEMO_REDES.map((r) => {
    const { stats } = getDemoNetwork(r.id);
    return {
      id: r.id,
      codigo: r.codigo,
      nombre: r.nombre,
      activo: true,
      total_nodos: stats.nodos,
      total_tuberias: stats.tuberias,
      bbox: stats.bbox,
      centro: r.centro,
    };
  });
}

export function getDemoOverview(municipioId: number | null): OverviewData {
  const id = municipioId || 1;
  const { stats } = getDemoNetwork(id);
  const f = factor(id);
  const ianc = Number((30.96 + (id - 1) * 1.9).toFixed(2));

  return {
    sin_datos: false,
    ianc_pct: ianc,
    ianc_delta: -1.4,
    demanda_actual_lps: Number((147.39 * f).toFixed(1)),
    demanda_tendencia: "up",
    ia_precision_mape: 6.8,

    modelo_epanet: {
      nodos: stats.nodos,
      tuberias: stats.tuberias,
      tanques: stats.tanques,
      bombas: stats.bombas,
      presion_media_mca: stats.presionMedia,
      rango_presion: { min: stats.presionMin, max: stats.presionMax },
      version: "EPANET 2.2 · modelo demo",
      calibrado: true,
      ultima_carga_inp: haceMin(60 * 26),
    },

    ia: {
      nhits_version: "N-HiTS v2.1 (demo)",
      nhits_mape_7d: 6.8,
      ultima_prediccion: haceMin(18),
      ia_sin_datos: false,
      stumpy_anomalias_7d: 7,
      stumpy_breakdown: { critical: 2, warning: 3, info: 2 },
    },

    balance: {
      ianc_pct: ianc,
      perdidas_reales_pct: Number((ianc * 0.64).toFixed(1)),
      perdidas_aparentes_pct: Number((ianc * 0.36).toFixed(1)),
      consumo_autorizado_pct: Number((100 - ianc).toFixed(1)),
      cmn_l_con_dia: 118,
      historial_7d: [33.4, 32.9, 32.6, 32.1, 31.8, 31.2, ianc],
      recomendaciones: [
        "Sector Norte supera el 40 % de IANC: priorizar búsqueda activa de fugas.",
        "Caudal mínimo nocturno elevado: revisar presiones entre 1:00 y 4:00 a. m.",
        "Programar verificación de micromedición en el Sector Oriente.",
      ],
    },

    alertas: {
      activas: 3,
      nuevas_24h: 2,
      recientes: [
        { id: 9001, tipo: "presion", severidad: "critical", descripcion: "Caída de presión sostenida en Sector Norte" },
        { id: 9002, tipo: "caudal", severidad: "critical", descripcion: "Caudal nocturno anómalo — posible fuga" },
        { id: 9003, tipo: "presion", severidad: "warning", descripcion: "Presión por debajo de 15 mca en extremo de red" },
      ],
    },
  };
}

export function getDemoTimeline(): TimelineEvent[] {
  return [
    { id: "demo-1", tipo: "nhits", mensaje: "Pronóstico de demanda a 24 h actualizado", timestamp: haceMin(18), metadata: "MAPE 6.8 %" },
    { id: "demo-2", tipo: "stumpy", mensaje: "Anomalía crítica detectada en Sector Norte", timestamp: haceMin(47), metadata: "Caída de presión" },
    { id: "demo-3", tipo: "simulacion", mensaje: "Simulación EPANET completada: cierre de válvula", timestamp: haceMin(95), metadata: "214 usuarios afectados" },
    { id: "demo-4", tipo: "balance", mensaje: "Balance hídrico diario calculado", timestamp: haceMin(180), metadata: "IANC 30.96 %" },
    { id: "demo-5", tipo: "stumpy", mensaje: "Patrón de consumo nocturno inusual", timestamp: haceMin(320), metadata: "Sector Oriente" },
    { id: "demo-6", tipo: "nhits", mensaje: "Reentrenamiento semanal del modelo finalizado", timestamp: haceMin(60 * 22), metadata: "N-HiTS v2.1" },
    { id: "demo-7", tipo: "simulacion", mensaje: "Escenario de ampliación de red evaluado", timestamp: haceMin(60 * 27), metadata: "Presión mínima 14.2 mca" },
  ];
}

// Curva de demanda diurna típica: picos a la mañana y al anochecer
function curva(hora: number) {
  const pico = (h: number, centro: number, ancho: number) => Math.exp(-((h - centro) ** 2) / (2 * ancho ** 2));
  return 0.55 + 0.75 * pico(hora, 7, 2) + 0.35 * pico(hora, 12.5, 1.8) + 0.6 * pico(hora, 19, 2.2);
}

export function getDemoForecast(nodoId: string): ForecastResponse {
  // Escala estable por nodo (hash simple del id)
  let h = 0;
  for (const ch of nodoId) h = (h * 31 + ch.charCodeAt(0)) % 9973;
  const base = 2.2 + (h % 40) / 10;
  const ruido = (i: number) => Math.sin(i * 12.9898 + h) * 0.5;

  const ahora = new Date();
  ahora.setMinutes(0, 0, 0);
  const punto = (offsetH: number) => new Date(ahora.getTime() + offsetH * 3600000);

  const historico = Array.from({ length: 48 }, (_, i) => {
    const t = punto(i - 47);
    return {
      timestamp: t.toISOString(),
      demanda_ls: Number((base * curva(t.getHours()) * (1 + ruido(i) * 0.12)).toFixed(3)),
    };
  });

  const prediccion = Array.from({ length: 24 }, (_, i) => {
    const t = punto(i + 1);
    const y = base * curva(t.getHours());
    const banda = y * (0.06 + i * 0.004);
    return {
      timestamp: t.toISOString(),
      demanda_pred_ls: Number(y.toFixed(3)),
      lower_ic: Number((y - banda).toFixed(3)),
      upper_ic: Number((y + banda).toFixed(3)),
    };
  });

  return {
    nodo_id: nodoId,
    historico,
    prediccion,
    modelo_entrenado: true,
    fecha_entrenamiento: null,
    modelo_version: "N-HiTS v2.1 (demo)",
    mae_validacion: Number((base * 0.05).toFixed(3)),
    rmse_validacion: Number((base * 0.07).toFixed(3)),
    cobertura_ic: 0.93,
    sin_telemetria: false,
    mensaje: null,
  };
}
