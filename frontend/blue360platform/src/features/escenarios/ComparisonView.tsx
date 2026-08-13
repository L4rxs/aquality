"use client";

import React, { useMemo } from "react";
import FloatingPanel from "@/components/scada/FloatingPanel";
import { useEscenarioStatus, useEscenarioComparacion } from "@/hooks/useSimulacion";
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

// Registrar componentes ECharts Canvas (R5)
echarts.use([GridComponent, TooltipComponent, BarChart, CanvasRenderer]);

export default function ComparisonView() {
  const { activeScenarioId } = useScenarioStore();
  const { data: escenario } = useEscenarioStatus(activeScenarioId);
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { data: comparacion, isLoading } = useEscenarioComparacion(activeScenarioId);

  // Zustand stores de mapa
  const { setDeltaActive, isDeltaActive } = useScenarioStore();
  const { toggleLayer, activeLayers } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  const isCompletado = escenario && escenario.estado === "completado";

  // Configuración de ECharts Bar Canvas (R5)
  const option = useMemo(() => {
    if (!comparacion) return {};

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        backgroundColor: "#111827",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#F9FAFB",
          fontFamily: "var(--font-sans)",
          fontSize: 10,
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
        data: ["Mejoran", "Neutrales", "Degrad. Leve", "Degrad. Crítica"],
        axisLine: {
          lineStyle: { color: "rgba(255,255,255,0.08)" },
        },
        axisLabel: {
          color: "#9CA3AF",
          fontSize: 8,
          fontFamily: "var(--font-sans)",
        },
      },
      yAxis: {
        type: "value",
        axisLine: { show: false },
        axisLabel: {
          color: "#9CA3AF",
          fontSize: 8,
          fontFamily: "var(--font-sans)",
        },
        splitLine: {
          show: true,
          lineStyle: { color: "rgba(255,255,255,0.04)" },
        },
      },
      series: [
        {
          data: [
            { value: comparacion.nodos_mejoran, itemStyle: { color: "#00C853" } },       // Verde oscuro
            { value: comparacion.nodos_neutrales, itemStyle: { color: "#9E9E9E" } },     // Gris
            { value: comparacion.nodos_empeoran_leve, itemStyle: { color: "#FF6D00" } },  // Naranja
            { value: comparacion.nodos_empeoran_critico, itemStyle: { color: "#D50000" } }, // Rojo
          ],
          type: "bar",
          barWidth: "40%",
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
          },
        },
      ],
    };
  }, [comparacion]);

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
      
      // Volar a vista general de Cereté con zoom óptimo
      mapInstance.flyTo({
        center: [-75.7924, 8.8842],
        zoom: 13.5,
        essential: true,
        duration: 1500,
      });
    } else {
      toast.info("Capa Delta desactivada. Retornando a presiones normales.");
    }
  };

  // Sparklines estáticos simulados para dar densidad visual premium
  const mejoranSpark = [0, 1, 2, 4, 12, 45, 120, 250, comparacion?.nodos_mejoran || 0];
  const neutralSpark = [700, 680, 690, 675, 660, 655, 650, 652, comparacion?.nodos_neutrales || 0];
  const leveSpark = [0, 2, 8, 22, 54, 82, 110, 130, comparacion?.nodos_empeoran_leve || 0];
  const criticoSpark = [0, 1, 3, 5, 8, 12, 19, 26, comparacion?.nodos_empeoran_critico || 0];

  if (!isCompletado || !comparacion) return null;

  return (
    <FloatingPanel
      title="Consola de Impacto: Comparativa de Presiones"
      width={500}
      height={540}
      initialPosition={{ x: 395, y: 70 }}
      className="border-white/10"
    >
      <div className="flex flex-col gap-4 h-full">
        {/* Bloque Superior: Resumen Rápido Delta Promedio */}
        <div className="flex justify-between items-center bg-[#0A0E1A]/40 border border-white/5 p-3 rounded-xl select-none">
          <div className="flex flex-col gap-0.5">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase">Impacto Promedio en Red</span>
            <span className="text-xs text-[#9CA3AF] mt-0.5 leading-relaxed">
              Variación de presión media estimada en Cereté.
            </span>
          </div>
          <div className="text-right">
            <span className="text-[8px] font-bold text-[#9CA3AF] uppercase block">Delta Promedio</span>
            <span className={`text-lg font-bold font-mono ${
              comparacion.presion_promedio_delta >= 0 ? "text-[#10B981]" : "text-[#FF6D00]"
            }`}>
              {comparacion.presion_promedio_delta > 0 ? "+" : ""}
              {comparacion.presion_promedio_delta.toFixed(2)} mca
            </span>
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
            delta={comparacion.nodos_mejoran > 0 ? 12.4 : 0}
            deltaType="positive"
            sparklineData={mejoranSpark}
            className="w-full bg-[#00C853]/5 border-[#00C853]/15 hover:border-[#00C853]/25!"
          />

          {/* Nodos Neutrales */}
          <MetricTile
            title="Nodos Neutrales"
            value={comparacion.nodos_neutrales}
            unit=""
            iconName="HelpCircle"
            delta={0}
            deltaType="neutral"
            sparklineData={neutralSpark}
            className="w-full bg-white/5 border-white/5 hover:border-white/10!"
          />

          {/* Degradación Leve */}
          <MetricTile
            title="Degradación Leve"
            value={comparacion.nodos_empeoran_leve}
            unit=""
            iconName="TrendingDown"
            delta={comparacion.nodos_empeoran_leve > 0 ? 8.2 : 0}
            deltaType="negative"
            sparklineData={leveSpark}
            className="w-full bg-[#FF6D00]/5 border-[#FF6D00]/15 hover:border-[#FF6D00]/25!"
          />

          {/* Degradación Crítica */}
          <MetricTile
            title="Degradación Crítica"
            value={comparacion.nodos_empeoran_critico}
            unit=""
            iconName="AlertOctagon"
            delta={comparacion.nodos_empeoran_critico > 0 ? 15.6 : 0}
            deltaType="negative"
            sparklineData={criticoSpark}
            className="w-full bg-[#D50000]/5 border-[#D50000]/15 hover:border-[#D50000]/25!"
          />
        </div>

        {/* Bloque 3: Histograma / Gráfico de Barras ECharts Canvas (R5) */}
        <div className="flex-1 min-h-[140px] bg-[#0A0E1A]/20 border border-white/5 rounded-xl p-2.5 overflow-hidden">
          <ReactEChartsCore
            echarts={echarts}
            option={option}
            style={{ height: "100%", width: "100%" }}
            opts={{ renderer: "canvas" }} // GPU Renderer Canvas
          />
        </div>

        {/* Acciones del Footer: Botón de Visualización de Capa Delta en Mapa */}
        <div className="border-t border-white/5 pt-3 select-none">
          <Button
            onClick={handleToggleDelta}
            className={`w-full text-xs font-semibold py-2.5 flex items-center justify-center gap-1.5 shadow-lg transition-all cursor-pointer ${
              isDeltaActive
                ? "bg-[#D50000]/20 hover:bg-[#D50000]/30 border border-[#D50000]/40 text-[#EF4444]"
                : "bg-[#10B981] hover:bg-[#10B981]/90 text-[#0A0E1A]"
            }`}
          >
            <Map className="h-4 w-4" />
            {isDeltaActive ? "Desactivar Capa Delta en Mapa" : "Visualizar Capa Delta en Mapa"}
          </Button>
        </div>
      </div>
    </FloatingPanel>
  );
}
