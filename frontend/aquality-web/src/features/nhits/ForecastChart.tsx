// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useThemeColors } from "@/lib/themeColors";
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
import { HistoryPoint, ForecastPoint } from "@/hooks/useForecast";
import { CHART_THEME } from "@/lib/echarts/theme";
import { fmtDateTime, fmtDayMonth } from "@/lib/format";

// Register components to comply strictly with rule R5 (Canvas renderer)
echarts.use([
  TitleComponent,
  TooltipComponent,
  GridComponent,
  DataZoomComponent,
  MarkLineComponent,
  LegendComponent,
  LineChart,
  CanvasRenderer, // GPU Canvas renderer
]);

type ForecastChartProps = {
  history: HistoryPoint[];
  prediction: ForecastPoint[];
  nodeId: string;
};

/** Point of a series in the chart balloon (ECharts, `trigger: "axis"`): [instant, value]. */
type AxisPoint = { seriesName?: string; value: [number | string, number] };

export default function ForecastChart({ history, prediction, nodeId }: ForecastChartProps) {
  const c = useThemeColors();
  
  // Transform the data into ECharts time series
  const seriesData = useMemo(() => {
    // 1. History
    const histData = history.map((pt) => [
      new Date(pt.timestamp).getTime(),
      pt.demand_ls,
    ]);

    // 2. Forecast
    const predData = prediction.map((pt) => [
      new Date(pt.timestamp).getTime(),
      pt.predicted_demand_ls,
    ]);

    // To smooth and join the history with the forecast, the last historical point is inserted at
    // the start
    if (history.length > 0 && prediction.length > 0) {
      const lastHist = history[history.length - 1];
      predData.unshift([
        new Date(lastHist.timestamp).getTime(),
        lastHist.demand_ls,
      ]);
    }

    // 3-4. Band of the confidence interval: only with a real CI from the model (the current backend
    // does not provide it → the band is not drawn).
    const withCI = prediction.filter(
      (pt): pt is typeof pt & { interval_lower: number; interval_upper: number } =>
        pt.interval_lower != null && pt.interval_upper != null
    );
    const icLowerData = withCI.map((pt) => [new Date(pt.timestamp).getTime(), pt.interval_lower]);
    const icDiffData = withCI.map((pt) => [
      new Date(pt.timestamp).getTime(),
      parseFloat((pt.interval_upper - pt.interval_lower).toFixed(3)),
    ]);

    // Insert a connection point of width 0 in the "present" so the band starts exactly there
    if (history.length > 0 && withCI.length > 0) {
      const lastHist = history[history.length - 1];
      const t = new Date(lastHist.timestamp).getTime();
      icLowerData.unshift([t, lastHist.demand_ls]);
      icDiffData.unshift([t, 0]);
    }

    // Timestamp of the "present" (transition from history to forecast)
    const presentTimestamp = history.length > 0
      ? new Date(history[history.length - 1].timestamp).getTime()
      : new Date().getTime();

    return { histData, predData, icLowerData, icDiffData, presentTimestamp };
  }, [history, prediction]);

  // ECharts configuration
  const option = useMemo(() => {
    const { histData, predData, icLowerData, icDiffData, presentTimestamp } = seriesData;

    return {
      title: {
        text: predData.length > 0 ? `N-HiTS — Nodo ${nodeId}` : `Demanda del nodo ${nodeId}`,
        left: "center",
        textStyle: {
          color: c.fgMuted,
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
          color: c.fgMuted,
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
        // Only the series that really have data are listed
        data: [
          "Demanda simulada (48 h)",
          ...(predData.length > 0 ? ["Predicción N-HiTS (24h)"] : []),
          ...(icLowerData.length > 0 ? ["Intervalo Confianza (95%)"] : []),
        ],
      },
      tooltip: {
        trigger: "axis",
        backgroundColor: c.surfaceRaised,
        borderColor: c.line,
        borderWidth: 1,
        textStyle: {
          color: c.fg,
          fontFamily: "var(--tabular-nums)",
          fontSize: 12,
        },
        formatter: (params: AxisPoint[]) => {
          let timestamp = "";
          let histVal = "N/A";
          let predVal = "N/A";
          let lowerVal = "N/A";
          let upperVal = "N/A";

          params.forEach((item) => {
            timestamp = fmtDateTime(new Date(item.value[0]).toISOString());

            if (item.seriesName === "Demanda simulada (48 h)") {
              histVal = `<b>${item.value[1].toFixed(2)} L/s</b>`;
            } else if (item.seriesName === "Predicción N-HiTS (24h)") {
              predVal = `<b>${item.value[1].toFixed(2)} L/s</b>`;
            } else if (item.seriesName === "interval_lower_series") {
              lowerVal = item.value[1].toFixed(2);
            } else if (item.seriesName === "Intervalo Confianza (95%)") {
              // The accumulated value in the stack is interval_lower + diff = interval_upper;
              // item.value[1] is the difference, and interval_upper has to be rebuilt
              const lower = parseFloat(lowerVal) || 0;
              const diff = item.value[1] || 0;
              upperVal = (lower + diff).toFixed(2);
            }
          });

          let html = `<span style="color:${c.fgMuted}; font-size:9px;">Fecha: ${timestamp}</span><br/>`;
          if (histVal !== "N/A") {
            html += `<span style="color:${c.fg};">● Histórico: ${histVal}</span><br/>`;
          }
          if (predVal !== "N/A" && params.length > 1) {
            html += `<span style="color:${c.dataAlt};">● Predicción: ${predVal}</span><br/>`;
            if (lowerVal !== "N/A" && upperVal !== "N/A") {
              html += `<span style="color:${c.fgMuted}; font-size:9px;">● Rango IC 95%: [${lowerVal} - ${upperVal}] L/s</span>`;
            }
          }
          return html;
        },
        axisPointer: {
          type: "cross",
          label: { show: false },
          lineStyle: {
            color: c.lineStrong,
            type: "dashed",
          },
        },
      },
      xAxis: {
        type: "time",
        boundaryGap: false,
        axisLine: {
          lineStyle: { color: c.line },
        },
        axisLabel: {
          color: c.fgMuted,
          fontSize: 12,
          fontFamily: "var(--font-sans)",
          formatter: (value: number) => {
            return fmtDayMonth(value);
          },
        },
        splitLine: {
          show: true,
          lineStyle: { color: c.line },
        },
      },
      yAxis: {
        type: "value",
        name: "Caudal (L/s)",
        nameTextStyle: {
          color: c.fgMuted,
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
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
        // 1. Series: history (main series, in fg)
        {
          name: "Demanda simulada (48 h)",
          type: "line",
          showSymbol: false,
          data: histData,
          hoverAnimation: false,
          sampling: "lttb",
          lineStyle: {
            color: c.fg,
            width: 1.5,
          },
        },
        // 2. Series: forecast (secondary, dotted data-alt)
        {
          name: "Predicción N-HiTS (24h)",
          type: "line",
          showSymbol: false,
          data: predData,
          hoverAnimation: false,
          lineStyle: {
            color: c.dataAlt,
            width: 2.0,
            type: "dashed",
          },
          // Vertical MarkLine at the timestamp of the "present"
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            label: {
              position: "end",
              fontSize: 12,
              fontWeight: "bold",
              color: c.fgMuted,
              formatter: "PRESENTE",
            },
            data: [
              {
                xAxis: presentTimestamp,
                lineStyle: {
                  color: c.fgSubtle,
                  type: "dashed",
                  width: 1.2,
                },
              },
            ],
          },
        },
        // 3. Series: interval_lower (invisible, the stacking base for the shade)
        {
          name: "interval_lower_series",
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
        // 4. Series: interval_upper (difference painted as a grey band)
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
            color: c.lineStrong, // 95% CI: grey band (DESIGN: band in line-strong)
            opacity: 0.35,
          },
        },
      ],
      // dataZoom (R13): interactive zoom and pan
      dataZoom: [
        {
          type: "inside",
          throttle: 50,
          // Focus by default on the last 2 historical days + forecast (to see details on load)
          startValue: new Date().getTime() - 48 * 3600 * 1000,
          endValue: new Date().getTime() + 24 * 3600 * 1000,
        },
        {
          type: "slider",
          bottom: 0,
          height: 12,
          backgroundColor: "transparent",
          borderColor: c.line,
          fillerColor: c.line,
          handleIcon: "path://M10.7,11.9v-1.3H9.3v1.3c-4.9,0.3-8.8,4.4-8.8,9.4c0,5,3.9,9.1,8.8,9.4v1.3h1.3v-1.3c4.9-0.3,8.8-4.4,8.8-9.4C19.5,16.3,15.6,12.2,10.7,11.9z M13.3,24.4H6.7V23h6.7V24.4z M13.3,19.6H6.7v-1.4h6.7V19.6z",
          handleSize: "120%",
          handleStyle: {
            color: c.fg,
            shadowBlur: 3,
            shadowColor: "rgba(0,0,0,0.6)",
          },
          textStyle: {
            color: c.fgMuted,
            fontSize: 12,
            fontFamily: "var(--font-sans)",
          },
        },
      ],
    };
  }, [seriesData, nodeId, c]);

  return (
    <div className="w-full h-full p-1 relative overflow-hidden flex flex-col justify-between">
      <div className="flex-1 w-full min-h-[220px]">
        <ReactEChartsCore theme={CHART_THEME}
          echarts={echarts}
          option={option}
          style={{ height: "100%", width: "100%" }}
          opts={{ renderer: "canvas" }} // R5: GPU canvas renderer (NEVER SVG)
        />
      </div>
    </div>
  );
}
