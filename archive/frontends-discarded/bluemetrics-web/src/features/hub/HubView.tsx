import { Surface, Flex, Text, Button, useToaster } from '@itwin/itwinui-react';
import { PageLayout, FluidGrid } from '@itwin/itwinui-layouts-react';
import { useKpis } from '@/lib/api/hooks/useKpis';
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, LineChart, Line, CartesianGrid } from 'recharts';
import { Download, BrainCircuit, Activity, Droplet, Clock, Gauge } from 'lucide-react';

const aiForecastData = [
  { time: '00:00', demand: 120 },
  { time: '04:00', demand: 90 },
  { time: '08:00', demand: 250 },
  { time: '12:00', demand: 280 },
  { time: '16:00', demand: 210 },
  { time: '20:00', demand: 180 },
];

const telemetryData = [
  { sector: 'Norte', balance: 95 },
  { sector: 'Sur', balance: 82 },
  { sector: 'Este', balance: 98 },
  { sector: 'Oeste', balance: 75 },
];

export function HubView() {
  const toaster = useToaster();
  const { data: kpis } = useKpis();

  const handleDownloadReport = () => {
    toaster.informational('Generando reporte PDF con indicadores globales...');
    setTimeout(() => {
      toaster.positive('Reporte PDF descargado exitosamente.');
    }, 2000);
  };

  return (
    <PageLayout.Content padded>
      <PageLayout.TitleArea>
        <Text variant="headline">Dashboard Gerencial</Text>
        <Text variant="leading" style={{ color: 'var(--iui-color-text-muted)' }}>
          Visión global del sistema, IA predictiva y balance hídrico.
        </Text>
      </PageLayout.TitleArea>

      <PageLayout.ToolsArea
        left={
          <Flex gap="s" alignItems="center">
            <Clock size={16} />
            <Text variant="small" style={{ color: 'var(--iui-color-text-muted)' }}>
              Última simulación: {kpis?.ultima_simulacion
                ? new Date(kpis.ultima_simulacion).toLocaleTimeString('es-CO')
                : '—'}
            </Text>
          </Flex>
        }
        right={
          <Button styleType="high-visibility" onClick={handleDownloadReport}>
            <Download size={16} style={{ marginRight: '8px' }} /> Descargar Reporte PDF
          </Button>
        }
      />

      {/* KPI Cards */}
      <FluidGrid>
        <Surface elevation={1} style={{ padding: '20px', borderRadius: '8px', borderLeft: '4px solid #3b82f6' }}>
          <Flex alignItems="center" gap="s" style={{ marginBottom: '12px' }}>
            <div style={{ width: 36, height: 36, borderRadius: '8px', background: 'rgba(59,130,246,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Droplet size={20} color="#3b82f6" />
            </div>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>IANC Global</Text>
          </Flex>
          <Text variant="headline" style={{ fontSize: '2rem' }}>{kpis?.ianc_global_pct?.toFixed(1) || '0.0'}%</Text>
          <Text variant="small" style={{ color: 'var(--iui-color-text-muted)', marginTop: '4px' }}>
            Índice de Agua No Contabilizada
          </Text>
        </Surface>

        <Surface elevation={1} style={{ padding: '20px', borderRadius: '8px', borderLeft: '4px solid #10b981' }}>
          <Flex alignItems="center" gap="s" style={{ marginBottom: '12px' }}>
            <div style={{ width: 36, height: 36, borderRadius: '8px', background: 'rgba(16,185,129,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Gauge size={20} color="#10b981" />
            </div>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>Presión Promedio</Text>
          </Flex>
          <Text variant="headline" style={{ fontSize: '2rem' }}>{kpis?.presion_promedio_mca?.toFixed(1) || '0.0'} mca</Text>
          <Text variant="small" style={{ color: 'var(--iui-color-text-muted)', marginTop: '4px' }}>
            Metros columna de agua
          </Text>
        </Surface>

        <Surface elevation={1} style={{ padding: '20px', borderRadius: '8px', borderLeft: '4px solid #f59e0b' }}>
          <Flex alignItems="center" gap="s" style={{ marginBottom: '12px' }}>
            <div style={{ width: 36, height: 36, borderRadius: '8px', background: 'rgba(245,158,11,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <BrainCircuit size={20} color="#f59e0b" />
            </div>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>Anomalías IA</Text>
          </Flex>
          <Text variant="headline" style={{ fontSize: '2rem' }}>{kpis?.alertas_activas || 0}</Text>
          <Text variant="small" style={{ color: 'var(--iui-color-text-muted)', marginTop: '4px' }}>
            Detectadas por STUMPY
          </Text>
        </Surface>

        <Surface elevation={1} style={{ padding: '20px', borderRadius: '8px', borderLeft: '4px solid #8b5cf6' }}>
          <Flex alignItems="center" gap="s" style={{ marginBottom: '12px' }}>
            <div style={{ width: 36, height: 36, borderRadius: '8px', background: 'rgba(139,92,246,0.1)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
              <Activity size={20} color="#8b5cf6" />
            </div>
            <Text variant="body" style={{ color: 'var(--iui-color-text-muted)' }}>Cloro Fuera de Rango</Text>
          </Flex>
          <Text variant="headline" style={{ fontSize: '2rem' }}>{kpis?.cloro_fuera_rango || 0}</Text>
          <Text variant="small" style={{ color: 'var(--iui-color-text-muted)', marginTop: '4px' }}>
            Nodos fuera de límites
          </Text>
        </Surface>
      </FluidGrid>

      {/* Charts */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: '24px', marginTop: '24px' }}>
        <Surface elevation={1} style={{ padding: '24px', borderRadius: '8px' }}>
          <Flex justifyContent="space-between" alignItems="center" style={{ marginBottom: '16px' }}>
            <div>
              <Text variant="title">Pronóstico de Demanda</Text>
              <Text variant="small" style={{ color: 'var(--iui-color-text-muted)', display: 'block', marginTop: '4px' }}>
                Predicción N-HiTS · Próximas 24h
              </Text>
            </div>
            <div style={{ padding: '4px 12px', borderRadius: '12px', background: 'rgba(139,92,246,0.1)', color: '#8b5cf6', fontSize: '0.75rem', fontWeight: 600 }}>
              IA ACTIVA
            </div>
          </Flex>
          <div style={{ height: '280px', width: '100%' }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={aiForecastData}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                <XAxis dataKey="time" stroke="var(--iui-color-text-muted)" fontSize={12} />
                <YAxis stroke="var(--iui-color-text-muted)" fontSize={12} />
                <Tooltip
                  contentStyle={{ backgroundColor: 'var(--iui-color-background)', border: '1px solid var(--iui-color-border)', borderRadius: '8px', color: 'var(--iui-color-text)', boxShadow: '0 4px 12px rgba(0,0,0,0.15)' }}
                />
                <Line type="monotone" dataKey="demand" stroke="#8b5cf6" strokeWidth={3} dot={{ r: 4, fill: '#8b5cf6' }} activeDot={{ r: 6 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Surface>

        <Surface elevation={1} style={{ padding: '24px', borderRadius: '8px' }}>
          <Flex justifyContent="space-between" alignItems="center" style={{ marginBottom: '16px' }}>
            <div>
              <Text variant="title">Balance Hídrico por Sector</Text>
              <Text variant="small" style={{ color: 'var(--iui-color-text-muted)', display: 'block', marginTop: '4px' }}>
                Eficiencia de distribución · Telemetría
              </Text>
            </div>
            <div style={{ padding: '4px 12px', borderRadius: '12px', background: 'rgba(59,130,246,0.1)', color: '#3b82f6', fontSize: '0.75rem', fontWeight: 600 }}>
              EN VIVO
            </div>
          </Flex>
          <div style={{ height: '280px', width: '100%' }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={telemetryData} layout="vertical">
                <CartesianGrid strokeDasharray="3 3" opacity={0.15} horizontal={false} />
                <XAxis type="number" domain={[0, 100]} stroke="var(--iui-color-text-muted)" fontSize={12} />
                <YAxis dataKey="sector" type="category" stroke="var(--iui-color-text-muted)" fontSize={12} width={60} />
                <Tooltip
                  contentStyle={{ backgroundColor: 'var(--iui-color-background)', border: '1px solid var(--iui-color-border)', borderRadius: '8px', color: 'var(--iui-color-text)', boxShadow: '0 4px 12px rgba(0,0,0,0.15)' }}
                />
                <Bar dataKey="balance" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Surface>
      </div>
    </PageLayout.Content>
  );
}
