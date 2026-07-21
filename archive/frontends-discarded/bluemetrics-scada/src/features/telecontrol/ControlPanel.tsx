// Panel principal de Telecontrol SCADA (Sprint 4)
// Integra WebSocket, lista de comandos, y controles de válvulas
// Implementa flujo de aprobación/rechazo tras simulación

import { useState, useEffect, useCallback } from 'react';
import { Text, Badge } from '@itwin/itwinui-react';
import { useWebSocket } from '@/hooks/useWebSocket';
import { ValveControl } from './ValveControl';
import { listarComandos, aprobarComando, rechazarComando } from '@/lib/api/endpoints';
import type { ComandoScada } from '@/types/hydraulic';

const ESTADO_CONFIG: Record<string, { label: string; color: string }> = {
  pendiente_simulacion: { label: 'Simulando...', color: 'var(--scada-warning)' },
  simulacion_exitosa: { label: 'Aprobación Req.', color: 'var(--scada-info)' },
  simulacion_fallida: { label: 'Fallo Sim.', color: 'var(--scada-alarm)' },
  pendiente_aprobacion: { label: 'Pendiente', color: 'var(--scada-info)' },
  aprobado: { label: 'Aprobado', color: 'var(--scada-normal)' },
  ejecutado: { label: 'Ejecutado', color: '#4caf50' },
  rechazado: { label: 'Rechazado', color: 'var(--scada-alarm)' },
  rollback: { label: 'Rollback', color: '#ff9800' },
};

export function ControlPanel() {
  const { isConnected, lastMessage, error: wsError } = useWebSocket();
  const [comandos, setComandos] = useState<ComandoScada[]>([]);
  const [loading, setLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  // Válvulas de ejemplo (en producción se filtraría desde la BD o selección del mapa)
  const valves = [
    { id: 'V-12', estado: 'open' as const },
    { id: 'V-45', estado: 'closed' as const },
  ];

  const fetchComandos = useCallback(async () => {
    try {
      const data = await listarComandos('cerete');
      setComandos(data);
    } catch (err) {
      console.error('[SCADA] Error cargando comandos:', err);
    }
  }, []);

  useEffect(() => {
    fetchComandos();
  }, [fetchComandos]);

  // Actualizar lista cuando el WS notifica cambios
  useEffect(() => {
    if (lastMessage) {
      fetchComandos();
    }
  }, [lastMessage, fetchComandos]);

  const handleAprobar = async (id: number) => {
    setLoading(true);
    setActionError(null);
    try {
      await aprobarComando(id);
      await fetchComandos();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Error aprobando comando');
    } finally {
      setLoading(false);
    }
  };

  const handleRechazar = async (id: number) => {
    const motivo = prompt('Motivo de rechazo:');
    if (!motivo || motivo.length < 5) {
      alert('Motivo requerido (>5 caracteres)');
      return;
    }

    setLoading(true);
    setActionError(null);
    try {
      await rechazarComando(id, motivo);
      await fetchComandos();
    } catch (err) {
      setActionError(err instanceof Error ? err.message : 'Error rechazando comando');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={panelStyle}>
      {/* Header */}
      <div style={headerStyle}>
        <Text style={titleStyle}>Tele-Control SCADA</Text>
        <div style={wsStatusStyle}>
          <span style={{ ...dotStyle, backgroundColor: isConnected ? '#4caf50' : '#f44336' }} />
          <Text style={{ fontSize: 11, color: 'var(--scada-text-muted)', textTransform: 'uppercase' }}>
            {isConnected ? 'WS Conectado' : 'WS Desconectado'}
          </Text>
        </div>
      </div>

      {(wsError || actionError) && (
        <div style={errorBannerStyle}>
          <Text style={{ fontSize: 12, color: 'var(--scada-alarm)' }}>
            {wsError || actionError}
          </Text>
        </div>
      )}

      {/* Contenido principal en dos columnas */}
      <div className="scada-scrollable" style={contentStyle}>
        {/* Columna Izquierda: Válvulas */}
        <div style={columnStyle}>
          <Text style={sectionTitleStyle}>Control de Válvulas</Text>
          <div style={valveListStyle}>
            {valves.map((v) => (
              <ValveControl
                key={v.id}
                valvulaId={v.id}
                estadoActual={v.estado}
                onOperateStart={() => console.log('Iniciando...', v.id)}
                onOperateSuccess={() => fetchComandos()}
              />
            ))}
          </div>
        </div>

        {/* Columna Derecha: Historial y Aprobaciones */}
        <div style={columnStyle}>
          <div style={sectionHeaderStyle}>
            <Text style={sectionTitleStyle}>Cola de Comandos</Text>
            <button onClick={fetchComandos} style={refreshButtonStyle} title="Actualizar">
              ↻
            </button>
          </div>

          <div style={commandListStyle}>
            {comandos.length === 0 ? (
              <Text style={{ color: 'var(--scada-text-muted)', fontSize: 12, padding: 20, textAlign: 'center' }}>
                No hay comandos recientes
              </Text>
            ) : (
              comandos.map((cmd) => (
                <div key={cmd.id} style={{
                  ...commandCardStyle,
                  borderColor: cmd.riesgo_alto ? 'var(--scada-alarm)' : 'var(--scada-border)'
                }}>
                  <div style={cmdHeaderStyle}>
                    <Text style={{ fontSize: 13, fontWeight: 600, fontFamily: 'var(--scada-font-mono)' }}>
                      #{cmd.id} {cmd.valvula_id} → {cmd.estado_solicitado.toUpperCase()}
                    </Text>
                    <Badge style={{ backgroundColor: ESTADO_CONFIG[cmd.estado]?.color, color: '#fff', fontSize: 9 }}>
                      {ESTADO_CONFIG[cmd.estado]?.label ?? cmd.estado}
                    </Badge>
                  </div>

                  {/* Resultados de Simulación */}
                  {cmd.simulacion_previa && (
                    <div style={simResultStyle}>
                      <Text style={{ fontSize: 11, color: 'var(--scada-text-secondary)', marginBottom: 4 }}>
                        Resultados de Simulación Previa:
                      </Text>
                      <div style={statsGridStyle}>
                        <div style={statItemStyle}>
                          <span style={statLabelStyle}>Nodos Afectados</span>
                          <span style={statValueStyle}>{cmd.simulacion_previa.nodos_afectados}</span>
                        </div>
                        <div style={statItemStyle}>
                          <span style={statLabelStyle}>Nodos Críticos</span>
                          <span style={{ ...statValueStyle, color: cmd.simulacion_previa.nodos_criticos > 0 ? 'var(--scada-alarm)' : 'inherit' }}>
                            {cmd.simulacion_previa.nodos_criticos}
                          </span>
                        </div>
                        <div style={statItemStyle}>
                          <span style={statLabelStyle}>Delta Max</span>
                          <span style={{ ...statValueStyle, color: cmd.riesgo_alto ? 'var(--scada-alarm)' : 'inherit' }}>
                            {cmd.simulacion_previa.delta_min_mca.toFixed(2)} mca
                          </span>
                        </div>
                      </div>
                    </div>
                  )}

                  {cmd.motivo_rechazo && (
                    <Text style={{ fontSize: 11, color: 'var(--scada-alarm)', marginTop: 8 }}>
                      Motivo: {cmd.motivo_rechazo}
                    </Text>
                  )}

                  {/* Acciones de Aprobación */}
                  {cmd.estado === 'simulacion_exitosa' && (
                    <div style={cmdActionsStyle}>
                      <button
                        onClick={() => handleRechazar(cmd.id)}
                        disabled={loading}
                        style={{ ...actionBtnStyle, color: 'var(--scada-alarm)', borderColor: 'var(--scada-border)' }}
                      >
                        Rechazar
                      </button>
                      <button
                        onClick={() => handleAprobar(cmd.id)}
                        disabled={loading}
                        style={{ ...actionBtnStyle, backgroundColor: '#4caf50', color: '#fff', border: 'none' }}
                      >
                        {loading ? '...' : 'Aprobar y Ejecutar'}
                      </button>
                    </div>
                  )}
                  
                  <Text style={{ fontSize: 10, color: 'var(--scada-text-muted)', marginTop: 8 }}>
                    Creado: {new Date(cmd.creado_en).toLocaleString('es-CO')}
                  </Text>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const panelStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  height: '100%',
  padding: 16,
  gap: 16,
};

const headerStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  flexShrink: 0,
};

const titleStyle: React.CSSProperties = {
  fontSize: 16,
  fontWeight: 700,
  color: 'var(--scada-text-primary)',
};

const wsStatusStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 6,
  padding: '4px 8px',
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 12,
  border: '1px solid var(--scada-border)',
};

const dotStyle: React.CSSProperties = {
  width: 8,
  height: 8,
  borderRadius: '50%',
};

const errorBannerStyle: React.CSSProperties = {
  padding: 10,
  backgroundColor: 'rgba(244, 67, 54, 0.1)',
  borderRadius: 4,
  borderLeft: '3px solid var(--scada-alarm)',
};

const contentStyle: React.CSSProperties = {
  display: 'grid',
  gridTemplateColumns: '1fr 1fr',
  gap: 20,
  flex: 1,
  overflowY: 'auto',
  alignItems: 'start',
};

const columnStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 12,
};

const sectionHeaderStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
};

const sectionTitleStyle: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
};

const refreshButtonStyle: React.CSSProperties = {
  background: 'none',
  border: '1px solid var(--scada-border)',
  color: 'var(--scada-text-muted)',
  borderRadius: 4,
  cursor: 'pointer',
  padding: '2px 6px',
};

const valveListStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 10,
};

const commandListStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 10,
};

const commandCardStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  padding: 12,
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  borderLeftWidth: 3,
};

const cmdHeaderStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  marginBottom: 8,
};

const simResultStyle: React.CSSProperties = {
  padding: 8,
  backgroundColor: 'rgba(79, 195, 247, 0.05)',
  borderRadius: 4,
  marginTop: 4,
};

const statsGridStyle: React.CSSProperties = {
  display: 'grid',
  gridTemplateColumns: 'repeat(3, 1fr)',
  gap: 8,
};

const statItemStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
};

const statLabelStyle: React.CSSProperties = {
  fontSize: 9,
  color: 'var(--scada-text-muted)',
  textTransform: 'uppercase',
};

const statValueStyle: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 600,
  color: 'var(--scada-text-primary)',
};

const cmdActionsStyle: React.CSSProperties = {
  display: 'flex',
  gap: 8,
  marginTop: 12,
};

const actionBtnStyle: React.CSSProperties = {
  flex: 1,
  padding: '6px 10px',
  borderRadius: 4,
  fontSize: 11,
  fontWeight: 600,
  cursor: 'pointer',
  background: 'transparent',
  fontFamily: 'var(--scada-font-family)',
};
