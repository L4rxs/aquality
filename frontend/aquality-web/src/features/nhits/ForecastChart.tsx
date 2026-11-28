// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo } from "react";
import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  TitleComponent,
  TooltipComponent,
  GridComponent,
  DataZoomComponent,
  MarkLineComponent,
  LegendComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { HistoricoPoint, PrediccionPoint } from "@/hooks/useForecast";
import { CHART_THEME } from "@/lib/echarts/theme";
import { fmtDateTime, fmtDiaMes } from "@/lib/format";

// Registrar componentes para cumplir estrictamente con la regla R5 (Canvas Renderer)
echarts.use([
  TitleComponent,
  TooltipComponent,
  GridComponent,
  DataZoomComponent,
  MarkLineComponent,
  LegendComponent,
  LineChart,
  CanvasRenderer, // Renderer basado en GPU Canvas
]);

type ForecastChartProps = {
  historico: HistoricoPoint[];
  prediccion: PrediccionPoint[];
  nodoId: string;
};

export default function ForecastChart({ historico, prediccion, nodoId }: ForecastChartProps) {
  
  // Transformar datos a series de tiempo de ECharts
  const seriesData = useMemo(() => {
    // 1. Histórico
    const histData = historico.map((pt) => [
      new Date(pt.timestamp).getTime(),
      pt.demanda_ls,
    ]);

    // 2. Predicción
    const predData = prediccion.map((pt) => [
      new Date(pt.timestamp).getTime(),
      pt.demanda_pred_ls,
    ]);

    // Para suavizar y conectar el histórico con la predicción, insertamos el último punto histórico al inicio
    if (historico.length > 0 && prediccion.length > 0) {
      const lastHist = historico[historico.length - 1];
      predData.unshift([
        new Date(lastHist.timestamp).getTime(),
        lastHist.demanda_ls,
      ]);
    }

    // 3-4. Banda del intervalo de confianza: solo con IC reales del modelo
    //      (el backend actual no los entrega → la banda no se dibuja).
    const conIC = prediccion.filter(
      (pt): pt is typeof pt & { lower_ic: number; upper_ic: number } =>
        pt.lower_ic != null && pt.upper_ic != null
    );
    const icLowerData = conIC.map((pt) => [new Date(pt.timestamp).getTime(), pt.lower_ic]);
    const icDiffData = conIC.map((pt) => [
      new Date(pt.timestamp).getTime(),
      parseFloat((pt.upper_ic - pt.lower_ic).toFixed(3)),
    ]);

    // Insertar punto de conexión con ancho 0 en el "presente" para que la banda inicie perfectamente
    if (historico.length > 0 && conIC.length > 0) {
      const lastHist = historico[historico.length - 1];
      const t = new Date(lastHist.timestamp).getTime();
      icLowerData.unshift([t, lastHist.demanda_ls]);
      icDiffData.unshift([t, 0]);
    }

    // Timestamp del "presente" (transición de histórico a predicción)
    const presentTimestamp = historico.length > 0
      ? new Date(historico[historico.length - 1].timestamp).getTime()
      : new Date().getTime();

    return { histData, predData, icLowerData, icDiffData, presentTimestamp };
  }, [historico, prediccion]);

  // Configuración de ECharts
  const option = useMemo(() => {
    const { histData, predData, icLowerData, icDiffData, presentTimestamp } = seriesData;

    return {
      title: {
        text: predData.length > 0 ? `N-HiTS — Nodo ${nodoId}` : `Demanda del nodo ${nodoId}`,
        left: "center",
        textStyle: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
          fontWeight: "bold",
        },
        top: 0,
      },
      backgroundColor: "transparent",
      grid: {
        top: 30,
        bottom: 50,
        left: 40,
        right: 15,
        containLabel: false,
      },
      legend: {
        show: true,
        top: 15,
        left: "center",
        itemWidth: 12,
        itemHeight: 8,
        textStyle: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
        // Solo se listan las series que realmente tienen datos
        data: [
          "Demanda simulada (48 h)",
          ...(predData.length > 0 ? ["Predicción N-HiTS (24h)"] : []),
          ...(icLowerData.length > 0 ? ["Intervalo Confianza (95%)"] : []),
        ],
      },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#1B1E21",
        borderColor: "rgba(255,255,255,0.08)",
        borderWidth: 1,
        textStyle: {
          color: "#E8EAEC",
          fontFamily: "var(--tabular-nums)",
          fontSize: 12,
        },
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        formatter: (params: any) => {
          let timestamp = "";
          let histVal = "N/A";
          let predVal = "N/A";
          let lowerVal = "N/A";
          let upperVal = "N/A";

          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          params.forEach((item: any) => {
            timestamp = fmtDateTime(new Date(item.value[0]).toISOString());

            if (item.seriesName === "Demanda simulada (48 h)") {
              histVal = `<b>${item.value[1].toFixed(2)} L/s</b>`;
            } else if (item.seriesName === "Predicción N-HiTS (24h)") {
              predVal = `<b>${item.value[1].toFixed(2)} L/s</b>`;
            } else if (item.seriesName === "lower_ic_series") {
              lowerVal = item.value[1].toFixed(2);
            } else if (item.seriesName === "Intervalo Confianza (95%)") {
              // El valor acumulado en el stack es lower_ic + diff = upper_ic
              // item.value[1] es la diferencia, y necesitamos reconstruir upper_ic
              const lower = parseFloat(lowerVal) || 0;
              const diff = item.value[1] || 0;
              upperVal = (lower + diff).toFixed(2);
            }
          });

          let html = `<span style="color:#A8AFB7; font-size:9px;">Fecha: ${timestamp}</span><br/>`;
          if (histVal !== "N/A") {
            html += `<span style="color:#8FB8DE;">● Histórico: ${histVal}</span><br/>`;
          }
          if (predVal !== "N/A" && params.length > 1) {
            html += `<span style="color:#F2B233;">● Predicción: ${predVal}</span><br/>`;
            if (lowerVal !== "N/A" && upperVal !== "N/A") {
              html += `<span style="color:rgba(245,158,11,0.7); font-size:9px;">● Rango IC 95%: [${lowerVal} - ${upperVal}] L/s</span>`;
            }
          }
          return html;
        },
        axisPointer: {
          type: "cross",
          label: { show: false },
          lineStyle: {
            color: "rgba(255,255,255,0.15)",
            type: "dashed",
          },
        },
      },
      xAxis: {
        type: "time",
        boundaryGap: false,
        axisLine: {
          lineStyle: { color: "rgba(255,255,255,0.08)" },
        },
        axisLabel: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
          formatter: (value: number) => {
            return fmtDiaMes(value);
          },
        },
        splitLine: {
          show: true,
          lineStyle: { color: "rgba(255,255,255,0.03)" },
        },
      },
      yAxis: {
        type: "value",
        name: "Caudal (L/s)",
        nameTextStyle: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
        axisLine: { show: false },
        axisLabel: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
        splitLine: {
          show: true,
          lineStyle: { color: "rgba(255,255,255,0.04)" },
        },
      },
      series: [
        // 1. Serie: Histórico (Línea Azul)
        {
          name: "Demanda simulada (48 h)",
          type: "line",
          showSymbol: false,
          data: histData,
          hoverAnimation: false,
          sampling: "lttb",
          lineStyle: {
            color: "#8FB8DE",
            width: 1.5,
          },
        },
        // 2. Serie: Predicción (Línea Naranja Punteada)
        {
          name: "Predicción N-HiTS (24h)",
          type: "line",
          showSymbol: false,
          data: predData,
          hoverAnimation: false,
          lineStyle: {
            color: "#F2B233",
            width: 2.0,
            type: "dashed", // Línea naranja punteada
          },
          // MarkLine vertical en el timestamp del "Presente"
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            label: {
              position: "end",
              fontSize: 12,
              fontWeight: "bold",
              color: "#A8AFB7",
              formatter: "PRESENTE",
            },
            data: [
              {
                xAxis: presentTimestamp,
                lineStyle: {
                  color: "rgba(107, 114, 128, 0.75)",
                  type: "dashed",
                  width: 1.2,
                },
              },
            ],
          },
        },
        // 3. Serie: lower_ic (Invisible, sirve como base de apilamiento para la sombra)
        {
          name: "lower_ic_series",
          type: "line",
          showSymbol: false,
          data: icLowerData,
          hoverAnimation: false,
          stack: "confidence-band",
          lineStyle: {
            width: 0,
            opacity: 0,
          },
        },
        // 4. Serie: upper_ic (Diferencia pintada con área translúcida naranja)
        {
          name: "Intervalo Confianza (95%)",
          type: "line",
          showSymbol: false,
          data: icDiffData,
          hoverAnimation: false,
          stack: "confidence-band",
          lineStyle: {
            width: 0,
            opacity: 0,
          },
          areaStyle: {
            color: "rgba(245, 158, 11, 0.15)", // IC 95% área ámbar translúcido
          },
        },
      ],
      // dataZoom (R13): Zoom y Paneo interactivo
      dataZoom: [
        {
          type: "inside",
          throttle: 50,
          // Enfocar por defecto en los últimos 2 días históricos + predicción (para ver detalles al cargar)
          startValue: new Date().getTime() - 48 * 3600 * 1000,
          endValue: new Date().getTime() + 24 * 3600 * 1000,
        },
        {
          type: "slider",
          bottom: 0,
          height: 12,
          backgroundColor: "rgba(255,255,255,0.01)",
          borderColor: "rgba(255,255,255,0.05)",
          fillerColor: "rgba(59, 130, 246, 0.08)",
          handleIcon: "path://M10.7,11.9v-1.3H9.3v1.3c-4.9,0.3-8.8,4.4-8.8,9.4c0,5,3.9,9.1,8.8,9.4v1.3h1.3v-1.3c4.9-0.3,8.8-4.4,8.8-9.4C19.5,16.3,15.6,12.2,10.7,11.9z M13.3,24.4H6.7V23h6.7V24.4z M13.3,19.6H6.7v-1.4h6.7V19.6z",
          handleSize: "120%",
          handleStyle: {
            color: "#8FB8DE",
            shadowBlur: 3,
            shadowColor: "rgba(0,0,0,0.6)",
          },
          textStyle: {
            color: "#A8AFB7",
            fontSize: 12,
            fontFamily: "var(--font-sans)",
          },
        },
      ],
    };
  }, [seriesData, nodoId]);

  return (
    <div className="w-full h-full p-1 relative overflow-hidden flex flex-col justify-between">
      <div className="flex-1 w-full min-h-[220px]">
        <ReactEChartsCore theme={CHART_THEME}
          echarts={echarts}
          option={option}
          style={{ height: "100%", width: "100%" }}
          opts={{ renderer: "canvas" }} // R5: GPU Canvas Renderer (NUNCA SVG)
        />
      </div>
    </div>
  );
}
