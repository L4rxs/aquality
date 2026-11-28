// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo } from "react";
import ModulePanel, { ModulePanelSkeleton, ModulePanelMessage } from "@/components/layout/ModulePanel";
import { useBalanceHidrico } from "@/hooks/useBalanceHidrico";
import { useCodigoMunicipio, useRedes } from "@/hooks/useRedes";
import { describeApiError } from "@/lib/api/errors";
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
import { CHART_THEME } from "@/lib/echarts/theme";
import { fmtDiaMes, fmtFechaHoraCompleta } from "@/lib/format";

// Registrar componentes ECharts Canvas (R5: CanvasRenderer obligatorio, aceleración GPU)
echarts.use([GridComponent, TooltipComponent, BarChart, LineChart, CanvasRenderer]);

// Dimensiones SCADA premium: 1020px de ancho y 580px de alto, flotante (R13, R15)
export default function BalanceDashboard() {
  const { activeMunicipioId } = useUIStore();
  const municipioCodigo = useCodigoMunicipio(activeMunicipioId);
  const { data: redes } = useRedes();
  const nombreRed = redes?.find((r) => r.codigo === municipioCodigo)?.nombre ?? municipioCodigo ?? "";
  const { data: balance, isLoading, error } = useBalanceHidrico(municipioCodigo);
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
        backgroundColor: "#1B1E21",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#E8EAEC",
          fontFamily: "var(--font-sans)",
          fontSize: 12,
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
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
      },
      yAxis: {
        type: "value",
        max: 50,
        axisLine: { show: false },
        axisLabel: {
          color: "#A8AFB7",
          fontSize: 12,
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
              color: s.ianc_pct > 30 ? "#FF4D4D" : "#A8AFB7",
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
              color: "#FF4D4D",
              fontSize: 12,
            },
            data: [
              {
                yAxis: 30.0,
                lineStyle: {
                  color: "#FF4D4D",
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
      return fmtDiaMes(h.timestamp);
    });
    const iancValores = reversedHist.map((h) => h.ianc_pct);

    return {
      backgroundColor: "transparent",
      tooltip: {
        trigger: "axis",
        backgroundColor: "#1B1E21",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#E8EAEC",
          fontFamily: "var(--font-sans)",
          fontSize: 12,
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
          color: "#A8AFB7",
          fontSize: 12,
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
          color: "#A8AFB7",
          fontSize: 12,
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
            color: "#8FB8DE",
            width: 2.2,
          },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "rgba(143,184,222, 0.25)" },
              { offset: 1, color: "rgba(143,184,222, 0)" },
            ]),
          },
        },
      ],
    };
  }, [balance]);

  if (isLoading) {
    return <ModulePanelSkeleton width={1020} />;
  }

  if (error || !balance) {
    return (
      <ModulePanelMessage
        width={1020}
        title="No se pudo cargar el balance hídrico"
        message={error ? describeApiError(error) : "No hay una red seleccionada."}
      />
    );
  }

  if (!balance.ultimoRegistro) {
    return (
      <ModulePanelMessage
        width={1020}
        title="Sin datos reales disponibles aún"
        message="El servidor todavía no ha calculado ningún balance hídrico para esta red."
      />
    );
  }

  const ultimoReg = balance.ultimoRegistro;
  const iancGlobal = ultimoReg?.ianc_pct ?? 0;
  const esAlertaGlobal = iancGlobal > 30.0;

  return (
    <ModulePanel
      title={`Balance hídrico · ${nombreRed || balance.municipio}`}
      width={1020}
      height={580}
      initialPosition={{ x: 60, y: 70 }}
      className="border-fg/10"
    >
      <div className="flex flex-col gap-4 h-full select-none text-fg">
        {/* 1. Fila Superior: Resumen de Indicadores Clave del Municipio */}
        <div className="grid grid-cols-4 gap-4">
          <div className="bg-surface-base/40 border border-fg/5 px-4 py-3 rounded-lg flex flex-col justify-center">
            <span className="text-xs font-bold text-fg-muted">Caudal de Entrada</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold tabular-nums text-steel">{ultimoReg?.entrada_ls.toFixed(2)}</span>
              <span className="text-xs text-fg-muted font-semibold">L/s</span>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Suministro volumétrico total</span>
          </div>

          <div className="bg-surface-base/40 border border-fg/5 px-4 py-3 rounded-lg flex flex-col justify-center">
            <span className="text-xs font-bold text-fg-muted">Volumen Facturado</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold tabular-nums text-fg">{ultimoReg?.facturado_ls.toFixed(2)}</span>
              <span className="text-xs text-fg-muted font-semibold">L/s</span>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Agua registrada comercialmente</span>
          </div>

          <div className="bg-surface-base/40 border border-fg/5 px-4 py-3 rounded-lg flex flex-col justify-center">
            <span className="text-xs font-bold text-fg-muted">Agua Perdida (Fugas/Robo)</span>
            <div className="flex items-baseline gap-1 mt-1">
              <span className="text-xl font-bold tabular-nums text-status-alarm">{ultimoReg?.perdido_ls.toFixed(2)}</span>
              <span className="text-xs text-fg-muted font-semibold">L/s</span>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Pérdida física comercial estimada</span>
          </div>

          <div className={`border px-4 py-3 rounded-lg flex flex-col justify-center transition-colors ${
            esAlertaGlobal
              ? "bg-status-alarm/5 border-status-alarm/20"
              : "bg-fg/5 border-line-strong"
          }`}>
            <span className="text-xs font-bold text-fg-muted">Índice IANC Global</span>
            <div className="flex items-baseline justify-between mt-1">
              <div className="flex items-baseline gap-1">
                <span className={`text-xl font-bold tabular-nums ${esAlertaGlobal ? "text-status-alarm" : "text-fg"}`}>
                  {iancGlobal.toFixed(2)}%
                </span>
              </div>
              <div className="flex items-center">
                {esAlertaGlobal ? (
                  <span title="Excede límite SSPD (30%)">
                    <AlertTriangle className="h-4.5 w-4.5 text-status-alarm animate-pulse" />
                  </span>
                ) : (
                  <CheckCircle className="h-4.5 w-4.5 text-fg" />
                )}
              </div>
            </div>
            <span className="text-xs text-fg-muted mt-0.5">Límite regulador: Máximo 30.0%</span>
          </div>
        </div>

        {/* 2. Cuerpo Central: Tabla de Sectores (Izquierda) + Gráficos (Derecha) */}
        <div className="grid grid-cols-12 gap-4 flex-1 overflow-hidden">
          
          {/* Tabla de Sectores (55% de ancho) */}
          <div className="col-span-7 bg-surface-base/20 border border-fg/5 rounded-lg flex flex-col overflow-hidden">
            <div className="px-4 py-2.5 bg-surface-base/40 border-b border-fg/5 flex items-center justify-between">
              <span className="text-xs font-bold text-fg-muted flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-fg" />
                Desglose por Sector Hidráulico de Distribución
              </span>
              <span className="text-xs tabular-nums text-fg-muted bg-fg/5 px-2 py-0.5 rounded">
                Última medición: {ultimoReg?.timestamp ? fmtFechaHoraCompleta(ultimoReg.timestamp) : "sin registro"}
              </span>
            </div>
            
            <div className="flex-1 overflow-y-auto">
              <table className="w-full border-collapse text-left text-xs font-medium">
                <thead className="bg-surface-base/10 border-b border-fg/5 text-xs text-fg-muted font-bold select-none sticky top-0 bg-surface-card">
                  <tr>
                    <th className="px-4 py-2">Sector</th>
                    <th className="px-3 py-2 text-right">Entrada (L/s)</th>
                    <th className="px-3 py-2 text-right">Facturado (L/s)</th>
                    <th className="px-3 py-2 text-right">Pérdidas (L/s)</th>
                    <th className="px-3 py-2 text-right">IANC</th>
                    <th className="px-4 py-2 text-center">SSPD</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-fg/5 tabular-nums">
                  {balance.sectores.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-4 py-6 text-center text-xs text-fg-muted font-sans">
                        Sin sectorización real: la red no tiene distritos hidrométricos (DMA) ni
                        macromedición por sector. El IANC mostrado es global y se estima desde la
                        simulación, no desde macromedición vs. facturación.
                      </td>
                    </tr>
                  )}
                  {balance.sectores.map((sector) => (
                    <tr 
                      key={sector.id} 
                      onClick={() => centrarEnSector(sector.nombre)}
                      className="hover:bg-fg/5 transition-colors cursor-pointer group"
                    >
                      <td className="px-4 py-2.5 font-sans font-semibold text-fg group-hover:text-steel">
                        Sector {sector.nombre}
                      </td>
                      <td className="px-3 py-2.5 text-right">{sector.caudal_entrada_ls.toFixed(1)}</td>
                      <td className="px-3 py-2.5 text-right text-fg">{sector.caudal_facturado_ls.toFixed(1)}</td>
                      <td className="px-3 py-2.5 text-right text-status-alarm">{sector.caudal_perdido_ls.toFixed(1)}</td>
                      <td className={`px-3 py-2.5 text-right font-bold ${
                        sector.alerta_sspd ? "text-status-alarm" : "text-fg"
                      }`}>
                        {sector.ianc_pct.toFixed(1)}%
                      </td>
                      <td className="px-4 py-2.5 text-center">
                        <span className={`px-2 py-0.5 text-xs font-sans font-black   rounded ${
                          sector.alerta_sspd
                            ? "bg-status-alarm/15 border border-status-alarm/30 text-status-alarm animate-pulse"
                            : "bg-fg/10 border border-line-strong text-fg"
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
            <div className="flex-1 bg-surface-base/20 border border-fg/5 rounded-lg flex flex-col p-2 overflow-hidden">
              <span className="text-xs font-bold text-fg-muted px-2 pt-1 flex items-center gap-1.5 select-none">
                IANC por Sector Hidráulico (%)
              </span>
              <div className="flex-1 min-h-[120px]">
                <ReactEChartsCore theme={CHART_THEME}
                  echarts={echarts}
                  option={barOption}
                  style={{ height: "100%", width: "100%" }}
                  opts={{ renderer: "canvas" }}
                />
              </div>
            </div>

            {/* Gráfico 2: Tendencia Histórica del Municipio */}
            <div className="flex-1 bg-surface-base/20 border border-fg/5 rounded-lg flex flex-col p-2 overflow-hidden">
              <span className="text-xs font-bold text-fg-muted px-2 pt-1 flex items-center gap-1.5 select-none">
                <TrendingUp className="h-3.5 w-3.5 text-steel" />
                Historial de Tendencia IANC - Últimos 24 Períodos
              </span>
              <div className="flex-1 min-h-[120px]">
                <ReactEChartsCore theme={CHART_THEME}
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
    </ModulePanel>
  );
}
