// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useColoresTema } from "@/lib/themeColors";
import React, { useMemo } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useEscenarioStatus, useEscenarioComparacion } from "@/hooks/useSimulation";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { BarChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import MetricTile from "@/components/scada/MetricTile";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Map, Layers, TrendingUp, TrendingDown, AlertOctagon, HelpCircle } from "lucide-react";
import { CHART_THEME } from "@/lib/echarts/theme";

// Registrar componentes ECharts Canvas (R5)
echarts.use([GridComponent, TooltipComponent, BarChart, CanvasRenderer]);

export default function ComparisonView() {
  const c = useColoresTema();
  const { activeScenarioId } = useScenarioStore();
  const { data: escenario } = useEscenarioStatus(activeScenarioId);
  const { data: comparacion } = useEscenarioComparacion(activeScenarioId);

  // Zustand stores de mapa
  const { setDeltaActive, isDeltaActive } = useScenarioStore();
  const { toggleLayer, activeLayers } = useMapStore();
  const { mapInstance } = useMapInstanceStore();
  const activeNetworkConfig = useMapStore((st) => st.activeNetworkConfig);

  const isCompletado = escenario && escenario.estado === "completado";

  // Configuración de ECharts Bar Canvas (R5)
  const option = useMemo(() => {
    if (!comparacion) return {};

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        backgroundColor: c.surfaceRaised,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: {
          color: c.fg,
          fontFamily: "var(--font-sans)",
          fontSize: 12,
        },
        formatter: "{b}: <b>{c} nodos</b>",
      },
      grid: {
        top: 15,
        bottom: 30,
        left: 45,
        right: 15,
      },
      xAxis: {
        type: "category",
        data: ["Mejoran", "Leve / sin cambio", "Crítica"],
        axisLine: {
          lineStyle: { color: c.line },
        },
        axisLabel: {
          color: c.fgMuted,
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
      },
      yAxis: {
        type: "value",
        axisLine: { show: false },
        axisLabel: {
          color: c.fgMuted,
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
        splitLine: {
          show: true,
          lineStyle: { color: c.line },
        },
      },
      series: [
        {
          data: [
            { value: comparacion.nodos_mejoran, itemStyle: { color: c.steel } },       // mejora: steel (DESIGN)
            { value: comparacion.nodos_empeoran_leve, itemStyle: { color: c.warning } },  // empeora leve: advertencia
            { value: comparacion.nodos_empeoran_critico, itemStyle: { color: c.alarm } }, // empeora crítico: alarma
          ],
          type: "bar",
          barWidth: "40%",
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
          },
        },
      ],
    };
  }, [comparacion, c]);

  // Activar la Capa Delta e inyectar visualización GIS en el mapa
  const handleToggleDelta = () => {
    if (!mapInstance) {
      toast.error("El mapa base no está cargado.");
      return;
    }

    const nextState = !isDeltaActive;
    setDeltaActive(nextState);

    // Sincronizar con activeLayers del mapStore
    const isLayerInStore = activeLayers.includes("delta");
    if (nextState && !isLayerInStore) {
      toggleLayer("delta");
    } else if (!nextState && isLayerInStore) {
      toggleLayer("delta");
    }

    if (nextState) {
      toast.success("Capa Delta de Presión activada. Mostrando semáforo de impacto geodésico.");
      
      // Volar a la red activa (centro real calculado desde sus nodos)
      if (activeNetworkConfig) {
        mapInstance.flyTo({
          center: activeNetworkConfig.center,
          zoom: activeNetworkConfig.zoom,
          essential: true,
          duration: 1500,
        });
      }
    } else {
      toast.info("Capa Delta desactivada. Retornando a presiones normales.");
    }
  };

  if (!isCompletado || !comparacion) return null;

  return (
    <ModulePanel
      title="Comparación de presiones"
      width={500}
      height={540}
      initialPosition={{ x: 395, y: 70 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Bloque Superior: Resumen Rápido Delta Promedio */}
        <div className="flex justify-between items-center bg-surface-base/40 border border-fg/5 p-3 rounded-lg select-none">
          <div className="flex flex-col gap-0.5">
            <span className="text-xs font-bold text-fg-muted">Impacto Promedio en Red</span>
            <span className="text-xs text-fg-muted mt-0.5 leading-relaxed">
              Variación media de presión simulada en {comparacion.total_nodos} nodos (todas las horas).
            </span>
          </div>
          <div className="text-right">
            <span className="text-xs font-bold text-fg-muted block">Delta Promedio</span>
            {comparacion.presion_promedio_delta == null ? (
              <span className="text-lg font-bold text-fg-subtle">—</span>
            ) : (
              <span className={`text-lg font-bold tabular-nums ${
                comparacion.presion_promedio_delta >= 0 ? "text-fg" : "text-status-warning"
              }`}>
                {comparacion.presion_promedio_delta > 0 ? "+" : ""}
                {comparacion.presion_promedio_delta.toFixed(2)} mca
              </span>
            )}
          </div>
        </div>

        {/* Bloque 2: Cuadrícula de Contadores de Nodos (MetricTiles escalados) */}
        <div className="grid grid-cols-2 gap-3.5 select-none">
          {/* Nodos que Mejoran */}
          <MetricTile
            title="Nodos que Mejoran"
            value={comparacion.nodos_mejoran}
            unit=""
            iconName="TrendingUp"
            deltaType="positive"
            className="w-full bg-steel/5 border-steel/15 hover:border-steel/25!"
          />

          {/* Total de nodos analizados por el motor */}
          <MetricTile
            title="Nodos analizados"
            value={comparacion.total_nodos}
            unit=""
            iconName="HelpCircle"
            deltaType="neutral"
            className="w-full bg-fg/5 border-fg/5 hover:border-fg/10!"
          />

          {/* Degradación Leve */}
          <MetricTile
            title="Leve o sin cambio (−5 a 0 mca)"
            value={comparacion.nodos_empeoran_leve}
            unit=""
            iconName="TrendingDown"
            deltaType="negative"
            className="w-full bg-status-warning/5 border-status-warning/15 hover:border-status-warning/25!"
          />

          {/* Degradación Crítica */}
          <MetricTile
            title="Degradación crítica (≤ −5 mca)"
            value={comparacion.nodos_empeoran_critico}
            unit=""
            iconName="AlertOctagon"
            deltaType="negative"
            className="w-full bg-status-alarm/5 border-status-alarm/15 hover:border-status-alarm/25!"
          />
        </div>

        {/* Bloque 3: Histograma / Gráfico de Barras ECharts Canvas (R5) */}
        <div className="flex-1 min-h-[140px] bg-surface-base/20 border border-fg/5 rounded-lg p-2.5 overflow-hidden">
          <ReactEChartsCore theme={CHART_THEME}
            echarts={echarts}
            option={option}
            style={{ height: "100%", width: "100%" }}
            opts={{ renderer: "canvas" }} // GPU Renderer Canvas
          />
        </div>

        {/* Acciones del Footer: Botón de Visualización de Capa Delta en Mapa */}
        <div className="border-t border-fg/5 pt-3 select-none">
          <Button
            onClick={handleToggleDelta}
            className={`w-full text-xs font-semibold py-2.5 flex items-center justify-center gap-1.5  transition-all cursor-pointer ${
              isDeltaActive
                ? "bg-status-alarm/20 hover:bg-status-alarm/30 border border-status-alarm/40 text-status-alarm"
                : "bg-fg hover:bg-fg/90 text-surface-base"
            }`}
          >
            <Map className="h-4 w-4" />
            {isDeltaActive ? "Desactivar Capa Delta en Mapa" : "Visualizar Capa Delta en Mapa"}
          </Button>
        </div>
      </div>
    </ModulePanel>
  );
}
