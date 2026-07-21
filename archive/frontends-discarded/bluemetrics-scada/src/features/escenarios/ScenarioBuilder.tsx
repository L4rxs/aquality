// Constructor de escenarios What-If — flujo completo de 3 pasos
// Paso 1: Nombre + descripción + modificaciones
// Paso 2: Simulación con polling adaptativo y toasts de progreso
// Paso 3: Vista comparativa de resultados con gráfico ECharts

import { useState, useEffect, useCallback } from 'react';
import { Text, Badge } from '@itwin/itwinui-react';
import { useSimulacion } from '@/hooks/useSimulacion';
import { ModificationForm } from './ModificationForm';
import { ComparisonView } from './ComparisonView';
import type { Modificacion, Escenario } from '@/types/hydraulic';
import { MODIFICACION_TIPO_LABELS } from '@/types/hydraulic';

// Etiquetas de estado con colores
const ESTADO_CONFIG: Record<string, { label: string; color: string }> = {
  borrador: { label: 'Borrador', color: 'var(--scada-info)' },
  simulando: { label: 'Simulando...', color: 'var(--scada-warning)' },
  completado: { label: 'Completado', color: 'var(--scada-normal)' },
  error: { label: 'Error', color: 'var(--scada-alarm)' },
};

export function ScenarioBuilder() {
  const {
    phase,
    escenarios,
    activeEscenario,
    error,
    loadEscenarios,
    crear,
    simular,
    loadDetalle,
    reset,
  } = useSimulacion();

  // Estado del formulario de creación
  const [nombre, setNombre] = useState('');
  const [descripcion, setDescripcion] = useState('');
  const [modificaciones, setModificaciones] = useState<Modificacion[]>([]);
  const [activeTab, setActiveTab] = useState<'crear' | 'historial'>('crear');

  // Cargar escenarios al montar
  useEffect(() => {
    loadEscenarios();
  }, [loadEscenarios]);

  // Agregar modificación desde el formulario
  const handleAddMod = useCallback((mod: Modificacion) => {
    setModificaciones((prev) => [...prev, mod]);
  }, []);

  // Eliminar modificación por índice
  const handleRemoveMod = useCallback((index: number) => {
    setModificaciones((prev) => prev.filter((_, i) => i !== index));
  }, []);

  // Crear escenario + simular inmediatamente
  const handleCreateAndSimulate = useCallback(async () => {
    if (!nombre.trim() || modificaciones.length === 0) return;

    const escenarioId = await crear(nombre, descripcion, 'cerete', modificaciones);
    if (escenarioId) {
      await simular(escenarioId);
      // Limpiar formulario
      setNombre('');
      setDescripcion('');
      setModificaciones([]);
    }
  }, [nombre, descripcion, modificaciones, crear, simular]);

  // Ver resultados de un escenario existente
  const handleViewResults = useCallback(
    (escenario: Escenario) => {
      loadDetalle(escenario.id);
    },
    [loadDetalle]
  );

  // Mensaje de toast según fase
  const phaseMessage = (() => {
    switch (phase) {
      case 'creating': return '📝 Creando escenario...';
      case 'simulating': return '🚀 Encolando simulación...';
      case 'polling': return '⏳ Simulando modelo hidráulico... (polling cada 2-5s)';
      case 'completed': return '✅ Simulación completada';
      case 'error': return `❌ Error: ${error}`;
      default: return null;
    }
  })();

  return (
    <div style={builderStyle}>
      {/* Header */}
      <div style={headerStyle}>
        <Text style={titleStyle}>Escenarios What-If</Text>
        <div style={tabsStyle}>
          <button
            onClick={() => { setActiveTab('crear'); reset(); }}
            style={{
              ...tabStyle,
              borderBottom: activeTab === 'crear' ? '2px solid var(--scada-accent)' : '2px solid transparent',
              color: activeTab === 'crear' ? 'var(--scada-accent)' : 'var(--scada-text-muted)',
            }}
          >
            Crear Nuevo
          </button>
          <button
            onClick={() => setActiveTab('historial')}
            style={{
              ...tabStyle,
              borderBottom: activeTab === 'historial' ? '2px solid var(--scada-accent)' : '2px solid transparent',
              color: activeTab === 'historial' ? 'var(--scada-accent)' : 'var(--scada-text-muted)',
            }}
          >
            Historial ({escenarios.length})
          </button>
        </div>
      </div>

      {/* Toast de progreso */}
      {phaseMessage && (
        <div style={toastStyle}>
          <Text style={{ fontSize: 12, color: 'var(--scada-text-primary)' }}>
            {phaseMessage}
          </Text>
        </div>
      )}

      {/* Contenido principal */}
      <div className="scada-scrollable" style={contentStyle}>
        {/* Tab: Crear nuevo escenario */}
        {activeTab === 'crear' && phase !== 'completed' && (
          <div style={createFormStyle}>
            {/* Nombre y descripción */}
            <div style={fieldGroupStyle}>
              <div style={fieldStyle}>
                <label style={labelStyle}>Nombre del Escenario</label>
                <input
                  type="text"
                  value={nombre}
                  onChange={(e) => setNombre(e.target.value)}
                  placeholder="ej: Cerrar válvula V-12 del sector norte"
                  style={inputStyle}
                  disabled={phase !== 'idle' && phase !== 'error'}
                />
              </div>
              <div style={fieldStyle}>
                <label style={labelStyle}>Descripción (opcional)</label>
                <input
                  type="text"
                  value={descripcion}
                  onChange={(e) => setDescripcion(e.target.value)}
                  placeholder="Evaluar impacto de cerrar la válvula principal"
                  style={inputStyle}
                  disabled={phase !== 'idle' && phase !== 'error'}
                />
              </div>
            </div>

            {/* Formulario de modificación */}
            {(phase === 'idle' || phase === 'error') && (
              <ModificationForm onAdd={handleAddMod} />
            )}

            {/* Lista de modificaciones agregadas */}
            {modificaciones.length > 0 && (
              <div style={modListStyle}>
                <Text style={sectionLabelStyle}>
                  Modificaciones ({modificaciones.length})
                </Text>
                {modificaciones.map((mod, index) => (
                  <div key={index} style={modItemStyle}>
                    <div style={modInfoStyle}>
                      <Badge>{MODIFICACION_TIPO_LABELS[mod.tipo]}</Badge>
                      <Text style={{ fontSize: 12, fontFamily: 'var(--scada-font-mono)' }}>
                        {mod.elemento_id}
                      </Text>
                      {Object.keys(mod.parametros).length > 0 && (
                        <Text style={{ fontSize: 11, color: 'var(--scada-text-secondary)' }}>
                          {JSON.stringify(mod.parametros)}
                        </Text>
                      )}
                    </div>
                    <button
                      onClick={() => handleRemoveMod(index)}
                      style={removeButtonStyle}
                      title="Eliminar modificación"
                    >
                      ✕
                    </button>
                  </div>
                ))}
              </div>
            )}

            {/* Botón de crear + simular */}
            {(phase === 'idle' || phase === 'error') && (
              <button
                onClick={handleCreateAndSimulate}
                disabled={!nombre.trim() || modificaciones.length === 0}
                style={{
                  ...simulateButtonStyle,
                  opacity: !nombre.trim() || modificaciones.length === 0 ? 0.4 : 1,
                }}
              >
                🧪 Crear y Simular Escenario
              </button>
            )}
          </div>
        )}

        {/* Resultados de simulación completada */}
        {(phase === 'completed' || activeTab === 'historial') && activeEscenario && (
          <div style={resultsSectionStyle}>
            <div style={resultsHeaderStyle}>
              <Text style={{ fontSize: 14, fontWeight: 600, color: 'var(--scada-text-primary)' }}>
                {activeEscenario.nombre}
              </Text>
              <Badge
                style={{
                  backgroundColor: ESTADO_CONFIG[activeEscenario.estado]?.color,
                  color: '#fff',
                }}
              >
                {ESTADO_CONFIG[activeEscenario.estado]?.label ?? activeEscenario.estado}
              </Badge>
            </div>
            {activeEscenario.estado === 'completado' && (
              <ComparisonView escenario={activeEscenario} />
            )}
            {phase === 'completed' && (
              <button onClick={reset} style={newScenarioButtonStyle}>
                + Crear Nuevo Escenario
              </button>
            )}
          </div>
        )}

        {/* Tab: Historial de escenarios */}
        {activeTab === 'historial' && !activeEscenario && (
          <div style={historialStyle}>
            {escenarios.length === 0 ? (
              <Text style={{ color: 'var(--scada-text-muted)', fontSize: 13, textAlign: 'center', padding: 40 }}>
                No hay escenarios creados aún
              </Text>
            ) : (
              escenarios.map((esc) => (
                <button
                  key={esc.id}
                  onClick={() => handleViewResults(esc)}
                  style={escenarioCardStyle}
                >
                  <div style={escCardTopStyle}>
                    <Text style={{ fontSize: 13, fontWeight: 600, color: 'var(--scada-text-primary)' }}>
                      {esc.nombre}
                    </Text>
                    <Badge
                      style={{
                        backgroundColor: ESTADO_CONFIG[esc.estado]?.color,
                        color: '#fff',
                        fontSize: 9,
                      }}
                    >
                      {ESTADO_CONFIG[esc.estado]?.label ?? esc.estado}
                    </Badge>
                  </div>
                  <Text style={{ fontSize: 11, color: 'var(--scada-text-muted)' }}>
                    {esc.num_modificaciones} modificaciones · {new Date(esc.creado_en).toLocaleDateString('es-CO')}
                  </Text>
                </button>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const builderStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  height: '100%',
  padding: 16,
  gap: 12,
  overflow: 'hidden',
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

const tabsStyle: React.CSSProperties = {
  display: 'flex',
  gap: 0,
};

const tabStyle: React.CSSProperties = {
  padding: '6px 16px',
  border: 'none',
  background: 'none',
  fontSize: 12,
  fontWeight: 500,
  cursor: 'pointer',
  fontFamily: 'var(--scada-font-family)',
  transition: 'color 150ms',
};

const toastStyle: React.CSSProperties = {
  padding: '8px 14px',
  backgroundColor: 'rgba(79,195,247,0.08)',
  borderRadius: 4,
  borderLeft: '3px solid var(--scada-accent)',
  flexShrink: 0,
};

const contentStyle: React.CSSProperties = {
  flex: 1,
  overflowY: 'auto',
};

const createFormStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 14,
};

const fieldGroupStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 10,
};

const fieldStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
};

const labelStyle: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
};

const inputStyle: React.CSSProperties = {
  padding: '8px 12px',
  borderRadius: 4,
  border: '1px solid var(--scada-border)',
  backgroundColor: 'var(--scada-bg-secondary)',
  color: 'var(--scada-text-primary)',
  fontSize: 13,
  fontFamily: 'var(--scada-font-family)',
  outline: 'none',
};

const sectionLabelStyle: React.CSSProperties = {
  fontSize: 11,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
  marginBottom: 4,
};

const modListStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 6,
};

const modItemStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
  padding: '8px 12px',
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 4,
  border: '1px solid var(--scada-border)',
};

const modInfoStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 8,
};

const removeButtonStyle: React.CSSProperties = {
  width: 22,
  height: 22,
  border: '1px solid var(--scada-border)',
  borderRadius: 4,
  background: 'transparent',
  color: 'var(--scada-alarm)',
  cursor: 'pointer',
  fontSize: 11,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
};

const simulateButtonStyle: React.CSSProperties = {
  padding: '12px 24px',
  borderRadius: 6,
  border: 'none',
  backgroundColor: 'var(--scada-accent)',
  color: '#0a1628',
  fontSize: 14,
  fontWeight: 700,
  cursor: 'pointer',
  fontFamily: 'var(--scada-font-family)',
  transition: 'opacity 150ms',
};

const resultsSectionStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 14,
};

const resultsHeaderStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
};

const newScenarioButtonStyle: React.CSSProperties = {
  padding: '10px 20px',
  borderRadius: 4,
  border: '1px solid var(--scada-border)',
  background: 'transparent',
  color: 'var(--scada-accent)',
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  fontFamily: 'var(--scada-font-family)',
  alignSelf: 'center',
};

const historialStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 8,
};

const escenarioCardStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
  padding: '12px 14px',
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
  cursor: 'pointer',
  textAlign: 'left',
  width: '100%',
  fontFamily: 'var(--scada-font-family)',
  transition: 'border-color 150ms',
};

const escCardTopStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'space-between',
};
