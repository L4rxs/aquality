// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useThemeColors } from "@/lib/themeColors";
import React, { useMemo } from "react";
import ModulePanel from "@/components/layout/ModulePanel";
import { useScenarioStatus, useScenarioComparison } from "@/hooks/useSimulation";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { located } from "./deltaFeatures";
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

// Register the ECharts Canvas components (R5)
echarts.use([GridComponent, TooltipComponent, BarChart, CanvasRenderer]);

export default function ComparisonView() {
  const c = useThemeColors();
  const { activeScenarioId } = useScenarioStore();
  const { data: scenario } = useScenarioStatus(activeScenarioId);
  const { data: comparison } = useScenarioComparison(activeScenarioId);

  // Zustand map stores
  const { setDeltaActive, isDeltaActive } = useScenarioStore();
  const { toggleLayer, activeLayers } = useMapStore();
  const { mapInstance } = useMapInstanceStore();
  const activeNetworkConfig = useMapStore((st) => st.activeNetworkConfig);

  const isCompleted = scenario && scenario.status === "completado";

  // ECharts Bar Canvas configuration (R5)
  const option = useMemo(() => {
    if (!comparison) return {};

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
            { value: comparison.improved_nodes, itemStyle: { color: c.steel } },       // improvement: steel (DESIGN)
            { value: comparison.mildly_worsened_nodes, itemStyle: { color: c.warning } },  // mild worsening: warning
            { value: comparison.critically_worsened_nodes, itemStyle: { color: c.alarm } }, // critical worsening: alarm
          ],
          type: "bar",
          barWidth: "40%",
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
          },
        },
      ],
    };
  }, [comparison, c]);

  // Activate the delta layer and inject the GIS display on the map
  const handleToggleDelta = () => {
    if (!mapInstance) {
      toast.error("El mapa base no está cargado.");
      return;
    }

    const nextState = !isDeltaActive;
    setDeltaActive(nextState);

    // Keep in sync with activeLayers of mapStore
    const isLayerInStore = activeLayers.includes("delta");
    if (nextState && !isLayerInStore) {
      toggleLayer("delta");
    } else if (!nextState && isLayerInStore) {
      toggleLayer("delta");
    }

    if (nextState) {
      toast.success("Capa Delta de Presión activada. Cada nodo se muestra en su peor hora.");
      
      // Fly to the active network (real centre computed from its nodes)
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

  if (!isCompleted || !comparison) return null;

  const sent = scenario.results ?? [];
  const drawn = located(sent).length;

  return (
    <ModulePanel
      title="Comparación de presiones"
      width={500}
      height={540}
      initialPosition={{ x: 395, y: 70 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Top block: quick summary of the mean delta */}
        <div className="flex justify-between items-center bg-surface-base/40 border border-fg/5 p-3 rounded-lg select-none">
          <div className="flex flex-col gap-0.5">
            <span className="text-xs font-bold text-fg-muted">Impacto Promedio en Red</span>
            <span className="text-xs text-fg-muted mt-0.5 leading-relaxed">
              Variación media de presión simulada en {comparison.total_nodes} nodos (todas las horas).
            </span>
          </div>
          <div className="text-right">
            <span className="text-xs font-bold text-fg-muted block">Delta Promedio</span>
            {comparison.mean_pressure_delta == null ? (
              <span className="text-lg font-bold text-fg-subtle">—</span>
            ) : (
              <span className={`text-lg font-bold tabular-nums ${
                comparison.mean_pressure_delta >= 0 ? "text-fg" : "text-status-warning"
              }`}>
                {comparison.mean_pressure_delta > 0 ? "+" : ""}
                {comparison.mean_pressure_delta.toFixed(2)} mca
              </span>
            )}
          </div>
        </div>

        {/* Block 2: grid of node counters (scaled MetricTiles) */}
        <div className="grid grid-cols-2 gap-3.5 select-none">
          {/* Nodes that improve */}
          <MetricTile
            title="Nodos que Mejoran"
            value={comparison.improved_nodes}
            unit=""
            iconName="TrendingUp"
            deltaType="positive"
            className="w-full bg-steel/5 border-steel/15 hover:border-steel/25!"
          />

          {/* Total nodes analysed by the engine */}
          <MetricTile
            title="Nodos analizados"
            value={comparison.total_nodes}
            unit=""
            iconName="HelpCircle"
            deltaType="neutral"
            className="w-full bg-fg/5 border-fg/5 hover:border-fg/10!"
          />

          {/* Mild degradation */}
          <MetricTile
            title="Leve o sin cambio (−5 a 0 mca)"
            value={comparison.mildly_worsened_nodes}
            unit=""
            iconName="TrendingDown"
            deltaType="negative"
            className="w-full bg-status-warning/5 border-status-warning/15 hover:border-status-warning/25!"
          />

          {/* Critical degradation */}
          <MetricTile
            title="Degradación crítica (≤ −5 mca)"
            value={comparison.critically_worsened_nodes}
            unit=""
            iconName="AlertOctagon"
            deltaType="negative"
            className="w-full bg-status-alarm/5 border-status-alarm/15 hover:border-status-alarm/25!"
          />
        </div>

        {/* Block 3: histogram / ECharts Canvas bar chart (R5) */}
        <div className="flex-1 min-h-[140px] bg-surface-base/20 border border-fg/5 rounded-lg p-2.5 overflow-hidden">
          <ReactEChartsCore theme={CHART_THEME}
            echarts={echarts}
            option={option}
            style={{ height: "100%", width: "100%" }}
            opts={{ renderer: "canvas" }} // GPU Renderer Canvas
          />
        </div>

        {/* Footer actions: button to show the delta layer on the map */}
        <div className="border-t border-fg/5 pt-3 select-none">
          <p className="mb-2 text-xs text-fg-muted">
            El mapa muestra {drawn} de {comparison.total_nodes} nodos: los de mayor caída, cada uno en su peor hora.
            {sent.length > drawn && ` ${sent.length - drawn} no se dibujan porque no tienen coordenadas.`}
          </p>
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
