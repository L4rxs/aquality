import { useState, useEffect } from 'react';
import { useAnomalias } from '@/lib/api/hooks/useInteligencia';
import { Surface, Flex, Text, Table } from '@itwin/itwinui-react';
import { PageLayout } from '@itwin/itwinui-layouts-react';
import { Brain, AlertTriangle, Activity, CheckCircle2 } from 'lucide-react';
import { ResponsiveContainer, LineChart, Line, YAxis, Tooltip, AreaChart, Area } from 'recharts';

// Mock data para las gráficas tipo Grafana
const generateHealthData = () => Array.from({ length: 20 }, (_, i) => ({ time: i, value: 90 + Math.random() * 10 }));
const generateLeakProbData = () => Array.from({ length: 20 }, (_, i) => ({ time: i, value: Math.random() * 5 }));

export function InteligenciaView() {
  const { data: anomalias, isLoading, error } = useAnomalias();
  const [healthData, setHealthData] = useState(generateHealthData());
  const [leakData, setLeakData] = useState(generateLeakProbData());

  // Simular streaming de datos
  useEffect(() => {
    const interval = setInterval(() => {
      setHealthData(prev => [...prev.slice(1), { time: prev[prev.length - 1].time + 1, value: 90 + Math.random() * 10 }]);
      setLeakData(prev => [...prev.slice(1), { time: prev[prev.length - 1].time + 1, value: Math.random() * 5 }]);
    }, 2000);
    return () => clearInterval(interval);
  }, []);

  const columns = [
    { Header: 'Nodo', accessor: 'nodo_id', Cell: ({ value }: any) => <code style={{ fontFamily: 'monospace', fontSize: '0.85rem' }}>{value}</code> },
    { Header: 'Tipo', accessor: 'tipo' },
    { 
      Header: 'Severidad', 
      accessor: 'severidad', 
      Cell: ({ value }: any) => {
        const color = value === 'alta' ? '#ef4444' : value === 'media' ? '#f59e0b' : '#3b82f6';
        return (
          <span style={{ 
            padding: '2px 10px', borderRadius: '12px', fontSize: '0.75rem', fontWeight: 600,
            background: `${color}18`, color 
          }}>
            {value}
          </span>
        );
      }
    },
    { Header: 'Score', accessor: 'score', Cell: ({ value }: any) => value?.toFixed(3) },
    { Header: 'Detectada', accessor: 'detectada_en', Cell: ({ value }: any) => new Date(value).toLocaleString('es-CO') },
  ];

  return (
    <PageLayout.Content padded>
      <PageLayout.TitleArea>
        <Text variant="headline">Inteligencia Predictiva</Text>
        <Text variant="leading" style={{ color: 'var(--iui-color-text-muted)' }}>
          Monitoreo IA en tiempo real (STUMPY + Isolation Forest)
        </Text>
      </PageLayout.TitleArea>

      <PageLayout.ToolsArea
        left={
          <Flex gap="s" alignItems="center">
            <Brain size={16} color="#8b5cf6" />
            <Text variant="small" style={{ color: 'var(--iui-color-text-muted)' }}>
              Motor AI: Online · Precision: 94.2%
            </Text>
          </Flex>
        }
      />

      {/* KPIs tipo Grafana */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '24px', marginBottom: '24px' }}>
        
        <Surface elevation={1} style={{ borderRadius: '8px', padding: '16px', display: 'flex', flexDirection: 'column', height: '160px' }}>
          <Flex justifyContent="space-between" alignItems="center" style={{ marginBottom: '16px' }}>
            <Flex alignItems="center" gap="s"><Activity size={18} color="#10b981" /><Text variant="subheading">System Health</Text></Flex>
            <Text variant="headline" style={{ color: '#10b981' }}>{healthData[healthData.length - 1].value.toFixed(1)}%</Text>
          </Flex>
          <div style={{ flex: 1, width: '100%' }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={healthData}>
                <defs>
                  <linearGradient id="colorHealth" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <YAxis domain={[80, 100]} hide />
                <Tooltip contentStyle={{ backgroundColor: '#1e293b', border: 'none', borderRadius: '8px' }} />
                <Area type="monotone" dataKey="value" stroke="#10b981" strokeWidth={2} fillOpacity={1} fill="url(#colorHealth)" isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Surface>

        <Surface elevation={1} style={{ borderRadius: '8px', padding: '16px', display: 'flex', flexDirection: 'column', height: '160px' }}>
          <Flex justifyContent="space-between" alignItems="center" style={{ marginBottom: '16px' }}>
            <Flex alignItems="center" gap="s"><AlertTriangle size={18} color="#f59e0b" /><Text variant="subheading">Probabilidad de Fugas</Text></Flex>
            <Text variant="headline" style={{ color: '#f59e0b' }}>{leakData[leakData.length - 1].value.toFixed(2)}%</Text>
          </Flex>
          <div style={{ flex: 1, width: '100%' }}>
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={leakData}>
                <YAxis domain={[0, 10]} hide />
                <Tooltip contentStyle={{ backgroundColor: '#1e293b', border: 'none', borderRadius: '8px' }} />
                <Line type="stepAfter" dataKey="value" stroke="#f59e0b" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Surface>

        <Surface elevation={1} style={{ borderRadius: '8px', padding: '16px', display: 'flex', flexDirection: 'column', height: '160px', backgroundColor: 'var(--iui-color-background-hover)' }}>
          <Flex alignItems="center" gap="s" style={{ marginBottom: '16px' }}>
            <CheckCircle2 size={18} color="#3b82f6" />
            <Text variant="subheading">Estado del Modelo (N-HiTS)</Text>
          </Flex>
          <Flex flexDirection="column" gap="xs" style={{ flex: 1, justifyContent: 'center' }}>
            <Flex justifyContent="space-between"><Text>Último Entrenamiento</Text><Text style={{ fontWeight: 'bold' }}>Hace 2h</Text></Flex>
            <Flex justifyContent="space-between"><Text>Épocas Completadas</Text><Text style={{ fontWeight: 'bold' }}>150/150</Text></Flex>
            <Flex justifyContent="space-between"><Text>Loss (MSE)</Text><Text style={{ fontWeight: 'bold', color: '#10b981' }}>0.0142</Text></Flex>
          </Flex>
        </Surface>

      </div>

      <Surface elevation={1} style={{ borderRadius: '8px', overflow: 'hidden', marginBottom: '24px' }}>
        <div style={{ padding: '16px 24px', borderBottom: '1px solid var(--iui-color-border)' }}>
          <Flex alignItems="center" gap="s">
            <AlertTriangle size={18} color="#ef4444" />
            <Text variant="subheading">Anomalías Detectadas (Isolation Forest)</Text>
          </Flex>
        </div>
        {isLoading ? (
          <div style={{ padding: '24px' }}><Text style={{ color: 'var(--iui-color-text-muted)' }}>Cargando anomalías...</Text></div>
        ) : error ? (
          <div style={{ padding: '24px' }}><Text style={{ color: '#ef4444' }}>Error cargando anomalías</Text></div>
        ) : anomalias && anomalias.length > 0 ? (
          <Table
            data={anomalias as any[]}
            columns={columns}
            emptyTableContent="Sin anomalías."
          />
        ) : (
          <div style={{ padding: '24px' }}>
            <Text style={{ color: 'var(--iui-color-text-muted)' }}>Sin anomalías detectadas ✓</Text>
          </div>
        )}
      </Surface>

    </PageLayout.Content>
  );
}
