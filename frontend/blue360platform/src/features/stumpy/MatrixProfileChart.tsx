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
  VisualMapComponent,
  MarkLineComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { format } from "date-fns";
import { es } from "date-fns/locale";
import { CHART_THEME } from "@/lib/echarts/theme";

// Registrar componentes obligatorios para cumplir con la regla R5 (Canvas Renderer)
echarts.use([
  TitleComponent,
  TooltipComponent,
  GridComponent,
  DataZoomComponent,
  VisualMapComponent,
  MarkLineComponent,
  LineChart,
  CanvasRenderer, // Renderer basado en GPU Canvas (NUNCA SVG)
]);

type MatrixProfileChartProps = {
  nodoId?: string;
};

// Gráfico de Matrix Profiles de alto rendimiento con 50,000+ puntos (R5)
export default function MatrixProfileChart({ nodoId = "N-101" }: MatrixProfileChartProps) {
  
  // Generar 50K puntos de simulación en vivo de forma matemática ( Matrix Profile 24h )
  const data = useMemo(() => {
    console.log(`[BLUE360] Generando serie temporal de Matrix Profile para ${nodoId} (50,000 puntos)...`);
    const points: [number, number][] = [];
    
    // Iniciar desde la medianoche de hoy
    const baseTime = new Date().setHours(0, 0, 0, 0);
    let currentScore = 1.1;

    for (let i = 0; i < 50000; i++) {
      const t = baseTime + i * 1728; // Muestras cada 1.728 segundos (~24 horas totales)
      
      // Ruido browniano con retorno a la media
      // eslint-disable-next-line react-hooks/purity
      const noise = (Math.random() - 0.5) * 0.22;
      currentScore = currentScore * 0.992 + 1.1 * 0.008 + noise;
      
      // Ondulación cíclica del flujo
      currentScore += Math.sin(i * 0.03) * 0.04;

      // Inyección de anomalías transitorias correspondientes al nodo seleccionado
      if (nodoId === "N-101" && i > 6700 && i < 6850) {
        // Anomalía 1 (03:13 am) - Presión baja severa
        currentScore += Math.sin((i - 6700) * 0.02) * 7.6;
      } else if (nodoId === "N-120" && i > 26500 && i < 26650) {
        // Anomalía 2 (12:43 pm) - Rotura probable
        currentScore += Math.sin((i - 26500) * 0.02) * 8.2;
      } else if (nodoId === "N-145" && i > 38500 && i < 38650) {
        // Anomalía 3 (06:30 pm) - Demanda atípica
        currentScore += Math.sin((i - 38500) * 0.02) * 3.7;
      } else if (i > 15000 && i < 15120) {
        // Anomalía genérica 4 (fondo)
        currentScore += Math.sin((i - 15000) * 0.025) * 2.8;
      }

      const score = Math.max(Math.min(currentScore, 10.0), 0.0);
      points.push([t, parseFloat(score.toFixed(3))]);
    }
    
    console.log("[BLUE360] Generación de 50K puntos completada.");
    return points;
  }, [nodoId]);

  // Configuración de ECharts
  const option = useMemo(() => {
    return {
      title: {
        text: `Puntaje de anomalía · ${nodoId}`,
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
        top: 25,
        bottom: 55,
        left: 35,
        right: 15,
        containLabel: false,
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
          const item = params[0];
          const date = new Date(item.value[0]);
          const timestamp = format(date, "HH:mm:ss", { locale: es });
          return `Hora: <b>${timestamp}</b><br/>Puntaje: <b style="color: ${item.color}">${item.value[1].toFixed(2)}</b>`;
        },
        axisPointer: {
          type: "cross",
          label: {
            show: false,
          },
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
          lineStyle: {
            color: "rgba(255,255,255,0.08)",
          },
        },
        axisLabel: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
          formatter: (value: number) => {
            return format(new Date(value), "HH:mm");
          },
        },
        splitLine: {
          show: true,
          lineStyle: {
            color: "rgba(255,255,255,0.03)",
          },
        },
      },
      yAxis: {
        type: "value",
        min: 0,
        max: 10,
        axisLine: {
          show: false,
        },
        axisLabel: {
          color: "#A8AFB7",
          fontSize: 12,
          fontFamily: "var(--font-sans)",
        },
        splitLine: {
          show: true,
          lineStyle: {
            color: "rgba(255,255,255,0.04)",
          },
        },
      },
      // visualMap (R13): Mapeo semáforo para resaltar anomalías críticas
      visualMap: {
        show: false,
        pieces: [
          { gt: 0, lte: 3, color: "#A8AFB7" },    // Normal (< 3)
          { gt: 3, lte: 6, color: "#F2B233" },    // Warning (3 - 6)
          { gt: 6, color: "#FF4D4D" },           // Alarma (> 6)
        ],
        outOfRange: {
          color: "#868E97",
        },
      },
      // markLine: Umbrales visuales horizontales para destacar alertas
      series: [
        {
          name: "Puntaje de anomalía",
          type: "line",
          showSymbol: false,
          data: data,
          hoverAnimation: false,
          lineStyle: {
            width: 1.2,
          },
          sampling: "lttb", // Algoritmo LTTB de submuestreo de alta fidelidad para 50K
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            label: {
              position: "end",
              fontSize: 12,
              fontWeight: "bold",
              fontFamily: "var(--font-sans)",
            },
            data: [
              {
                yAxis: 3,
                name: "WARN",
                lineStyle: { color: "rgba(245, 158, 11, 0.45)", type: "dashed" },
                label: { color: "#F2B233", formatter: "UMBRAL ADVERTENCIA" },
              },
              {
                yAxis: 6,
                name: "ALARM",
                lineStyle: { color: "rgba(239, 68, 68, 0.5)", type: "dashed" },
                label: { color: "#FF4D4D", formatter: "UMBRAL CRÍTICO" },
              },
            ],
          },
        },
      ],
      // dataZoom (R13): Herramienta de paneo y zoom interactiva
      dataZoom: [
        {
          type: "inside",
          throttle: 50,
        },
        {
          type: "slider",
          bottom: 5,
          height: 12,
          backgroundColor: "rgba(255,255,255,0.01)",
          borderColor: "rgba(255,255,255,0.05)",
          fillerColor: "rgba(143,184,222, 0.12)",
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
  }, [data, nodoId]);

  return (
    <div className="w-full h-full p-2 relative overflow-hidden flex flex-col justify-between">
      {/* Canvas chart container */}
      <div className="flex-1 w-full min-h-[180px]">
        <ReactEChartsCore theme={CHART_THEME}
          echarts={echarts}
          option={option}
          style={{ height: "100%", width: "100%" }}
          opts={{ renderer: "canvas" }} // R5: Forzar motor de renderizado Canvas en GPU
        />
      </div>
    </div>
  );
}
