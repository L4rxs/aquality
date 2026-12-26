// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useState, useEffect, useMemo } from "react";
import { useThemeColors } from "@/lib/themeColors";
import ReactECharts from "echarts-for-react";
import { ChevronLeft, ChevronRight, Activity, TrendingUp, AlertTriangle } from "lucide-react";
import { useForecast } from "@/hooks/useForecast";
import { useAnomalies } from "@/hooks/useAnomalies";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNodeSeries } from "@/hooks/useNetworkNodes";
import { CHART_THEME } from "@/lib/echarts/theme";

// ─────────────────────────────────────────────────────────────────────────────
// Error Boundary Específico para ECharts (Degradación Elegante - Regla R25)
// ─────────────────────────────────────────────────────────────────────────────
class ChartErrorBoundary extends React.Component<{ children: React.ReactNode }, { hasError: boolean }> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    console.error("[AQUALITY] Fallo en renderizado de ECharts Canvas:", error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="w-full h-48 bg-status-alarm/10 border border-status-alarm/20 rounded-lg flex flex-col items-center justify-center text-status-alarm gap-2 p-4">
          <AlertTriangle className="h-6 w-6 opacity-80" />
          <span className="text-xs font-bold text-center">
            Error al renderizar gráfica
          </span>
          <span className="text-xs opacity-70 text-center">
            Fallo de contexto WebGL/Canvas detectado.
          </span>
        </div>
      );
    }
    return this.props.children;
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Props y Configuración
// ─────────────────────────────────────────────────────────────────────────────
interface NodeChartsCarouselProps {
  nodeId: string;
  properties: Record<string, unknown>;
}

const TABS = [
  { id: "presion", label: "Presión 24 h (simulada)", icon: Activity },
  { id: "demanda", label: "Demanda (N-HiTS)", icon: TrendingUp },
  { id: "anomalias", label: "Alertas", icon: AlertTriangle },
];

export default function NodeChartsCarousel({ nodeId }: NodeChartsCarouselProps) {
  const c = useThemeColors();
  const [activeIndex, setActiveIndex] = useState(0);

  // Solo datos reales: serie simulada del nodo, predicción N-HiTS y alertas
  const networkId = useActiveNetworkId();
  const { data: series = [], isLoading: isLoadingSeries, isError: seriesError } = useNodeSeries(nodeId, networkId, 24);
  const { data: forecast, isLoading: isLoadingForecast, isError: forecastError } = useForecast(nodeId);
  const { data: anomaliesData, isLoading: isLoadingAnomalies } = useAnomalies(networkId);

  const nodeAnomalies = useMemo(() => {
    if (!anomaliesData) return [];
    return anomaliesData.filter((a) => a.node_id === nodeId);
  }, [anomaliesData, nodeId]);

  const handlePrev = () => setActiveIndex((prev) => (prev === 0 ? TABS.length - 1 : prev - 1));
  const handleNext = () => setActiveIndex((prev) => (prev === TABS.length - 1 ? 0 : prev + 1));

  const pressureData = series
    .filter((p) => p.pressure_mwc != null)
    .map((p) => [new Date(p.timestamp).getTime(), p.pressure_mwc as number]);
  const forecastData = (forecast?.prediction ?? []).map((p) => [
    new Date(p.timestamp).getTime(),
    p.predicted_demand_ls,
  ]);

  // Alerta → punto sobre la presión simulada de la hora más cercana
  const anomalyPoints = nodeAnomalies
    .map((a) => {
      const t = new Date(a.created_at).getTime();
      let best: number[] | null = null;
      for (const p of pressureData) {
        if (!best || Math.abs(p[0] - t) < Math.abs(best[0] - t)) best = p;
      }
      return best && Math.abs(best[0] - t) <= 3600000 ? [best[0], best[1]] : null;
    })
    .filter((p): p is number[] => p !== null);

  // Motivo por el que una pestaña no tiene datos (null = hay datos)
  const empty = (() => {
    if (activeIndex === 0) {
      if (seriesError) return "No se pudo cargar la serie de presión del nodo.";
      if (!isLoadingSeries && pressureData.length === 0) return "Sin datos reales disponibles aún: no hay simulaciones guardadas para este nodo.";
    }
    if (activeIndex === 1) {
      if (forecastError) return "No se pudo consultar el pronóstico N-HiTS.";
      if (!isLoadingForecast && forecast && !forecast.model_trained) return "Sin datos reales disponibles aún: no hay un modelo N-HiTS entrenado.";
      if (!isLoadingForecast && forecastData.length === 0) return "Sin predicción disponible para este nodo.";
    }
    if (activeIndex === 2) {
      if (!isLoadingAnomalies && nodeAnomalies.length === 0) return "Sin anomalías activas registradas para este nodo.";
    }
    return null;
  })();

  const getChartOptions = () => {
    const baseOptions = {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: c.surfaceRaised,
        borderColor: c.line,
        textStyle: { color: c.fg, fontSize: 12 },
      },
      grid: { top: 30, right: 10, bottom: 20, left: 35, containLabel: false },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: c.line } },
        axisLabel: { color: c.fgMuted, fontSize: 12 },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        axisLine: { show: false },
        axisLabel: { color: c.fgMuted, fontSize: 12 },
        splitLine: { lineStyle: { color: c.line, type: "dashed" } },
      },
    };

    const pressureLine = {
      name: "Presión simulada (mca)",
      type: "line",
      data: pressureData,
      smooth: true,
      symbol: "none",
      lineStyle: { color: c.fg, width: 2 },
    };

    if (activeIndex === 0) return { ...baseOptions, series: [pressureLine] };

    if (activeIndex === 1) {
      return {
        ...baseOptions,
        series: [
          {
            name: "Demanda pronosticada (L/s)",
            type: "bar",
            data: forecastData,
            itemStyle: { color: c.fgMuted, borderRadius: [2, 2, 0, 0] },
          },
        ],
      };
    }

    return {
      ...baseOptions,
      series: [
        { ...pressureLine, lineStyle: { color: c.dataAlt, width: 1, type: "dashed" } },
        {
          name: "Alerta registrada",
          type: "scatter",
          data: anomalyPoints,
          itemStyle: { color: c.alarm },
          symbolSize: 8,
          emphasis: { scale: true },
        },
      ],
    };
  };

  const isLoadingTab =
    activeIndex === 0 ? isLoadingSeries : activeIndex === 1 ? isLoadingForecast : isLoadingAnomalies;

  return (
    <div className="flex flex-col gap-3 bg-surface-base/40 p-4 rounded-lg border border-fg/5 mt-1">
      {/* Controles de Carrusel */}
      <div className="flex items-center justify-between select-none">
        <button 
          onClick={handlePrev}
          className="p-1 hover:bg-fg/10 rounded-md transition-colors text-fg-muted hover:text-fg"
        >
          <ChevronLeft className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-1.5 flex-1 justify-center">
          {TABS.map((tab, idx) => {
            const Icon = tab.icon;
            const isActive = activeIndex === idx;
            return (
              <div 
                key={tab.id}
                onClick={() => setActiveIndex(idx)}
                className={`flex items-center gap-1.5 px-2 py-1 rounded cursor-pointer transition-all ${
                  isActive ? "bg-fg/10 text-fg" : "text-fg-subtle hover:text-fg-muted"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span className="text-xs font-bold hidden sm:block">
                  {tab.label}
                </span>
              </div>
            );
          })}
        </div>

        <button 
          onClick={handleNext}
          className="p-1 hover:bg-fg/10 rounded-md transition-colors text-fg-muted hover:text-fg"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>

      {/* Título y Estado */}
      <div className="flex justify-between items-end px-1">
        <span className="text-xs tabular-nums text-fg/80">
          {TABS[activeIndex].label}
        </span>
        <span className="text-xs tabular-nums text-fg-subtle">
          {isLoadingTab ? "Sincronizando..." : empty ? "Sin datos" : "Datos del servidor"}
        </span>
      </div>

      {/* Gráfica ECharts protegida por ErrorBoundary */}
      {empty ? (
        <div className="w-full h-48 flex items-center justify-center rounded-lg border border-dashed border-fg/10 px-4 text-center">
          <span className="text-xs text-fg-muted">{empty}</span>
        </div>
      ) : (
        <ChartErrorBoundary>
          <div className="w-full h-48">
            <ReactECharts theme={CHART_THEME}
              option={getChartOptions()}
              style={{ height: "100%", width: "100%" }}
              opts={{ renderer: "canvas" }} // Regla R5
              notMerge={true}
              lazyUpdate={true}
            />
          </div>
        </ChartErrorBoundary>
      )}

      {/* Indicadores de Puntos (Dots) */}
      <div className="flex justify-center gap-1.5 mt-1">
        {TABS.map((_, idx) => (
          <div 
            key={idx} 
            className={`h-1.5 rounded-full transition-all ${
              activeIndex === idx ? "w-4 bg-fg/60" : "w-1.5 bg-fg/20"
            }`}
          />
        ))}
      </div>
    </div>
  );
}
