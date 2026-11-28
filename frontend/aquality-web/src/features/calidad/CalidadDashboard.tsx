// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo, useState } from "react";
import ModulePanel, { ModulePanelSkeleton, ModulePanelMessage } from "@/components/layout/ModulePanel";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { useCalidadAgua, CalidadNodo } from "@/hooks/useCalidadAgua";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { useUIStore } from "@/store/uiStore";
import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { ScatterChart } from "echarts/charts";
import { GridComponent, TooltipComponent, VisualMapComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { Droplet, CheckCircle, ShieldAlert, Sparkles, Filter } from "lucide-react";
import { toast } from "sonner";

// Registrar componentes de dispersión (Scatter plot) y Canvas de ECharts (R5)
echarts.use([GridComponent, TooltipComponent, VisualMapComponent, ScatterChart, CanvasRenderer]);

import { useCodigoMunicipio } from "@/hooks/useRedes";
import { describeApiError } from "@/lib/api/errors";
import { CHART_THEME } from "@/lib/echarts/theme";

export default function CalidadDashboard() {
  const { activeMunicipioId } = useUIStore();
  const municipioCodigo = useCodigoMunicipio(activeMunicipioId);
  const { data: calidad, isLoading, error } = useCalidadAgua(municipioCodigo);
  const { mapInstance } = useMapInstanceStore();
  const { selectElement } = useMapStore();

  // Estados de filtrado
  const [filtroActivo, setFiltroActivo] = useState<"todos" | "fuera" | "cloro_bajo" | "edad_alta">("todos");

  // ─── 1. Centrar y seleccionar un nodo en el mapa MVT ───
  const focalizarNodo = (nodoId: string, cloroVal: number, edadVal: number, cumple: boolean) => {
    if (!mapInstance) {
      toast.error("El mapa base no está disponible.");
      return;
    }

    const item = calidad?.datos.find((d) => d.nodo === nodoId);
    const coords = item && item.lat != null && item.lon != null ? { lat: item.lat, lon: item.lon } : null;
    if (coords) {
      toast.success(`Enfocando nodo de calidad: ${nodoId}`, {
        description: `Cloro: ${cloroVal} mg/L | Edad: ${edadVal} horas.`,
      });

      // Fly to node
      mapInstance.flyTo({
        center: [coords.lon, coords.lat],
        zoom: 16.0,
        essential: true,
        duration: 1500,
      });

      // Seleccionar elemento en el store global para abrir inspector lateral
      selectElement({
        id: nodoId,
        type: "nodo",
        properties: {
          id: nodoId,
          tipo: "Junction (Punto de Consumo)",
          cloro_residual: `${cloroVal} mg/L`,
          edad_agua: `${edadVal} horas`,
          cumple_norma: cumple ? "Cumple Norma Potabilidad" : "Fuera de Límites",
        },
      });
    } else {
      toast.warning(`El nodo ${nodoId} no tiene geometría en la base de datos.`);
    }
  };

  // ─── 2. Filtrar el dataset según selección del operador ───
  const datosFiltrados = useMemo(() => {
    if (!calidad || !calidad.datos) return [];

    return calidad.datos.filter((d) => {
      if (filtroActivo === "todos") return true;
      if (filtroActivo === "fuera") return !d.cumple;
      if (filtroActivo === "cloro_bajo") return d.cloro_mg < 0.2;
      if (filtroActivo === "edad_alta") return d.edad_h > 72.0;
      return true;
    });
  }, [calidad, filtroActivo]);

  // ─── 3. Configuración de ECharts Scatter Plot (cloro vs edad) en Canvas (R5) ───
  const scatterOption = useMemo(() => {
    if (!calidad || !calidad.datos) return {};

    // Transformar datos a formato [edad, cloro, nombre, cumple, alerta]
    const seriesData = calidad.datos.map((d) => [
      d.edad_h,
      d.cloro_mg,
      d.nodo,
      d.cumple ? 1 : 0,
      d.alerta || "ok"
    ]);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "item",
        backgroundColor: "#1B1E21",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#E8EAEC",
          fontFamily: "var(--font-sans)",
          fontSize: 12,
        },
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        formatter: (params: any) => {
          const val = params.value;
          const status = val[3] === 1 ? '<span style="color:#A8AFB7;">Cumple</span>' : '<span style="color:#FF4D4D;">Fuera de Rango</span>';
          return `<b>Nodo: ${val[2]}</b><br/>
                  Edad Agua: <b>${val[0]} h</b><br/>
                  Cloro Residual: <b>${val[1]} mg/L</b><br/>
                  Estado: ${status}`;
        },
      },
      grid: {
        top: 25,
        bottom: 35,
        left: 40,
        right: 20,
      },
      xAxis: {
        type: "value",
        name: "Edad (h)",
        nameTextStyle: { color: "#A8AFB7", fontSize: 12 },
        axisLine: { lineStyle: { color: "rgba(255,255,255,0.08)" } },
        axisLabel: { color: "#A8AFB7", fontSize: 12, fontFamily: "var(--font-sans)" },
        splitLine: { lineStyle: { color: "rgba(255,255,255,0.04)" } },
      },
      yAxis: {
        type: "value",
        name: "Cloro (mg/L)",
        nameTextStyle: { color: "#A8AFB7", fontSize: 12 },
        axisLine: { show: false },
        axisLabel: { color: "#A8AFB7", fontSize: 12, fontFamily: "var(--font-sans)" },
        splitLine: { lineStyle: { color: "rgba(255,255,255,0.04)" } },
      },
      series: [
        {
          symbolSize: 12,
          data: seriesData,
          type: "scatter",
          itemStyle: {
            shadowBlur: 8,
            shadowColor: "rgba(0, 0, 0, 0.5)",
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            color: (params: any) => {
              const val = params.value;
              const alert = val[4];
              if (alert === "cloro_bajo") return "#FF4D4D"; // Rojo (cloro muy bajo)
              if (alert === "cloro_alto") return "#C6CBD1"; // Púrpura (sobrecloración)
              if (alert === "edad_alta") return "#F2B233";  // Ámbar (edad excesiva)
              return "#A8AFB7"; // Verde (cumplimiento normal)
            },
          },
          markArea: {
            silent: true,
            itemStyle: {
              color: "rgba(16, 185, 129, 0.03)", // Sombreado de área óptima de potabilidad
            },
            data: [
              [
                {
                  yAxis: 0.2, // Rango mínimo normativo
                  xAxis: 0,
                },
                {
                  yAxis: 2.0, // Rango máximo normativo
                  xAxis: 72,  // Límite de estancamiento de edad
                },
              ],
            ],
          },
        },
      ],
    };
  }, [calidad]);

  // Manejador del click en puntos del scatter plot
  const handleChartEvents = {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    click: (params: any) => {
      const val = params.value;
      if (val && val.length >= 4) {
        focalizarNodo(val[2], val[1], val[0], val[3] === 1);
      }
    },
  };

  if (isLoading) {
    return <ModulePanelSkeleton width={1020} />;
  }

  if (error || !calidad) {
    return (
      <ModulePanelMessage
        width={1020}
        title="No se pudo cargar la calidad del agua"
        message={error ? describeApiError(error) : "No hay una red seleccionada."}
      />
    );
  }

  if (calidad.total === 0) {
    return (
      <ModulePanelMessage
        width={1020}
        title="Sin datos reales disponibles aún"
        message="El servidor todavía no ha simulado cloro residual ni edad del agua para esta red."
      />
    );
  }

  const res = calidad.resumen;

  return (
    <ModulePanel
      title="Calidad y edad del agua"
      width={1020}
      height={580}
      initialPosition={{ x: 60, y: 70 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full select-none text-fg">
        {/* 1. Mosaico de KPIs de Calidad en Fila Superior */}
        <div className="grid grid-cols-4 gap-4">
          <div className="bg-surface-base/40 border border-fg/5 px-4 py-3 rounded-lg flex flex-col justify-center">
            <span className="text-xs font-bold text-fg-muted">Potabilidad del Agua</span>
            <div className="flex items-baseline justify-between mt-1">
              <div className="flex items-baseline gap-1">
                <span className={`text-xl font-bold tabular-nums ${res.porcentajeCumplimiento < 90 ? "text-status-warning" : "text-fg"}`}>
                  {res.porcentajeCumplimiento}%
                </span>
              </div>
              <span className="text-xs font-sans font-bold bg-fg/10 text-fg px-1.5 py-0.5 rounded border border-line-strong">
                Norma SSPD
              </span>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Porcentaje de muestras dentro de rango</span>
          </div>

          <div className="bg-surface-base/40 border border-fg/5 px-4 py-3 rounded-lg flex flex-col justify-center">
            <span className="text-xs font-bold text-fg-muted">Cloro Residual Promedio</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold tabular-nums text-steel">{res.cloroPromedio.toFixed(2)}</span>
              <span className="text-xs text-fg-muted font-semibold">mg/L</span>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Rango normativo: 0.2 - 2.0 mg/L</span>
          </div>

          <div className="bg-surface-base/40 border border-fg/5 px-4 py-3 rounded-lg flex flex-col justify-center">
            <span className="text-xs font-bold text-fg-muted">Edad Promedio de Agua</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold tabular-nums text-status-warning">{res.edadPromedio.toFixed(1)}</span>
              <span className="text-xs text-fg-muted font-semibold">horas</span>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Límite estancamiento recomendado: 72h</span>
          </div>

          <div className={`border px-4 py-3 rounded-lg flex flex-col justify-center ${
            res.muestrasNoCumplen > 0
              ? "bg-status-alarm/5 border-status-alarm/20"
              : "bg-fg/5 border-line-strong"
          }`}>
            <span className="text-xs font-bold text-fg-muted">Alertas Activas</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className={`text-xl font-bold tabular-nums ${res.muestrasNoCumplen > 0 ? "text-status-alarm" : "text-fg"}`}>
                {res.muestrasNoCumplen}
              </span>
              {res.muestrasNoCumplen > 0 ? (
                <ShieldAlert className="h-4.5 w-4.5 text-status-alarm animate-pulse" />
              ) : (
                <Sparkles className="h-4.5 w-4.5 text-fg" />
              )}
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Nodos con cloro bajo/alto o edad crítica</span>
          </div>
        </div>

        {/* 2. Cuerpo Central: Tabla de Calidad (Izquierda) + Scatter Plot (Derecha) */}
        <div className="grid grid-cols-12 gap-4 flex-1 overflow-hidden">
          
          {/* Tabla de Calidad con Filtros Rápidos (55% de ancho) */}
          <div className="col-span-7 bg-surface-base/20 border border-fg/5 rounded-lg flex flex-col overflow-hidden">
            {/* Header + Botones de Filtro */}
            <div className="px-3.5 py-2.5 bg-surface-base/40 border-b border-fg/5 flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-fg-muted flex items-center gap-1.5">
                  <Droplet className="h-3.5 w-3.5 text-steel" />
                  Monitoreo Químico por Nodos de Red
                </span>
                <span className="text-xs tabular-nums text-fg-muted bg-fg/5 px-2 py-0.5 rounded">
                  Muestras: {datosFiltrados.length} / {calidad.total}
                </span>
              </div>
              
              <div className="flex items-center gap-1.5 select-none mt-0.5">
                <Filter className="h-3 w-3 text-fg-muted" />
                <button
                  onClick={() => setFiltroActivo("todos")}
                  className={`px-2 py-0.5 text-xs font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "todos"
                      ? "bg-steel text-surface-base"
                      : "bg-fg/5 hover:bg-fg/10 text-fg-muted hover:text-fg"
                  }`}
                >
                  Todos
                </button>
                <button
                  onClick={() => setFiltroActivo("fuera")}
                  className={`px-2 py-0.5 text-xs font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "fuera"
                      ? "bg-status-alarm text-fg"
                      : "bg-status-alarm/10 hover:bg-status-alarm/20 text-status-alarm"
                  }`}
                >
                  Fuera de Rango
                </button>
                <button
                  onClick={() => setFiltroActivo("cloro_bajo")}
                  className={`px-2 py-0.5 text-xs font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "cloro_bajo"
                      ? "bg-status-alarm text-fg"
                      : "bg-fg/5 hover:bg-fg/10 text-fg-muted hover:text-fg"
                  }`}
                >
                  Cloro &lt; 0.2
                </button>
                <button
                  onClick={() => setFiltroActivo("edad_alta")}
                  className={`px-2 py-0.5 text-xs font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "edad_alta"
                      ? "bg-status-warning text-surface-base"
                      : "bg-status-warning/10 hover:bg-status-warning/20 text-status-warning"
                  }`}
                >
                  Edad &gt; 72h
                </button>
              </div>
            </div>

            {/* Listado Virtualizado */}
            <div className="flex-1 overflow-y-auto">
              <table className="w-full border-collapse text-left text-xs font-medium">
                <thead className="bg-surface-base/10 border-b border-fg/5 text-xs text-fg-muted font-bold sticky top-0 bg-surface-card">
                  <tr>
                    <th className="px-4 py-2">Nodo ID</th>
                    <th className="px-3 py-2 text-right">Cloro (mg/L)</th>
                    <th className="px-3 py-2 text-right">Edad (horas)</th>
                    <th className="px-3 py-2 text-center">Normativa</th>
                    <th className="px-4 py-2 text-center">Alerta SSPD</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-fg/5 tabular-nums">
                  {datosFiltrados.map((item) => (
                    <tr 
                      key={item.nodo}
                      onClick={() => focalizarNodo(item.nodo, item.cloro_mg, item.edad_h, item.cumple)}
                      className="hover:bg-fg/5 transition-colors cursor-pointer group"
                    >
                      <td className="px-4 py-2.5 font-sans font-semibold text-fg group-hover:text-steel">
                        Nodo {item.nodo}
                      </td>
                      <td className={`px-3 py-2.5 text-right font-bold ${
                        item.cloro_mg < 0.2 ? "text-status-alarm" : item.cloro_mg > 2.0 ? "text-data-alt" : "text-fg"
                      }`}>
                        {item.cloro_mg.toFixed(2)}
                      </td>
                      <td className={`px-3 py-2.5 text-right ${item.edad_h > 72 ? "text-status-warning font-bold" : ""}`}>
                        {item.edad_h.toFixed(1)} h
                      </td>
                      <td className="px-3 py-2.5 text-center">
                        <span className={`px-2 py-0.5 text-xs font-sans font-semibold rounded ${
                          item.cumple
                            ? "bg-fg/10 text-fg border border-line-strong"
                            : "bg-status-alarm/15 text-status-alarm border border-status-alarm/30"
                        }`}>
                          {item.cumple ? "Apto" : "No Apto"}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-center select-none">
                        {item.alerta ? (
                          <span className={`px-1.5 py-0.5 text-xs font-sans font-black   rounded ${
                            item.alerta === "cloro_bajo"
                              ? "bg-status-alarm/15 border border-status-alarm/35 text-status-alarm"
                              : item.alerta === "cloro_alto"
                              ? "bg-data-alt/15 border border-data-alt/35 text-data-alt"
                              : "bg-status-warning/15 border border-status-warning/35 text-status-warning"
                          }`}>
                            {item.alerta === "cloro_bajo" ? "Cloro Bajo" : item.alerta === "cloro_alto" ? "Cloro Alto" : "Estancado"}
                          </span>
                        ) : (
                          <CheckCircle className="h-4 w-4 text-fg mx-auto" />
                        )}
                      </td>
                    </tr>
                  ))}

                  {datosFiltrados.length === 0 && (
                    <tr>
                      <td colSpan={5} className="text-center py-8 text-fg-muted font-sans text-xs">
                        No hay muestras que coincidan con el filtro seleccionado.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Scatter Plot de ECharts (45% de ancho) */}
          <div className="col-span-5 bg-surface-base/20 border border-fg/5 rounded-lg flex flex-col p-2 overflow-hidden">
            <span className="text-xs font-bold text-fg-muted px-2 pt-1 flex items-center gap-1.5 select-none">
              Correlación Hidroquímica: Cloro Residual vs Edad
            </span>
            <p className="text-xs text-fg-muted px-2 leading-relaxed select-none">
              Haz clic en cualquier punto del gráfico para focalizar el nodo y abrir sus atributos. El área sombreada verde representa el estándar ideal.
            </p>
            <div className="flex-1 min-h-[220px]">
              <ReactEChartsCore theme={CHART_THEME}
                echarts={echarts}
                option={scatterOption}
                onEvents={handleChartEvents}
                style={{ height: "100%", width: "100%" }}
                opts={{ renderer: "canvas" }}
              />
            </div>
          </div>

        </div>
      </div>
    </ModulePanel>
  );
}
