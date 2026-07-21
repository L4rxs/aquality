// Vista comparativa de resultados: base vs escenario con ECharts Canvas (R3)
// Muestra gráfico de barras horizontales con semáforo de 4 categorías
// y resumen estadístico con KPIs de impacto

import { useEffect, useRef } from 'react';
import * as echarts from 'echarts/core';
import { BarChart } from 'echarts/charts';
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { Text } from '@itwin/itwinui-react';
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
      <div style={emptyStyle}>
        <Text style={{ color: 'var(--scada-text-muted)', fontSize: 13 }}>
          Los resultados estarán disponibles cuando se complete la simulación
        </Text>
      </div>
    );
  }

  return (
    <div style={containerStyle}>
      {/* KPIs de resumen */}
      <div style={kpiRowStyle}>
        <KPICard
          label="Total Nodos"
          value={resumen.total_nodos}
          color="var(--scada-accent)"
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
      <div style={statsRowStyle}>
        <StatItem label="Delta Mín" value={resumen.delta_min_mca} unit="mca" />
        <StatItem label="Delta Máx" value={resumen.delta_max_mca} unit="mca" />
        <StatItem label="Delta Prom" value={resumen.delta_promedio_mca} unit="mca" />
      </div>

      {/* Gráfico comparativo */}
      <div style={chartContainerStyle}>
        <Text style={sectionLabelStyle}>
          Distribución de Impacto por Categoría
        </Text>
        <div ref={chartRef} style={{ width: '100%', height: 220 }} />
      </div>

      {/* Notas del resultado */}
      {escenario.notas_resultado && (
        <div style={notasStyle}>
          <Text style={{ fontSize: 11, color: 'var(--scada-text-secondary)' }}>
            📋 {escenario.notas_resultado}
          </Text>
        </div>
      )}
    </div>
  );
}

// ── Componentes auxiliares ───────────────────────────────────────────────

function KPICard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div style={kpiCardStyle}>
      <Text style={{ fontSize: 24, fontWeight: 700, color, fontVariantNumeric: 'tabular-nums' }}>
        {value}
      </Text>
      <Text style={{ fontSize: 10, color: 'var(--scada-text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>
        {label}
      </Text>
    </div>
  );
}

function StatItem({ label, value, unit }: { label: string; value: number | null; unit: string }) {
  return (
    <div style={statItemStyle}>
      <Text style={{ fontSize: 10, color: 'var(--scada-text-muted)', textTransform: 'uppercase' }}>
        {label}
      </Text>
      <Text style={{ fontSize: 13, fontWeight: 600, fontFamily: 'var(--scada-font-mono)', color: 'var(--scada-text-primary)' }}>
        {value !== null ? `${value.toFixed(2)} ${unit}` : '—'}
      </Text>
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const containerStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 14,
};

const kpiRowStyle: React.CSSProperties = {
  display: 'grid',
  gridTemplateColumns: 'repeat(4, 1fr)',
  gap: 10,
};

const kpiCardStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'center',
  gap: 4,
  padding: '12px 8px',
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
};

const statsRowStyle: React.CSSProperties = {
  display: 'flex',
  gap: 20,
  justifyContent: 'center',
  padding: '8px 0',
};

const statItemStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  alignItems: 'center',
  gap: 2,
};

const chartContainerStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 6,
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  padding: '12px 16px',
};

const sectionLabelStyle: React.CSSProperties = {
  fontSize: 11,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
};

const notasStyle: React.CSSProperties = {
  padding: '10px 12px',
  backgroundColor: 'rgba(79,195,247,0.06)',
  borderRadius: 4,
  borderLeft: '3px solid var(--scada-accent)',
};

const emptyStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  padding: 40,
};
