// Gráfico Matrix Profile de STUMPY — ECharts Canvas (R3)
// Renderiza hasta 50K+ puntos sin lag usando Canvas renderer
// Muestra discord scores de anomalías con zoom/pan interactivo

import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import { LineChart } from 'echarts/charts';
import {
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  MarkLineComponent,
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import type { Alerta } from '@/types/hydraulic';

// Registrar sólo los componentes necesarios (tree-shaking para bundle size)
echarts.use([
  LineChart,
  GridComponent,
  TooltipComponent,
  DataZoomComponent,
  MarkLineComponent,
  CanvasRenderer,  // R3: Canvas SIEMPRE, NUNCA SVG
]);

interface MatrixProfileChartProps {
  alertas: Alerta[];
  height?: number;
  onPointClick?: (alerta: Alerta) => void;
}

export function MatrixProfileChart({
  alertas,
  height = 280,
  onPointClick,
}: MatrixProfileChartProps) {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!chartRef.current) return;

    // Inicializar ECharts con Canvas renderer (R3)
    if (!chartInstance.current) {
      chartInstance.current = echarts.init(chartRef.current, undefined, {
        renderer: 'canvas',
      });
      console.log('[SCADA] Matrix Profile chart inicializado (Canvas)');
    }

    const chart = chartInstance.current;

    // Preparar datos: timestamp vs discord_score
    const data = alertas.map((a) => [a.creada_en, a.discord_score]);

    // Calcular umbral de anomalía como percentil 90
    const scores = alertas.map((a) => a.discord_score).sort((a, b) => a - b);
    const threshold = scores.length > 0
      ? scores[Math.floor(scores.length * 0.9)]
      : 1;

    const option: echarts.EChartsCoreOption = {
      backgroundColor: 'transparent',
      grid: {
        top: 30,
        right: 16,
        bottom: 60,
        left: 60,
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'var(--scada-bg-surface)',
        borderColor: 'var(--scada-border)',
        textStyle: {
          color: '#e3f2fd',
          fontSize: 12,
        },
        formatter: (params: unknown) => {
          const p = (params as Array<{ value: [string, number] }>)[0];
          if (!p) return '';
          const date = new Date(p.value[0]);
          return `
            <div style="font-weight:600;margin-bottom:4px">
              ${date.toLocaleString('es-CO', { dateStyle: 'short', timeStyle: 'medium' })}
            </div>
            <div>Discord Score: <strong>${p.value[1].toFixed(3)}</strong></div>
          `;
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
            return `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`;
          },
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: 'value',
        name: 'Discord Score',
        nameTextStyle: { color: '#546e7a', fontSize: 10 },
        axisLine: { show: false },
        axisLabel: { color: '#90caf9', fontSize: 10 },
        splitLine: { lineStyle: { color: 'rgba(79,195,247,0.08)' } },
      },
      // Zoom interactivo para análisis de 50K+ puntos
      dataZoom: [
        {
          type: 'inside',
          xAxisIndex: 0,
          filterMode: 'none',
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
        {
          type: 'line',
          data,
          smooth: false,
          symbol: 'none',
          lineStyle: {
            width: 1.5,
            color: '#4fc3f7',
          },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(79,195,247,0.15)' },
              { offset: 1, color: 'rgba(79,195,247,0.02)' },
            ]),
          },
          // Línea de umbral de anomalía
          markLine: {
            silent: true,
            data: [
              {
                yAxis: threshold,
                lineStyle: {
                  color: '#f44336',
                  type: 'dashed',
                  width: 1,
                },
                label: {
                  formatter: 'Umbral',
                  color: '#f44336',
                  fontSize: 10,
                },
              },
            ],
          },
          // Optimización para grandes volúmenes de datos (50K+)
          large: true,
          largeThreshold: 5000,
          sampling: 'lttb',
        },
      ],
    };

    chart.setOption(option, true);

    // Click en punto del gráfico → buscar alerta más cercana
    chart.on('click', (params) => {
      if (params.componentType === 'series' && onPointClick && params.dataIndex !== undefined) {
        const alerta = alertas[params.dataIndex];
        if (alerta) {
          onPointClick(alerta);
        }
      }
    });

    // Resize observer para responsive
    const resizeObserver = new ResizeObserver(() => {
      chart.resize();
    });
    resizeObserver.observe(chartRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.off('click');
    };
  }, [alertas, onPointClick]);

  // Limpiar instancia de ECharts al desmontar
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
