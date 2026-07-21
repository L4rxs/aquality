// Gráfico de predicción N-HiTS — ECharts Canvas (R3)
// Muestra: histórico 7d + predicción 24h + intervalo de confianza 95%
// Tres series: línea azul (histórico), línea verde (predicción), área gris (IC)

import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  MarkAreaComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import type { PrediccionDemanda } from '@/types/hydraulic';

// Registrar componentes ECharts (tree-shaking)
echarts.use([
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  DataZoomComponent,
  MarkAreaComponent,
  CanvasRenderer,  // R3: Canvas SIEMPRE, NUNCA SVG
]);

interface ForecastChartProps {
  forecast: PrediccionDemanda;
  height?: number;
}

export function ForecastChart({ forecast, height = 320 }: ForecastChartProps) {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!chartRef.current) return;

    // Inicializar ECharts con Canvas renderer
    if (!chartInstance.current) {
      chartInstance.current = echarts.init(chartRef.current, undefined, {
        renderer: 'canvas',
      });
    }

    const chart = chartInstance.current;

    // Datos históricos (línea azul)
    const historicoData = forecast.historico.map((p) => [
      p.timestamp,
      p.demanda_ls,
    ]);

    // Datos de predicción (línea verde)
    const prediccionData = forecast.prediccion.map((p) => [
      p.timestamp,
      p.demanda_pred_ls,
    ]);

    // IC 95% — banda inferior y superior (área gris)
    const icLowerData = forecast.prediccion.map((p) => [
      p.timestamp,
      p.lower_ic,
    ]);

    const icUpperData = forecast.prediccion.map((p) => [
      p.timestamp,
      p.upper_ic,
    ]);

    const option: echarts.EChartsCoreOption = {
      backgroundColor: 'transparent',
      grid: {
        top: 40,
        right: 20,
        bottom: 60,
        left: 65,
      },
      legend: {
        top: 6,
        right: 16,
        textStyle: { color: '#90caf9', fontSize: 11 },
        itemWidth: 14,
        itemHeight: 2,
        data: ['Histórico', 'Predicción', 'IC 95%'],
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'var(--scada-bg-surface)',
        borderColor: 'var(--scada-border)',
        textStyle: { color: '#e3f2fd', fontSize: 12 },
        formatter: (params: unknown) => {
          const items = params as Array<{
            seriesName: string;
            value: [string, number];
            color: string;
          }>;
          if (!items.length) return '';
          const date = new Date(items[0].value[0]);
          const timeStr = date.toLocaleString('es-CO', {
            dateStyle: 'short',
            timeStyle: 'medium',
          });
          let html = `<div style="font-weight:600;margin-bottom:4px">${timeStr}</div>`;
          for (const item of items) {
            html += `
              <div style="display:flex;align-items:center;gap:6px">
                <span style="width:8px;height:8px;border-radius:50%;background:${item.color}"></span>
                ${item.seriesName}: <strong>${item.value[1].toFixed(3)} L/s</strong>
              </div>`;
          }
          return html;
        },
      },
      xAxis: {
        type: 'time',
        axisLine: { lineStyle: { color: 'rgba(79,195,247,0.2)' } },
        axisLabel: {
          color: '#90caf9',
          fontSize: 10,
          formatter: (value: number) => {
            const d = new Date(value);
            return `${d.getDate()}/${d.getMonth() + 1}\n${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
          },
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: 'value',
        name: 'Demanda (L/s)',
        nameTextStyle: { color: '#546e7a', fontSize: 10 },
        axisLine: { show: false },
        axisLabel: { color: '#90caf9', fontSize: 10 },
        splitLine: { lineStyle: { color: 'rgba(79,195,247,0.08)' } },
      },
      dataZoom: [
        {
          type: 'inside',
          xAxisIndex: 0,
        },
        {
          type: 'slider',
          xAxisIndex: 0,
          height: 20,
          bottom: 8,
          borderColor: 'rgba(79,195,247,0.15)',
          backgroundColor: 'rgba(10,22,40,0.6)',
          fillerColor: 'rgba(79,195,247,0.1)',
          handleStyle: { color: '#4fc3f7' },
          textStyle: { color: '#546e7a', fontSize: 10 },
        },
      ],
      series: [
        // IC 95% — banda inferior (invisible, base del área)
        {
          name: 'IC 95%',
          type: 'line',
          data: icLowerData,
          lineStyle: { opacity: 0 },
          symbol: 'none',
          stack: 'ic',
          areaStyle: { opacity: 0 },
        },
        // IC 95% — banda superior (área gris entre lower y upper)
        {
          name: 'IC 95%',
          type: 'line',
          data: icUpperData,
          lineStyle: { opacity: 0 },
          symbol: 'none',
          stack: 'ic',
          areaStyle: {
            color: 'rgba(158,158,158,0.12)',
          },
        },
        // Histórico (7 días)
        {
          name: 'Histórico',
          type: 'line',
          data: historicoData,
          smooth: true,
          symbol: 'none',
          lineStyle: { width: 2, color: '#4fc3f7' },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(79,195,247,0.12)' },
              { offset: 1, color: 'rgba(79,195,247,0.01)' },
            ]),
          },
          large: true,
          sampling: 'lttb',
        },
        // Predicción N-HiTS (24 horas)
        {
          name: 'Predicción',
          type: 'line',
          data: prediccionData,
          smooth: true,
          symbol: 'none',
          lineStyle: {
            width: 2,
            color: '#66bb6a',
            type: 'dashed',
          },
        },
      ],
    };

    chart.setOption(option, true);

    // Resize observer para responsive
    const resizeObserver = new ResizeObserver(() => {
      chart.resize();
    });
    resizeObserver.observe(chartRef.current);

    return () => {
      resizeObserver.disconnect();
    };
  }, [forecast]);

  // Limpiar instancia al desmontar
  useEffect(() => {
    return () => {
      chartInstance.current?.dispose();
      chartInstance.current = null;
    };
  }, []);

  return (
    <div
      ref={chartRef}
      style={{
        width: '100%',
        height,
        minHeight: 200,
      }}
    />
  );
}
