"use client";

import React, { useMemo, useState } from "react";
import FloatingPanel from "@/components/scada/FloatingPanel";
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
import { Droplet, AlertTriangle, CheckCircle, ShieldAlert, Sparkles, Filter } from "lucide-react";
import { toast } from "sonner";

// Registrar componentes de dispersión (Scatter plot) y Canvas de ECharts (R5)
echarts.use([GridComponent, TooltipComponent, VisualMapComponent, ScatterChart, CanvasRenderer]);

// Coordenadas de los nodos para vuelos de mapa
import { CALIDAD_NODO_COORDENADAS } from "@/hooks/useCalidadAgua";

export default function CalidadDashboard() {
  const { activeMunicipioId } = useUIStore();
  const { data: calidad, isLoading, error } = useCalidadAgua(activeMunicipioId);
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

    const coords = CALIDAD_NODO_COORDENADAS[nodoId];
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
          elevacion: 12.5,
          demanda_base: 1.2,
          presion_actual: "Operando",
          cloro_residual: `${cloroVal} mg/L`,
          edad_agua: `${edadVal} horas`,
          cumple_norma: cumple ? "Cumple Norma Potabilidad" : "Fuera de Límites",
        },
      });
    } else {
      toast.warning(`Coordenadas no encontradas para el nodo ${nodoId}`);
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
        backgroundColor: "#111827",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#F9FAFB",
          fontFamily: "var(--font-sans)",
          fontSize: 10,
        },
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        formatter: (params: any) => {
          const val = params.value;
          const status = val[3] === 1 ? '<span style="color:#10B981;">Cumple</span>' : '<span style="color:#EF4444;">Fuera de Rango</span>';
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
        nameTextStyle: { color: "#9CA3AF", fontSize: 8 },
        axisLine: { lineStyle: { color: "rgba(255,255,255,0.08)" } },
        axisLabel: { color: "#9CA3AF", fontSize: 8, fontFamily: "var(--font-sans)" },
        splitLine: { lineStyle: { color: "rgba(255,255,255,0.04)" } },
      },
      yAxis: {
        type: "value",
        name: "Cloro (mg/L)",
        nameTextStyle: { color: "#9CA3AF", fontSize: 8 },
        axisLine: { show: false },
        axisLabel: { color: "#9CA3AF", fontSize: 8, fontFamily: "var(--font-sans)" },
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
              if (alert === "cloro_bajo") return "#EF4444"; // Rojo (cloro muy bajo)
              if (alert === "cloro_alto") return "#C084FC"; // Púrpura (sobrecloración)
              if (alert === "edad_alta") return "#F59E0B";  // Ámbar (edad excesiva)
              return "#10B981"; // Verde (cumplimiento normal)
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
    return (
      <div className="absolute top-[70px] left-[60px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl select-none">
        <div className="flex flex-col items-center gap-3">
          <div className="h-7 w-7 border-2 border-[#06B6D4] border-t-transparent rounded-full animate-spin"></div>
          <span className="text-xs text-[#9CA3AF] font-mono">Simulando perfiles de cloro y edad del agua Cereté...</span>
        </div>
      </div>
    );
  }

  if (error || !calidad) {
    return (
      <div className="absolute top-[70px] left-[60px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl select-none">
        <div className="text-center p-6 flex flex-col items-center gap-2">
          <AlertTriangle className="h-10 w-10 text-[#EF4444] animate-bounce" />
          <span className="text-sm font-semibold text-[#F9FAFB]">Fallo en el servicio de Calidad del Agua</span>
          <span className="text-xs text-[#9CA3AF] max-w-sm">
            No se pudo calcular la cinética química. Verifica que el endpoint de resultados_calidad esté aprovisionado.
          </span>
        </div>
      </div>
    );
  }

  const res = calidad.resumen;

  return (
    <FloatingPanel
      title={`Consola de Calidad y Edad del Agua — Cereté`}
      width={1020}
      height={580}
      initialPosition={{ x: 60, y: 70 }}
      className="border-white/10"
    >
      <div className="flex flex-col gap-4 h-full select-none text-[#F9FAFB]">
        {/* 1. Mosaico de KPIs de Calidad en Fila Superior */}
        <div className="grid grid-cols-4 gap-4">
          <div className="bg-[#0A0E1A]/40 border border-white/5 px-4 py-3 rounded-xl flex flex-col justify-center">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Potabilidad del Agua</span>
            <div className="flex items-baseline justify-between mt-1">
              <div className="flex items-baseline gap-1">
                <span className={`text-xl font-bold font-mono ${res.porcentajeCumplimiento < 90 ? "text-[#F59E0B]" : "text-[#10B981]"}`}>
                  {res.porcentajeCumplimiento}%
                </span>
              </div>
              <span className="text-[8.5px] font-sans font-bold bg-[#10B981]/10 text-[#10B981] px-1.5 py-0.5 rounded border border-[#10B981]/20">
                Norma SSPD
              </span>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Porcentaje de muestras dentro de rango</span>
          </div>

          <div className="bg-[#0A0E1A]/40 border border-white/5 px-4 py-3 rounded-xl flex flex-col justify-center">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Cloro Residual Promedio</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold font-mono text-[#06B6D4]">{res.cloroPromedio.toFixed(2)}</span>
              <span className="text-[10px] text-[#9CA3AF] font-semibold">mg/L</span>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Rango normativo: 0.2 - 2.0 mg/L</span>
          </div>

          <div className="bg-[#0A0E1A]/40 border border-white/5 px-4 py-3 rounded-xl flex flex-col justify-center">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Edad Promedio de Agua</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold font-mono text-[#F59E0B]">{res.edadPromedio.toFixed(1)}</span>
              <span className="text-[10px] text-[#9CA3AF] font-semibold">horas</span>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Límite estancamiento recomendado: 72h</span>
          </div>

          <div className={`border px-4 py-3 rounded-xl flex flex-col justify-center ${
            res.muestrasNoCumplen > 0
              ? "bg-[#EF4444]/5 border-[#EF4444]/20"
              : "bg-[#10B981]/5 border-[#10B981]/20"
          }`}>
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Alertas Activas</span>
            <div className="flex items-baseline justify-between mt-1">
              <span className={`text-xl font-bold font-mono ${res.muestrasNoCumplen > 0 ? "text-[#EF4444]" : "text-[#10B981]"}`}>
                {res.muestrasNoCumplen}
              </span>
              {res.muestrasNoCumplen > 0 ? (
                <ShieldAlert className="h-4.5 w-4.5 text-[#EF4444] animate-pulse" />
              ) : (
                <Sparkles className="h-4.5 w-4.5 text-[#10B981]" />
              )}
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Nodos con cloro bajo/alto o edad crítica</span>
          </div>
        </div>

        {/* 2. Cuerpo Central: Tabla de Calidad (Izquierda) + Scatter Plot (Derecha) */}
        <div className="grid grid-cols-12 gap-4 flex-1 overflow-hidden">
          
          {/* Tabla de Calidad con Filtros Rápidos (55% de ancho) */}
          <div className="col-span-7 bg-[#0A0E1A]/20 border border-white/5 rounded-xl flex flex-col overflow-hidden">
            {/* Header + Botones de Filtro */}
            <div className="px-3.5 py-2.5 bg-[#0A0E1A]/40 border-b border-white/5 flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <span className="text-[9px] font-bold uppercase tracking-wider text-[#9CA3AF] flex items-center gap-1.5">
                  <Droplet className="h-3.5 w-3.5 text-[#06B6D4]" />
                  Monitoreo Químico por Nodos de Red
                </span>
                <span className="text-[9px] font-mono text-[#9CA3AF] bg-white/5 px-2 py-0.5 rounded">
                  Muestras: {datosFiltrados.length} / {calidad.total}
                </span>
              </div>
              
              <div className="flex items-center gap-1.5 select-none mt-0.5">
                <Filter className="h-3 w-3 text-[#9CA3AF]" />
                <button
                  onClick={() => setFiltroActivo("todos")}
                  className={`px-2 py-0.5 text-[8.5px] font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "todos"
                      ? "bg-[#06B6D4] text-[#0A0E1A]"
                      : "bg-white/5 hover:bg-white/10 text-[#9CA3AF] hover:text-[#F9FAFB]"
                  }`}
                >
                  Todos
                </button>
                <button
                  onClick={() => setFiltroActivo("fuera")}
                  className={`px-2 py-0.5 text-[8.5px] font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "fuera"
                      ? "bg-[#EF4444] text-[#F9FAFB]"
                      : "bg-[#EF4444]/10 hover:bg-[#EF4444]/20 text-[#EF4444]"
                  }`}
                >
                  Fuera de Rango
                </button>
                <button
                  onClick={() => setFiltroActivo("cloro_bajo")}
                  className={`px-2 py-0.5 text-[8.5px] font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "cloro_bajo"
                      ? "bg-[#EF4444] text-[#F9FAFB]"
                      : "bg-white/5 hover:bg-white/10 text-[#9CA3AF] hover:text-[#F9FAFB]"
                  }`}
                >
                  Cloro &lt; 0.2
                </button>
                <button
                  onClick={() => setFiltroActivo("edad_alta")}
                  className={`px-2 py-0.5 text-[8.5px] font-bold rounded cursor-pointer transition-colors ${
                    filtroActivo === "edad_alta"
                      ? "bg-[#F59E0B] text-[#0A0E1A]"
                      : "bg-[#F59E0B]/10 hover:bg-[#F59E0B]/20 text-[#F59E0B]"
                  }`}
                >
                  Edad &gt; 72h
                </button>
              </div>
            </div>

            {/* Listado Virtualizado */}
            <div className="flex-1 overflow-y-auto">
              <table className="w-full border-collapse text-left text-xs font-medium">
                <thead className="bg-[#0A0E1A]/10 border-b border-white/5 text-[10px] text-[#9CA3AF] font-bold uppercase tracking-wider sticky top-0 bg-[#111827]">
                  <tr>
                    <th className="px-4 py-2">Nodo ID</th>
                    <th className="px-3 py-2 text-right">Cloro (mg/L)</th>
                    <th className="px-3 py-2 text-right">Edad (horas)</th>
                    <th className="px-3 py-2 text-center">Normativa</th>
                    <th className="px-4 py-2 text-center">Alerta SSPD</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 font-mono">
                  {datosFiltrados.map((item) => (
                    <tr 
                      key={item.nodo}
                      onClick={() => focalizarNodo(item.nodo, item.cloro_mg, item.edad_h, item.cumple)}
                      className="hover:bg-white/5 transition-colors cursor-pointer group"
                    >
                      <td className="px-4 py-2.5 font-sans font-semibold text-[#F9FAFB] group-hover:text-[#06B6D4]">
                        Nodo {item.nodo}
                      </td>
                      <td className={`px-3 py-2.5 text-right font-bold ${
                        item.cloro_mg < 0.2 ? "text-[#EF4444]" : item.cloro_mg > 2.0 ? "text-[#C084FC]" : "text-[#10B981]"
                      }`}>
                        {item.cloro_mg.toFixed(2)}
                      </td>
                      <td className={`px-3 py-2.5 text-right ${item.edad_h > 72 ? "text-[#F59E0B] font-bold" : ""}`}>
                        {item.edad_h.toFixed(1)} h
                      </td>
                      <td className="px-3 py-2.5 text-center">
                        <span className={`px-2 py-0.5 text-[8.5px] font-sans font-semibold rounded ${
                          item.cumple
                            ? "bg-[#10B981]/10 text-[#10B981] border border-[#10B981]/20"
                            : "bg-[#EF4444]/15 text-[#EF4444] border border-[#EF4444]/30"
                        }`}>
                          {item.cumple ? "Apto" : "No Apto"}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-center select-none">
                        {item.alerta ? (
                          <span className={`px-1.5 py-0.5 text-[8px] font-sans font-black tracking-wide uppercase rounded ${
                            item.alerta === "cloro_bajo"
                              ? "bg-[#EF4444]/15 border border-[#EF4444]/35 text-[#EF4444]"
                              : item.alerta === "cloro_alto"
                              ? "bg-purple-500/15 border border-purple-500/35 text-purple-400"
                              : "bg-[#F59E0B]/15 border border-[#F59E0B]/35 text-[#F59E0B]"
                          }`}>
                            {item.alerta === "cloro_bajo" ? "Cloro Bajo" : item.alerta === "cloro_alto" ? "Cloro Alto" : "Estancado"}
                          </span>
                        ) : (
                          <CheckCircle className="h-4 w-4 text-[#10B981] mx-auto" />
                        )}
                      </td>
                    </tr>
                  ))}

                  {datosFiltrados.length === 0 && (
                    <tr>
                      <td colSpan={5} className="text-center py-8 text-[#9CA3AF] font-sans text-xs">
                        No hay muestras que coincidan con el filtro seleccionado.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Scatter Plot de ECharts (45% de ancho) */}
          <div className="col-span-5 bg-[#0A0E1A]/20 border border-white/5 rounded-xl flex flex-col p-2 overflow-hidden">
            <span className="text-[9px] font-bold uppercase tracking-wider text-[#9CA3AF] px-2 pt-1 flex items-center gap-1.5 select-none">
              Correlación Hidroquímica: Cloro Residual vs Edad
            </span>
            <p className="text-[8px] text-[#9CA3AF] px-2 leading-relaxed select-none">
              Haz clic en cualquier punto del gráfico para focalizar el nodo y abrir sus atributos. El área sombreada verde representa el estándar ideal.
            </p>
            <div className="flex-1 min-h-[220px]">
              <ReactEChartsCore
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
    </FloatingPanel>
  );
}
