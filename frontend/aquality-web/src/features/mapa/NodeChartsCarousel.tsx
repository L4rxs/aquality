// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useState, useEffect, useMemo } from "react";
import ReactECharts from "echarts-for-react";
import { ChevronLeft, ChevronRight, Activity, TrendingUp, AlertTriangle } from "lucide-react";
import { useForecast } from "@/hooks/useForecast";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useMunicipioActivoId, useSerieNodo } from "@/hooks/useNodosRed";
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
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  properties: Record<string, any>;
}

const TABS = [
  { id: "presion", label: "Presión 24 h (simulada)", icon: Activity, color: "#8FB8DE" },
  { id: "demanda", label: "Demanda (N-HiTS)", icon: TrendingUp, color: "#A8AFB7" },
  { id: "anomalias", label: "Alertas", icon: AlertTriangle, color: "#F2B233" },
];

export default function NodeChartsCarousel({ nodeId }: NodeChartsCarouselProps) {
  const [activeIndex, setActiveIndex] = useState(0);

  // Solo datos reales: serie simulada del nodo, predicción N-HiTS y alertas
  const municipioId = useMunicipioActivoId();
  const { data: serie = [], isLoading: isLoadingSerie, isError: serieError } = useSerieNodo(nodeId, municipioId, 24);
  const { data: forecast, isLoading: isLoadingForecast, isError: forecastError } = useForecast(nodeId);
  const { data: anomaliasData, isLoading: isLoadingAnomalias } = useAnomalias(municipioId);

  const anomaliasNodo = useMemo(() => {
    if (!anomaliasData) return [];
    return anomaliasData.filter((a) => a.nodo_id === nodeId);
  }, [anomaliasData, nodeId]);

  const handlePrev = () => setActiveIndex((prev) => (prev === 0 ? TABS.length - 1 : prev - 1));
  const handleNext = () => setActiveIndex((prev) => (prev === TABS.length - 1 ? 0 : prev + 1));

  const presionData = serie
    .filter((p) => p.presion_mca != null)
    .map((p) => [new Date(p.timestamp).getTime(), p.presion_mca as number]);
  const prediccionData = (forecast?.prediccion ?? []).map((p) => [
    new Date(p.timestamp).getTime(),
    p.demanda_pred_ls,
  ]);

  // Alerta → punto sobre la presión simulada de la hora más cercana
  const anomaliaPuntos = anomaliasNodo
    .map((a) => {
      const t = new Date(a.creada_en).getTime();
      let mejor: number[] | null = null;
      for (const p of presionData) {
        if (!mejor || Math.abs(p[0] - t) < Math.abs(mejor[0] - t)) mejor = p;
      }
      return mejor && Math.abs(mejor[0] - t) <= 3600000 ? [mejor[0], mejor[1]] : null;
    })
    .filter((p): p is number[] => p !== null);

  // Motivo por el que una pestaña no tiene datos (null = hay datos)
  const vacio = (() => {
    if (activeIndex === 0) {
      if (serieError) return "No se pudo cargar la serie de presión del nodo.";
      if (!isLoadingSerie && presionData.length === 0) return "Sin datos reales disponibles aún: no hay simulaciones guardadas para este nodo.";
    }
    if (activeIndex === 1) {
      if (forecastError) return "No se pudo consultar el pronóstico N-HiTS.";
      if (!isLoadingForecast && forecast && !forecast.modelo_entrenado) return "Sin datos reales disponibles aún: no hay un modelo N-HiTS entrenado.";
      if (!isLoadingForecast && prediccionData.length === 0) return "Sin predicción disponible para este nodo.";
    }
    if (activeIndex === 2) {
      if (!isLoadingAnomalias && anomaliasNodo.length === 0) return "Sin anomalías activas registradas para este nodo.";
    }
    return null;
  })();

  const getChartOptions = () => {
    const baseOptions = {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: "rgba(17, 24, 39, 0.9)",
        borderColor: "rgba(255, 255, 255, 0.1)",
        textStyle: { color: "#E8EAEC", fontSize: 12 },
      },
      grid: { top: 30, right: 10, bottom: 20, left: 35, containLabel: false },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: "rgba(255, 255, 255, 0.1)" } },
        axisLabel: { color: "#A8AFB7", fontSize: 12 },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        axisLine: { show: false },
        axisLabel: { color: "#A8AFB7", fontSize: 12 },
        splitLine: { lineStyle: { color: "rgba(255, 255, 255, 0.05)", type: "dashed" } },
      },
    };

    const lineaPresion = {
      name: "Presión simulada (mca)",
      type: "line",
      data: presionData,
      smooth: true,
      symbol: "none",
      lineStyle: { color: "#8FB8DE", width: 2 },
    };

    if (activeIndex === 0) return { ...baseOptions, series: [lineaPresion] };

    if (activeIndex === 1) {
      return {
        ...baseOptions,
        series: [
          {
            name: "Demanda pronosticada (L/s)",
            type: "bar",
            data: prediccionData,
            itemStyle: { color: "#A8AFB7", borderRadius: [2, 2, 0, 0] },
          },
        ],
      };
    }

    return {
      ...baseOptions,
      series: [
        { ...lineaPresion, lineStyle: { color: "rgba(245, 158, 11, 0.4)", width: 1, type: "dashed" } },
        {
          name: "Alerta registrada",
          type: "scatter",
          data: anomaliaPuntos,
          itemStyle: { color: "#FF4D4D" },
          symbolSize: 8,
          emphasis: { scale: true },
        },
      ],
    };
  };

  const isLoadingTab =
    activeIndex === 0 ? isLoadingSerie : activeIndex === 1 ? isLoadingForecast : isLoadingAnomalias;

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
                <Icon className="h-3.5 w-3.5" style={{ color: isActive ? tab.color : "currentColor" }} />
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
          {isLoadingTab ? "Sincronizando..." : vacio ? "Sin datos" : "Datos del servidor"}
        </span>
      </div>

      {/* Gráfica ECharts protegida por ErrorBoundary */}
      {vacio ? (
        <div className="w-full h-48 flex items-center justify-center rounded-lg border border-dashed border-fg/10 px-4 text-center">
          <span className="text-xs text-fg-muted">{vacio}</span>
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
