"use client";

import React, { useMemo } from "react";
import FloatingPanel from "@/components/scada/FloatingPanel";
import { useBalanceHidrico } from "@/hooks/useBalanceHidrico";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useUIStore } from "@/store/uiStore";
import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { BarChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
// eslint-disable-next-line @typescript-eslint/no-unused-vars
import { Activity, AlertTriangle, CheckCircle, TrendingUp, HelpCircle } from "lucide-react";
import { toast } from "sonner";

// Registrar componentes ECharts Canvas (R5: CanvasRenderer obligatorio, aceleración GPU)
echarts.use([GridComponent, TooltipComponent, BarChart, LineChart, CanvasRenderer]);

// Dimensiones SCADA premium: 1020px de ancho y 580px de alto, flotante (R13, R15)
export default function BalanceDashboard() {
  const { activeMunicipioId } = useUIStore();
  const { data: balance, isLoading, error } = useBalanceHidrico(activeMunicipioId);
  const { mapInstance } = useMapInstanceStore();

  // ─── 1. Centrar el mapa al seleccionar un sector ───
  const centrarEnSector = (sectorNombre: string) => {
    if (!mapInstance) {
      toast.error("El mapa base no está disponible.");
      return;
    }

    // Coordenadas estimadas de los centros de los sectores en Cereté
    const coordSectores: Record<string, [number, number]> = {
      "Centro": [-75.7924, 8.8842],
      "Norte": [-75.7895, 8.8940],
      "Sur": [-75.7975, 8.8750],
      "Oriente": [-75.7760, 8.8860],
    };

    const targetCoords = coordSectores[sectorNombre];
    if (targetCoords) {
      toast.info(`Volando al Sector ${sectorNombre} en Cereté...`);
      mapInstance.flyTo({
        center: targetCoords,
        zoom: 14.5,
        essential: true,
        duration: 1500,
      });
    }
  };

  // ─── 2. Configuración de ECharts Bar Canvas para IANC de Sectores (R5) ───
  const barOption = useMemo(() => {
    if (!balance || !balance.sectores) return {};

    const nombres = balance.sectores.map((s) => s.nombre);
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const valores = balance.sectores.map((s) => s.ianc_pct);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: "#111827",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#F9FAFB",
          fontFamily: "var(--font-sans)",
          fontSize: 10,
        },
        formatter: "{b}: <b>{c}% IANC</b>",
      },
      grid: {
        top: 20,
        bottom: 25,
        left: 35,
        right: 15,
      },
      xAxis: {
        type: "category",
        data: nombres,
        axisLine: {
          lineStyle: { color: "rgba(255,255,255,0.08)" },
        },
        axisLabel: {
          color: "#9CA3AF",
          fontSize: 9,
          fontFamily: "var(--font-sans)",
        },
      },
      yAxis: {
        type: "value",
        max: 50,
        axisLine: { show: false },
        axisLabel: {
          color: "#9CA3AF",
          fontSize: 8,
          fontFamily: "var(--font-sans)",
          formatter: "{value}%",
        },
        splitLine: {
          show: true,
          lineStyle: { color: "rgba(255,255,255,0.04)" },
        },
      },
      series: [
        {
          data: balance.sectores.map((s) => ({
            value: s.ianc_pct,
            itemStyle: {
              // Verde si cumple (< 30%), Rojo si excede límite SSPD (> 30%)
              color: s.ianc_pct > 30 ? "#EF4444" : "#10B981",
            },
          })),
          type: "bar",
          barWidth: "45%",
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
          },
          markLine: {
            silent: true,
            symbol: "none",
            label: {
              position: "end",
              formatter: "Límite SSPD (30%)",
              color: "#EF4444",
              fontSize: 8,
            },
            data: [
              {
                yAxis: 30.0,
                lineStyle: {
                  color: "#EF4444",
                  type: "dashed",
                  width: 1.2,
                },
              },
            ],
          },
        },
      ],
    };
  }, [balance]);

  // ─── 3. Configuración de ECharts Line Canvas para Histórico del Municipio (R5) ───
  const trendOption = useMemo(() => {
    if (!balance || !balance.historico) return {};

    const reversedHist = [...balance.historico].reverse();
    const fechas = reversedHist.map((h) => {
      const date = new Date(h.timestamp);
      return `${date.getDate()}/${date.getMonth() + 1}`;
    });
    const iancValores = reversedHist.map((h) => h.ianc_pct);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: "#111827",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#F9FAFB",
          fontFamily: "var(--font-sans)",
          fontSize: 9,
        },
        formatter: "{b}: <b>{c}% IANC</b>",
      },
      grid: {
        top: 20,
        bottom: 25,
        left: 35,
        right: 15,
      },
      xAxis: {
        type: "category",
        data: fechas,
        axisLine: {
          lineStyle: { color: "rgba(255,255,255,0.08)" },
        },
        axisLabel: {
          color: "#9CA3AF",
          fontSize: 8,
          fontFamily: "var(--font-sans)",
          interval: Math.floor(fechas.length / 5), // Mostrar solo algunas marcas
        },
      },
      yAxis: {
        type: "value",
        min: 25,
        max: 35,
        axisLine: { show: false },
        axisLabel: {
          color: "#9CA3AF",
          fontSize: 8,
          fontFamily: "var(--font-sans)",
          formatter: "{value}%",
        },
        splitLine: {
          show: true,
          lineStyle: { color: "rgba(255,255,255,0.04)" },
        },
      },
      series: [
        {
          data: iancValores,
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: {
            color: "#06B6D4",
            width: 2.2,
          },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "rgba(6, 182, 212, 0.25)" },
              { offset: 1, color: "rgba(6, 182, 212, 0)" },
            ]),
          },
        },
      ],
    };
  }, [balance]);

  if (isLoading) {
    return (
      <div className="absolute top-[70px] left-[60px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl select-none">
        <div className="flex flex-col items-center gap-3">
          <div className="h-7 w-7 border-2 border-[#10B981] border-t-transparent rounded-full animate-spin"></div>
          <span className="text-xs text-[#9CA3AF] font-mono">Calculando balances de masa hidráulica Cereté...</span>
        </div>
      </div>
    );
  }

  if (error || !balance) {
    return (
      <div className="absolute top-[70px] left-[60px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl select-none">
        <div className="text-center p-6 flex flex-col items-center gap-2">
          <AlertTriangle className="h-10 w-10 text-[#EF4444] animate-bounce" />
          <span className="text-sm font-semibold text-[#F9FAFB]">Fallo en el servicio de Balance Hídrico</span>
          <span className="text-xs text-[#9CA3AF] max-w-sm">
            No se pudo estructurar el balance de caudales. Valida la disponibilidad del worker de Celery o la conexión al broker.
          </span>
        </div>
      </div>
    );
  }

  const ultimoReg = balance.ultimoRegistro;
  const iancGlobal = ultimoReg?.ianc_pct ?? 0;
  const esAlertaGlobal = iancGlobal > 30.0;

  return (
    <FloatingPanel
      title={`Cockpit de Pérdidas y Balance Hídrico — ${balance.municipio}`}
      width={1020}
      height={580}
      initialPosition={{ x: 60, y: 70 }}
      className="border-white/10"
    >
      <div className="flex flex-col gap-4 h-full select-none text-[#F9FAFB]">
        {/* 1. Fila Superior: Resumen de Indicadores Clave del Municipio */}
        <div className="grid grid-cols-4 gap-4">
          <div className="bg-[#0A0E1A]/40 border border-white/5 px-4 py-3 rounded-xl flex flex-col justify-center">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Caudal de Entrada</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold font-mono text-[#06B6D4]">{ultimoReg?.entrada_ls.toFixed(2)}</span>
              <span className="text-[10px] text-[#9CA3AF] font-semibold">L/s</span>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Suministro volumétrico total</span>
          </div>

          <div className="bg-[#0A0E1A]/40 border border-white/5 px-4 py-3 rounded-xl flex flex-col justify-center">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Volumen Facturado</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold font-mono text-[#10B981]">{ultimoReg?.facturado_ls.toFixed(2)}</span>
              <span className="text-[10px] text-[#9CA3AF] font-semibold">L/s</span>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Agua registrada comercialmente</span>
          </div>

          <div className="bg-[#0A0E1A]/40 border border-white/5 px-4 py-3 rounded-xl flex flex-col justify-center">
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Agua Perdida (Fugas/Robo)</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold font-mono text-[#EF4444]">{ultimoReg?.perdido_ls.toFixed(2)}</span>
              <span className="text-[10px] text-[#9CA3AF] font-semibold">L/s</span>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Pérdida física comercial estimada</span>
          </div>

          <div className={`border px-4 py-3 rounded-xl flex flex-col justify-center transition-colors ${
            esAlertaGlobal
              ? "bg-[#EF4444]/5 border-[#EF4444]/20"
              : "bg-[#10B981]/5 border-[#10B981]/20"
          }`}>
            <span className="text-[9px] font-bold text-[#9CA3AF] uppercase tracking-wider">Índice IANC Global</span>
            <div className="flex items-baseline justify-between mt-1">
              <div className="flex items-baseline gap-1">
                <span className={`text-xl font-bold font-mono ${esAlertaGlobal ? "text-[#EF4444]" : "text-[#10B981]"}`}>
                  {iancGlobal.toFixed(2)}%
                </span>
              </div>
              <div className="flex items-center">
                {esAlertaGlobal ? (
                  <span title="Excede límite SSPD (30%)">
                    <AlertTriangle className="h-4.5 w-4.5 text-[#EF4444] animate-pulse" />
                  </span>
                ) : (
                  <CheckCircle className="h-4.5 w-4.5 text-[#10B981]" />
                )}
              </div>
            </div>
            <span className="text-[8px] text-[#9CA3AF] mt-0.5">Límite regulador: Máximo 30.0%</span>
          </div>
        </div>

        {/* 2. Cuerpo Central: Tabla de Sectores (Izquierda) + Gráficos (Derecha) */}
        <div className="grid grid-cols-12 gap-4 flex-1 overflow-hidden">
          
          {/* Tabla de Sectores (55% de ancho) */}
          <div className="col-span-7 bg-[#0A0E1A]/20 border border-white/5 rounded-xl flex flex-col overflow-hidden">
            <div className="px-4 py-2.5 bg-[#0A0E1A]/40 border-b border-white/5 flex items-center justify-between">
              <span className="text-[9px] font-bold uppercase tracking-wider text-[#9CA3AF] flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-[#10B981]" />
                Desglose por Sector Hidráulico de Distribución
              </span>
              <span className="text-[9px] font-mono text-[#9CA3AF] bg-white/5 px-2 py-0.5 rounded">
                Última medición: {new Date(ultimoReg?.timestamp ?? "").toLocaleTimeString("es-CO")}
              </span>
            </div>
            
            <div className="flex-1 overflow-y-auto">
              <table className="w-full border-collapse text-left text-xs font-medium">
                <thead className="bg-[#0A0E1A]/10 border-b border-white/5 text-[10px] text-[#9CA3AF] font-bold uppercase tracking-wider select-none sticky top-0 bg-[#111827]">
                  <tr>
                    <th className="px-4 py-2">Sector</th>
                    <th className="px-3 py-2 text-right">Entrada (L/s)</th>
                    <th className="px-3 py-2 text-right">Facturado (L/s)</th>
                    <th className="px-3 py-2 text-right">Pérdidas (L/s)</th>
                    <th className="px-3 py-2 text-right">IANC</th>
                    <th className="px-4 py-2 text-center">SSPD</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5 font-mono">
                  {balance.sectores.map((sector) => (
                    <tr 
                      key={sector.id} 
                      onClick={() => centrarEnSector(sector.nombre)}
                      className="hover:bg-white/5 transition-colors cursor-pointer group"
                    >
                      <td className="px-4 py-2.5 font-sans font-semibold text-[#F9FAFB] group-hover:text-[#06B6D4]">
                        Sector {sector.nombre}
                      </td>
                      <td className="px-3 py-2.5 text-right">{sector.caudal_entrada_ls.toFixed(1)}</td>
                      <td className="px-3 py-2.5 text-right text-[#10B981]">{sector.caudal_facturado_ls.toFixed(1)}</td>
                      <td className="px-3 py-2.5 text-right text-[#EF4444]">{sector.caudal_perdido_ls.toFixed(1)}</td>
                      <td className={`px-3 py-2.5 text-right font-bold ${
                        sector.alerta_sspd ? "text-[#EF4444]" : "text-[#10B981]"
                      }`}>
                        {sector.ianc_pct.toFixed(1)}%
                      </td>
                      <td className="px-4 py-2.5 text-center">
                        <span className={`px-2 py-0.5 text-[8px] font-sans font-black tracking-wider uppercase rounded ${
                          sector.alerta_sspd
                            ? "bg-[#EF4444]/15 border border-[#EF4444]/30 text-[#EF4444] animate-pulse"
                            : "bg-[#10B981]/10 border border-[#10B981]/25 text-[#10B981]"
                        }`}>
                          {sector.alerta_sspd ? "Alerta" : "Normal"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Gráficos de ECharts (45% de ancho) */}
          <div className="col-span-5 flex flex-col gap-4 overflow-hidden">
            
            {/* Gráfico 1: Comparativa Sectorial de IANC */}
            <div className="flex-1 bg-[#0A0E1A]/20 border border-white/5 rounded-xl flex flex-col p-2 overflow-hidden">
              <span className="text-[9px] font-bold uppercase tracking-wider text-[#9CA3AF] px-2 pt-1 flex items-center gap-1.5 select-none">
                IANC por Sector Hidráulico (%)
              </span>
              <div className="flex-1 min-h-[120px]">
                <ReactEChartsCore
                  echarts={echarts}
                  option={barOption}
                  style={{ height: "100%", width: "100%" }}
                  opts={{ renderer: "canvas" }}
                />
              </div>
            </div>

            {/* Gráfico 2: Tendencia Histórica del Municipio */}
            <div className="flex-1 bg-[#0A0E1A]/20 border border-white/5 rounded-xl flex flex-col p-2 overflow-hidden">
              <span className="text-[9px] font-bold uppercase tracking-wider text-[#9CA3AF] px-2 pt-1 flex items-center gap-1.5 select-none">
                <TrendingUp className="h-3.5 w-3.5 text-[#06B6D4]" />
                Historial de Tendencia IANC - Últimos 24 Períodos
              </span>
              <div className="flex-1 min-h-[120px]">
                <ReactEChartsCore
                  echarts={echarts}
                  option={trendOption}
                  style={{ height: "100%", width: "100%" }}
                  opts={{ renderer: "canvas" }}
                />
              </div>
            </div>

          </div>

        </div>
      </div>
    </FloatingPanel>
  );
}
