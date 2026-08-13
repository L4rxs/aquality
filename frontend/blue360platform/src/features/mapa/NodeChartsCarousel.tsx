"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useState, useEffect, useMemo } from "react";
import ReactECharts from "echarts-for-react";
import { ChevronLeft, ChevronRight, Activity, TrendingUp, AlertTriangle } from "lucide-react";
import { useForecast } from "@/hooks/useForecast";
import { useAnomalias } from "@/hooks/useAnomalias";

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
    console.error("[BLUE360] Fallo en renderizado de ECharts Canvas:", error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="w-full h-48 bg-[#EF4444]/10 border border-[#EF4444]/20 rounded-xl flex flex-col items-center justify-center text-[#EF4444] gap-2 p-4">
          <AlertTriangle className="h-6 w-6 opacity-80" />
          <span className="text-[10px] uppercase font-bold tracking-wider text-center">
            Error al renderizar gráfica
          </span>
          <span className="text-[9px] opacity-70 text-center">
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
  { id: "presion", label: "Presión 24h", icon: Activity, color: "#06B6D4" },
  { id: "demanda", label: "Demanda (N-HiTS)", icon: TrendingUp, color: "#10B981" },
  { id: "anomalias", label: "Anomalías", icon: AlertTriangle, color: "#F59E0B" },
];

export default function NodeChartsCarousel({ nodeId, properties }: NodeChartsCarouselProps) {
  const [activeIndex, setActiveIndex] = useState(0);

  // Datos reales de hooks con staleTime configurado internamente
  const { data: forecast, isLoading: isLoadingForecast } = useForecast(nodeId);
  const { data: anomaliasData, isLoading: isLoadingAnomalias } = useAnomalias(1);

  // Filtrar o simular datos específicos para este nodo si no hay coincidencia exacta
  const anomaliasNodo = useMemo(() => {
    if (!anomaliasData) return [];
    return anomaliasData.filter((a) => a.nodo_id === nodeId);
  }, [anomaliasData, nodeId]);

  const handlePrev = () => setActiveIndex((prev) => (prev === 0 ? TABS.length - 1 : prev - 1));
  const handleNext = () => setActiveIndex((prev) => (prev === TABS.length - 1 ? 0 : prev + 1));

  // ─────────────────────────────────────────────────────────────────────────────
  // Opciones ECharts (Generación Dinámica)
  // ─────────────────────────────────────────────────────────────────────────────
  
  const getChartOptions = () => {
    const baseOptions = {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: "rgba(17, 24, 39, 0.9)",
        borderColor: "rgba(255, 255, 255, 0.1)",
        textStyle: { color: "#F9FAFB", fontSize: 10, fontFamily: "monospace" },
      },
      grid: { top: 30, right: 10, bottom: 20, left: 35, containLabel: false },
      xAxis: {
        type: "category",
        axisLine: { lineStyle: { color: "rgba(255, 255, 255, 0.1)" } },
        axisLabel: { color: "#9CA3AF", fontSize: 9 },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        axisLine: { show: false },
        axisLabel: { color: "#9CA3AF", fontSize: 9 },
        splitLine: { lineStyle: { color: "rgba(255, 255, 255, 0.05)", type: "dashed" } },
      },
    };

    const presionActual = Number(properties.presion_actual ?? 12.4);
    const timeAxis = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}:00`);

    if (activeIndex === 0) {
      // 1. Gráfica de Presión (Simulada alrededor de la presión actual)
      const dataPresion = timeAxis.map(() => 
        Math.max(0, presionActual + (Math.random() * 4 - 2))
      );
      return {
        ...baseOptions,
        xAxis: { ...baseOptions.xAxis, data: timeAxis },
        series: [
          {
            name: "Presión (mca)",
            type: "line",
            data: dataPresion,
            smooth: true,
            symbol: "none",
            lineStyle: { color: "#06B6D4", width: 2 },
            areaStyle: {
              color: {
                type: "linear",
                x: 0, y: 0, x2: 0, y2: 1,
                colorStops: [
                  { offset: 0, color: "rgba(6, 182, 212, 0.3)" },
                  { offset: 1, color: "rgba(6, 182, 212, 0.01)" },
                ],
              },
            },
          },
        ],
      };
    }

    if (activeIndex === 1) {
      // 2. Gráfica de Demanda (N-HiTS)
      const forecastSeries = forecast?.prediccion || [];
      const dataDemanda = forecastSeries.length > 0 
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        ? forecastSeries.map((d: any) => d.demanda_pred_ls) 
        : timeAxis.map(() => Math.random() * 5);
      
      return {
        ...baseOptions,
        xAxis: { ...baseOptions.xAxis, data: timeAxis },
        series: [
          {
            name: "Demanda (L/s)",
            type: "bar",
            data: dataDemanda,
            itemStyle: {
              color: {
                type: "linear",
                x: 0, y: 0, x2: 0, y2: 1,
                colorStops: [
                  { offset: 0, color: "#10B981" },
                  { offset: 1, color: "rgba(16, 185, 129, 0.2)" },
                ],
              },
              borderRadius: [2, 2, 0, 0],
            },
          },
        ],
      };
    }

    if (activeIndex === 2) {
      // 3. Gráfica de Anomalías (STUMPY)
      const dataBase = timeAxis.map(() => 10 + Math.random() * 5);
      const scatterData = anomaliasNodo.length > 0 
        // eslint-disable-next-line @typescript-eslint/no-unused-vars
        ? anomaliasNodo.map(a => [Math.floor(Math.random() * 24), 10 + Math.random() * 5])
        : [[12, 14.5], [18, 11.2]]; // Puntos mock
        
      return {
        ...baseOptions,
        xAxis: { ...baseOptions.xAxis, data: timeAxis },
        series: [
          {
            name: "Línea Base",
            type: "line",
            data: dataBase,
            smooth: true,
            lineStyle: { color: "rgba(245, 158, 11, 0.3)", width: 1, type: "dashed" },
            symbol: "none",
          },
          {
            name: "Anomalía STUMPY",
            type: "scatter",
            data: scatterData,
            itemStyle: { color: "#EF4444" },
            symbolSize: 8,
            emphasis: { scale: true }, // Resuelve el warning de hoverAnimation
          },
        ],
      };
    }
  };

  return (
    <div className="flex flex-col gap-3 bg-[#0A0E1A]/40 p-4 rounded-xl border border-white/5 mt-1">
      {/* Controles de Carrusel */}
      <div className="flex items-center justify-between select-none">
        <button 
          onClick={handlePrev}
          className="p-1 hover:bg-white/10 rounded-md transition-colors text-[#9CA3AF] hover:text-white"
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
                  isActive ? "bg-white/10 text-white" : "text-[#6B7280] hover:text-[#9CA3AF]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" style={{ color: isActive ? tab.color : "currentColor" }} />
                <span className="text-[10px] font-bold uppercase tracking-wider hidden sm:block">
                  {tab.label}
                </span>
              </div>
            );
          })}
        </div>

        <button 
          onClick={handleNext}
          className="p-1 hover:bg-white/10 rounded-md transition-colors text-[#9CA3AF] hover:text-white"
        >
          <ChevronRight className="h-4 w-4" />
        </button>
      </div>

      {/* Título y Estado */}
      <div className="flex justify-between items-end px-1">
        <span className="text-xs font-mono text-white/80">
          {TABS[activeIndex].label}
        </span>
        <span className="text-[9px] font-mono text-[#6B7280]">
          {(isLoadingForecast || isLoadingAnomalias) ? "Sincronizando..." : "Actualizado"}
        </span>
      </div>

      {/* Gráfica ECharts protegida por ErrorBoundary */}
      <ChartErrorBoundary>
        <div className="w-full h-48">
          <ReactECharts
            option={getChartOptions()}
            style={{ height: "100%", width: "100%" }}
            opts={{ renderer: "canvas" }} // Regla R5
            notMerge={true}
            lazyUpdate={true}
          />
        </div>
      </ChartErrorBoundary>

      {/* Indicadores de Puntos (Dots) */}
      <div className="flex justify-center gap-1.5 mt-1">
        {TABS.map((_, idx) => (
          <div 
            key={idx} 
            className={`h-1.5 rounded-full transition-all ${
              activeIndex === idx ? "w-4 bg-white/60" : "w-1.5 bg-white/20"
            }`}
          />
        ))}
      </div>
    </div>
  );
}
