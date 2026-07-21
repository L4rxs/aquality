// Vista comparativa de resultados: base vs escenario con ECharts Canvas (R3)
// Muestra gráfico de barras horizontales con semáforo de 4 categorías
// y resumen estadístico con KPIs de impacto

import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import { BarChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import type { EscenarioDetalle } from '@/types/hydraulic';

// Registrar componentes ECharts
echarts.use([BarChart, GridComponent, TooltipComponent, LegendComponent, CanvasRenderer]);

interface ComparisonViewProps {
  escenario: EscenarioDetalle;
}

export function ComparisonView({ escenario }: ComparisonViewProps) {
  const chartRef = useRef<HTMLDivElement>(null);
  const chartInstance = useRef<echarts.ECharts | null>(null);

  const resumen = escenario.resumen_resultados;

  useEffect(() => {
    if (!chartRef.current || !resumen) return;

    if (!chartInstance.current) {
      chartInstance.current = echarts.init(chartRef.current, undefined, {
        renderer: 'canvas',
      });
    }

    const chart = chartInstance.current;

    const option: echarts.EChartsCoreOption = {
      backgroundColor: 'transparent',
      grid: { top: 30, right: 30, bottom: 40, left: 120 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: 'var(--scada-bg-surface)',
        borderColor: 'var(--scada-border)',
        textStyle: { color: '#e3f2fd', fontSize: 12 },
      },
      xAxis: {
        type: 'value',
        name: 'Nodos',
        nameTextStyle: { color: '#546e7a', fontSize: 10 },
        axisLabel: { color: '#90caf9', fontSize: 10 },
        splitLine: { lineStyle: { color: 'rgba(79,195,247,0.08)' } },
      },
      yAxis: {
        type: 'category',
        data: [
          'Críticos (< -5 mca)',
          'Degradación leve',
          'Mejoran (> 0 mca)',
        ],
        axisLabel: { color: '#90caf9', fontSize: 11 },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      series: [
        {
          type: 'bar',
          data: [
            {
              value: resumen.nodos_criticos_rojo,
              itemStyle: { color: '#f44336' },
            },
            {
              value: resumen.nodos_leve_amarillo,
              itemStyle: { color: '#ff9800' },
            },
            {
              value: resumen.nodos_mejoran_verde,
              itemStyle: { color: '#4caf50' },
            },
          ],
          barWidth: 28,
          label: {
            show: true,
            position: 'right',
            color: '#e3f2fd',
            fontSize: 12,
            fontWeight: 'bold',
          },
        },
      ],
    };

    chart.setOption(option, true);

    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(chartRef.current);

    return () => resizeObserver.disconnect();
  }, [resumen]);

  useEffect(() => {
    return () => {
      chartInstance.current?.dispose();
      chartInstance.current = null;
    };
  }, []);

  if (!resumen) {
    return (
      <div className="flex items-center justify-center p-10">
        <span className="text-[13px] text-text-muted">
          Los resultados estarán disponibles cuando se complete la simulación
        </span>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3.5 mt-2">
      {/* KPIs de resumen */}
      <div className="grid grid-cols-4 gap-2.5">
        <KPICard
          label="Total Nodos"
          value={resumen.total_nodos}
          color="#4fc3f7"
        />
        <KPICard
          label="Mejoran"
          value={resumen.nodos_mejoran_verde}
          color="#4caf50"
        />
        <KPICard
          label="Degradación Leve"
          value={resumen.nodos_leve_amarillo}
          color="#ff9800"
        />
        <KPICard
          label="Críticos"
          value={resumen.nodos_criticos_rojo}
          color="#f44336"
        />
      </div>

      {/* Estadísticas delta */}
      <div className="flex justify-center gap-5 py-2">
        <StatItem label="Delta Mín" value={resumen.delta_min_mca} unit="mca" />
        <StatItem label="Delta Máx" value={resumen.delta_max_mca} unit="mca" />
        <StatItem label="Delta Prom" value={resumen.delta_promedio_mca} unit="mca" />
      </div>

      {/* Gráfico comparativo */}
      <div className="flex flex-col gap-1.5 p-3.5 bg-bg-surface rounded-md border border-border-default">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
          Distribución de Impacto por Categoría
        </span>
        <div ref={chartRef} className="w-full h-[220px]" />
      </div>

      {/* Notas del resultado */}
      {escenario.notas_resultado && (
        <div className="px-3 py-2.5 bg-cyan-500/10 rounded-md border-l-4 border-cyan-400">
          <span className="text-[11px] text-text-secondary">
            📋 {escenario.notas_resultado}
          </span>
        </div>
      )}
    </div>
  );
}

// ── Componentes auxiliares ───────────────────────────────────────────────

function KPICard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="flex flex-col items-center gap-1 py-3 px-2 bg-bg-surface rounded-md border border-border-default">
      <span 
        className="text-2xl font-bold font-mono"
        style={{ color }}
      >
        {value}
      </span>
      <span className="text-[10px] uppercase tracking-wider text-text-muted text-center leading-tight">
        {label}
      </span>
    </div>
  );
}

function StatItem({ label, value, unit }: { label: string; value: number | null; unit: string }) {
  return (
    <div className="flex flex-col items-center gap-0.5">
      <span className="text-[10px] uppercase text-text-muted">
        {label}
      </span>
      <span className="text-[13px] font-semibold font-mono text-text-primary">
        {value !== null ? `${value.toFixed(2)} ${unit}` : '—'}
      </span>
    </div>
  );
}
