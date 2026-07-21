import React from "react";
import ReactECharts from "echarts-for-react";
import type { PrediccionDemanda, TelemetriaFusion } from "src/types/hydraulic";

interface ForecastChartProps {
  forecast?: PrediccionDemanda | null;
  telemetry?: TelemetriaFusion[] | null;
  height?: number;
  mode: "forecast" | "telemetry";
}

export function ScadaChart({ forecast, telemetry, height = 220, mode }: ForecastChartProps) {
  if (mode === "forecast" && !forecast) {
    return <div className="text-slate-400 text-xs text-center py-8">Sin datos de predicción</div>;
  }
  if (mode === "telemetry" && (!telemetry || telemetry.length === 0)) {
    return <div className="text-slate-400 text-xs text-center py-8">Sin datos de telemetría</div>;
  }

  // ── Mode 1: Forecast N-HiTS (Light Modern Theme) ───────────────────────────
  if (mode === "forecast" && forecast) {
    const historicoData = forecast.historico.map((p) => [p.timestamp, p.demanda_ls]);
    const prediccionData = forecast.prediccion.map((p) => [p.timestamp, p.demanda_pred_ls]);
    const icLowerData = forecast.prediccion.map((p) => [p.timestamp, p.lower_ic]);
    const icUpperData = forecast.prediccion.map((p) => [p.timestamp, p.upper_ic]);

    const option = {
      backgroundColor: "transparent",
      grid: { top: 35, right: 15, bottom: 45, left: 55 },
      legend: {
        top: 0,
        right: 10,
        textStyle: { color: "#475569", fontSize: 10, fontFamily: "Inter, sans-serif" },
        itemWidth: 12,
        itemHeight: 2,
        data: ["Histórico", "Predicción", "IC 95%"],
      },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#ffffff",
        borderColor: "#e2e8f0",
        borderWidth: 1,
        shadowBlur: 4,
        shadowColor: "rgba(0, 0, 0, 0.05)",
        textStyle: { color: "#0f172a", fontSize: 11, fontFamily: "Inter, sans-serif" },
        formatter: (params: any) => {
          if (!params.length) return "";
          const date = new Date(params[0].value[0]);
          const timeStr = date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "medium" });
          let html = `<div class="font-bold text-slate-800 text-xs mb-1" style="font-family:Inter">${timeStr}</div>`;
          params.forEach((item: any) => {
            html += `
              <div class="flex items-center gap-2 text-xs" style="font-family:Inter; display: flex; align-items: center; gap: 6px; margin-top: 2px;">
                <span class="w-2 h-2 rounded-full" style="display:inline-block; width:8px; height:8px; border-radius:50%; background:${item.color}"></span>
                <span class="text-slate-500">${item.seriesName}:</span>
                <strong class="text-slate-800">${Number(item.value[1]).toFixed(3)} L/s</strong>
              </div>`;
          });
          return html;
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: {
          color: "#475569",
          fontSize: 9,
          fontFamily: "Inter, sans-serif",
          formatter: (value: number) => {
            const d = new Date(value);
            return `${d.getDate()}/${d.getMonth() + 1}\n${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
          },
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        name: "Caudal (L/s)",
        nameTextStyle: { color: "#64748b", fontSize: 9, fontFamily: "Inter, sans-serif" },
        axisLine: { show: false },
        axisLabel: { color: "#475569", fontSize: 9, fontFamily: "Inter, sans-serif" },
        splitLine: { lineStyle: { color: "#f1f5f9" } },
      },
      series: [
        {
          name: "IC 95%",
          type: "line",
          data: icLowerData,
          lineStyle: { opacity: 0 },
          symbol: "none",
          stack: "ic",
          areaStyle: { opacity: 0 },
        },
        {
          name: "IC 95%",
          type: "line",
          data: icUpperData,
          lineStyle: { opacity: 0 },
          symbol: "none",
          stack: "ic",
          areaStyle: { color: "rgba(148, 163, 184, 0.1)" },
        },
        {
          name: "Histórico",
          type: "line",
          data: historicoData,
          smooth: true,
          symbol: "none",
          lineStyle: { width: 1.5, color: "#0ea5e9" },
          areaStyle: {
            color: {
              type: "linear",
              x: 0, y: 0, x2: 0, y2: 1,
              colorStops: [
                { offset: 0, color: "rgba(14, 165, 233, 0.1)" },
                { offset: 1, color: "rgba(14, 165, 233, 0.01)" },
              ],
            },
          },
        },
        {
          name: "Predicción",
          type: "line",
          data: prediccionData,
          smooth: true,
          symbol: "none",
          lineStyle: { width: 1.5, color: "#10b981", type: "dashed" },
        },
      ],
    };

    return <ReactECharts option={option} style={{ height }} opts={{ renderer: "canvas" }} />;
  }

  // ── Mode 2: Live SCADA Telemetry (Light Modern Theme) ──────────────────────
  if (mode === "telemetry" && telemetry) {
    const presionMedida = telemetry.map((p) => [p.timestamp, p.presion_medida]);
    const presionSimulada = telemetry.map((p) => [p.timestamp, p.presion_simulada]);

    const option = {
      backgroundColor: "transparent",
      grid: { top: 35, right: 15, bottom: 45, left: 55 },
      legend: {
        top: 0,
        right: 10,
        textStyle: { color: "#475569", fontSize: 10, fontFamily: "Inter, sans-serif" },
        itemWidth: 12,
        itemHeight: 2,
        data: ["Medida (SCADA)", "Simulada (Gemelo)"],
      },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#ffffff",
        borderColor: "#e2e8f0",
        borderWidth: 1,
        shadowBlur: 4,
        shadowColor: "rgba(0, 0, 0, 0.05)",
        textStyle: { color: "#0f172a", fontSize: 11, fontFamily: "Inter, sans-serif" },
        formatter: (params: any) => {
          if (!params.length) return "";
          const date = new Date(params[0].value[0]);
          const timeStr = date.toLocaleString("es-CO", { dateStyle: "short", timeStyle: "medium" });
          let html = `<div class="font-bold text-slate-800 text-xs mb-1" style="font-family:Inter">${timeStr}</div>`;
          params.forEach((item: any) => {
            html += `
              <div class="flex items-center gap-2 text-xs" style="font-family:Inter; display: flex; align-items: center; gap: 6px; margin-top: 2px;">
                <span class="w-2 h-2 rounded-full" style="display:inline-block; width:8px; height:8px; border-radius:50%; background:${item.color}"></span>
                <span class="text-slate-500">${item.seriesName}:</span>
                <strong class="text-slate-800">${item.value[1] !== null ? Number(item.value[1]).toFixed(2) : "N/D"} mca</strong>
              </div>`;
          });
          return html;
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: "#cbd5e1" } },
        axisLabel: {
          color: "#475569",
          fontSize: 9,
          fontFamily: "Inter, sans-serif",
          formatter: (value: number) => {
            const d = new Date(value);
            return `${d.getDate()}/${d.getMonth() + 1}\n${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
          },
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        name: "Presión (mca)",
        nameTextStyle: { color: "#64748b", fontSize: 9, fontFamily: "Inter, sans-serif" },
        axisLine: { show: false },
        axisLabel: { color: "#475569", fontSize: 9, fontFamily: "Inter, sans-serif" },
        splitLine: { lineStyle: { color: "#f1f5f9" } },
      },
      series: [
        {
          name: "Medida (SCADA)",
          type: "line",
          data: presionMedida,
          smooth: true,
          symbol: "circle",
          symbolSize: 4,
          lineStyle: { width: 2, color: "#10b981" },
          itemStyle: { color: "#10b981" },
        },
        {
          name: "Simulada (Gemelo)",
          type: "line",
          data: presionSimulada,
          smooth: true,
          symbol: "none",
          lineStyle: { width: 1.5, color: "#f59e0b", type: "dashed" },
        },
      ],
    };

    return <ReactECharts option={option} style={{ height }} opts={{ renderer: "canvas" }} />;
  }

  return null;
}
