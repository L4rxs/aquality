// Constructor de escenarios What-If — flujo completo de 3 pasos
// Paso 1: Nombre + descripción + modificaciones
// Paso 2: Simulación con polling adaptativo y toasts de progreso
// Paso 3: Vista comparativa de resultados con gráfico ECharts

import { useState, useEffect, useCallback } from 'react';
import { useSimulacion } from '@/hooks/useSimulacion';
import { ModificationForm } from './ModificationForm';
import { ComparisonView } from './ComparisonView';
import type { Modificacion, Escenario } from '@/types/hydraulic';
import { MODIFICACION_TIPO_LABELS } from '@/types/hydraulic';
import { Badge } from '@/components/ui/badge';
import { FloatingPanel } from '@/components/scada/FloatingPanel';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';

// Etiquetas de estado con colores
const ESTADO_CONFIG: Record<string, { label: string; className: string }> = {
  borrador: { label: 'Borrador', className: 'bg-blue-500 hover:bg-blue-600' },
  simulando: { label: 'Simulando...', className: 'bg-amber-500 hover:bg-amber-600' },
  completado: { label: 'Completado', className: 'bg-emerald-500 hover:bg-emerald-600' },
  error: { label: 'Error', className: 'bg-red-500 hover:bg-red-600' },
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
    <div className="absolute inset-0 pt-[80px] pb-4 px-4 pl-20 pointer-events-none z-20 flex flex-col w-[500px]">
      <FloatingPanel className="flex-1 flex flex-col overflow-hidden pointer-events-auto rounded-xl">
        {/* Header */}
        <div className="flex items-center justify-between px-4 h-[60px] flex-shrink-0 border-b border-border-default">
          <span className="font-bold text-base text-text-primary">
            Escenarios What-If
          </span>
          <div className="flex">
            <button
              onClick={() => { setActiveTab('crear'); reset(); }}
              className={cn(
                "px-3 py-4 text-[12px] font-medium border-b-2 transition-colors",
                activeTab === 'crear' 
                  ? "border-cyan-400 text-cyan-400" 
                  : "border-transparent text-text-muted hover:text-text-primary"
              )}
            >
              Crear Nuevo
            </button>
            <button
              onClick={() => setActiveTab('historial')}
              className={cn(
                "px-3 py-4 text-[12px] font-medium border-b-2 transition-colors",
                activeTab === 'historial' 
                  ? "border-cyan-400 text-cyan-400" 
                  : "border-transparent text-text-muted hover:text-text-primary"
              )}
            >
              Historial ({escenarios.length})
            </button>
          </div>
        </div>

        {/* Toast de progreso */}
        {phaseMessage && (
          <div className="px-4 py-2 bg-cyan-500/10 border-l-4 border-cyan-400 flex-shrink-0">
            <span className="text-[12px] text-text-primary">
              {phaseMessage}
            </span>
          </div>
        )}

        {/* Contenido principal */}
        <div className="flex-1 overflow-y-auto scada-scrollbar p-4">
          {/* Tab: Crear nuevo escenario */}
          {activeTab === 'crear' && phase !== 'completed' && (
            <div className="flex flex-col gap-4">
              {/* Nombre y descripción */}
              <div className="flex flex-col gap-3">
                <div className="flex flex-col gap-1">
                  <label className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                    Nombre del Escenario
                  </label>
                  <input
                    type="text"
                    value={nombre}
                    onChange={(e) => setNombre(e.target.value)}
                    placeholder="ej: Cerrar válvula V-12 del sector norte"
                    className="px-3 py-2 rounded-md border border-border-default bg-bg-secondary text-text-primary text-[13px] outline-none focus:border-cyan-400 transition-colors"
                    disabled={phase !== 'idle' && phase !== 'error'}
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <label className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                    Descripción (opcional)
                  </label>
                  <input
                    type="text"
                    value={descripcion}
                    onChange={(e) => setDescripcion(e.target.value)}
                    placeholder="Evaluar impacto de cerrar la válvula principal"
                    className="px-3 py-2 rounded-md border border-border-default bg-bg-secondary text-text-primary text-[13px] outline-none focus:border-cyan-400 transition-colors"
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
                <div className="flex flex-col gap-1.5 mt-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-text-muted mb-1">
                    Modificaciones ({modificaciones.length})
                  </span>
                  {modificaciones.map((mod, index) => (
                    <div key={index} className="flex items-center justify-between p-2 rounded-md bg-bg-surface border border-border-default">
                      <div className="flex items-center gap-2">
                        <Badge variant="secondary" className="text-[10px] py-0">
                          {MODIFICACION_TIPO_LABELS[mod.tipo]}
                        </Badge>
                        <span className="text-[12px] font-mono text-text-primary">
                          {mod.elemento_id}
                        </span>
                        {Object.keys(mod.parametros).length > 0 && (
                          <span className="text-[11px] text-text-secondary ml-1">
                            {JSON.stringify(mod.parametros)}
                          </span>
                        )}
                      </div>
                      <button
                        onClick={() => handleRemoveMod(index)}
                        className="flex items-center justify-center w-6 h-6 rounded border border-border-default text-red-500 hover:bg-red-500/10 transition-colors"
                        title="Eliminar modificación"
                      >
                        <X size={14} />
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
                  className={cn(
                    "mt-2 py-3 px-6 rounded-md bg-cyan-500 text-bg-surface font-bold text-sm transition-opacity outline-none hover:bg-cyan-400",
                    (!nombre.trim() || modificaciones.length === 0) ? "opacity-50 cursor-not-allowed" : "opacity-100"
                  )}
                >
                  🧪 Crear y Simular Escenario
                </button>
              )}
            </div>
          )}

          {/* Resultados de simulación completada */}
          {(phase === 'completed' || activeTab === 'historial') && activeEscenario && (
            <div className="flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-text-primary">
                  {activeEscenario.nombre}
                </span>
                <Badge
                  className={cn("text-white", ESTADO_CONFIG[activeEscenario.estado]?.className)}
                >
                  {ESTADO_CONFIG[activeEscenario.estado]?.label ?? activeEscenario.estado}
                </Badge>
              </div>
              {activeEscenario.estado === 'completado' && (
                <ComparisonView escenario={activeEscenario} />
              )}
              {phase === 'completed' && (
                <button 
                  onClick={reset} 
                  className="self-center px-4 py-2 mt-2 rounded-md border border-border-default text-cyan-400 text-xs font-semibold hover:bg-cyan-500/10 transition-colors"
                >
                  + Crear Nuevo Escenario
                </button>
              )}
            </div>
          )}

          {/* Tab: Historial de escenarios */}
          {activeTab === 'historial' && !activeEscenario && (
            <div className="flex flex-col gap-2">
              {escenarios.length === 0 ? (
                <div className="text-center p-10 text-[13px] text-text-muted">
                  No hay escenarios creados aún
                </div>
              ) : (
                escenarios.map((esc) => (
                  <button
                    key={esc.id}
                    onClick={() => handleViewResults(esc)}
                    className="flex flex-col gap-1 p-3 rounded-md bg-bg-surface border border-border-default text-left hover:border-border-strong transition-colors"
                  >
                    <div className="flex items-center justify-between w-full">
                      <span className="text-[13px] font-semibold text-text-primary">
                        {esc.nombre}
                      </span>
                      <Badge
                        className={cn("text-[9px] py-0 px-1.5 h-4", ESTADO_CONFIG[esc.estado]?.className)}
                      >
                        {ESTADO_CONFIG[esc.estado]?.label ?? esc.estado}
                      </Badge>
                    </div>
                    <span className="text-[11px] text-text-muted">
                      {esc.num_modificaciones} modificaciones · {new Date(esc.creado_en).toLocaleDateString('es-CO')}
                    </span>
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </FloatingPanel>
    </div>
  );
}
