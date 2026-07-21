// Panel principal de Telecontrol SCADA (Sprint 4)
// Integra WebSocket, lista de comandos, y controles de válvulas
// Implementa flujo de aprobación/rechazo tras simulación

import { useState, useEffect, useCallback } from 'react';
import { useWebSocket } from '@/hooks/useWebSocket';
import { ValveControl } from './ValveControl';
import { listarComandos, aprobarComando, rechazarComando } from '@/lib/api/endpoints';
import type { ComandoScada } from '@/types/hydraulic';
import { Badge } from '@/components/ui/badge';
import { FloatingPanel } from '@/components/scada/FloatingPanel';
import { RefreshCcw } from 'lucide-react';
import { cn } from '@/lib/utils';

const ESTADO_CONFIG: Record<string, { label: string; className: string }> = {
  pendiente_simulacion: { label: 'Simulando...', className: 'bg-amber-500 hover:bg-amber-600' },
  simulacion_exitosa: { label: 'Aprobación Req.', className: 'bg-cyan-500 hover:bg-cyan-600' },
  simulacion_fallida: { label: 'Fallo Sim.', className: 'bg-red-500 hover:bg-red-600' },
  pendiente_aprobacion: { label: 'Pendiente', className: 'bg-cyan-500 hover:bg-cyan-600' },
  aprobado: { label: 'Aprobado', className: 'bg-emerald-500 hover:bg-emerald-600' },
  ejecutado: { label: 'Ejecutado', className: 'bg-green-600 hover:bg-green-700' },
  rechazado: { label: 'Rechazado', className: 'bg-red-500 hover:bg-red-600' },
  rollback: { label: 'Rollback', className: 'bg-orange-500 hover:bg-orange-600' },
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
    <div className="absolute inset-0 pt-[80px] pb-4 px-4 pl-20 pointer-events-none z-20 flex flex-col w-[700px] right-0 ml-auto">
      <FloatingPanel className="flex-1 flex flex-col p-4 gap-4 pointer-events-auto rounded-xl">
        {/* Header */}
        <div className="flex items-center justify-between flex-shrink-0">
          <span className="text-base font-bold text-text-primary">
            Tele-Control SCADA
          </span>
          <div className="flex items-center gap-1.5 px-2 py-1 bg-bg-surface rounded-full border border-border-default">
            <span 
              className={cn("w-2 h-2 rounded-full", isConnected ? "bg-emerald-500" : "bg-red-500")}
            />
            <span className="text-[11px] text-text-muted uppercase">
              {isConnected ? 'WS Conectado' : 'WS Desconectado'}
            </span>
          </div>
        </div>

        {(wsError || actionError) && (
          <div className="p-2.5 bg-red-500/10 rounded-md border-l-[3px] border-red-500">
            <span className="text-xs text-red-500">
              {wsError || actionError}
            </span>
          </div>
        )}

        {/* Contenido principal en dos columnas */}
        <div className="grid grid-cols-2 gap-5 flex-1 overflow-y-auto scada-scrollbar items-start">
          {/* Columna Izquierda: Válvulas */}
          <div className="flex flex-col gap-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-text-muted">
              Control de Válvulas
            </span>
            <div className="flex flex-col gap-2.5">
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
          <div className="flex flex-col gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-text-muted">
                Cola de Comandos
              </span>
              <button 
                onClick={fetchComandos} 
                className="flex items-center justify-center w-6 h-6 rounded border border-border-default text-text-muted hover:text-text-primary transition-colors"
                title="Actualizar"
              >
                <RefreshCcw size={12} />
              </button>
            </div>

            <div className="flex flex-col gap-2.5">
              {comandos.length === 0 ? (
                <span className="text-text-muted text-xs p-5 text-center">
                  No hay comandos recientes
                </span>
              ) : (
                comandos.map((cmd) => (
                  <div 
                    key={cmd.id} 
                    className={cn(
                      "flex flex-col p-3 bg-bg-surface rounded-md border border-l-[3px]",
                      cmd.riesgo_alto ? "border-l-red-500 border-border-default" : "border-border-default"
                    )}
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[13px] font-semibold font-mono text-text-primary">
                        #{cmd.id} {cmd.valvula_id} → {cmd.estado_solicitado.toUpperCase()}
                      </span>
                      <Badge className={cn("text-[9px] py-0 text-white", ESTADO_CONFIG[cmd.estado]?.className)}>
                        {ESTADO_CONFIG[cmd.estado]?.label ?? cmd.estado}
                      </Badge>
                    </div>

                    {/* Resultados de Simulación */}
                    {cmd.simulacion_previa && (
                      <div className="p-2 bg-cyan-500/5 rounded-md mt-1">
                        <span className="block text-[11px] text-text-secondary mb-1">
                          Resultados de Simulación Previa:
                        </span>
                        <div className="grid grid-cols-3 gap-2">
                          <div className="flex flex-col">
                            <span className="text-[9px] text-text-muted uppercase">Nodos Afectados</span>
                            <span className="text-xs font-semibold text-text-primary">{cmd.simulacion_previa.nodos_afectados}</span>
                          </div>
                          <div className="flex flex-col">
                            <span className="text-[9px] text-text-muted uppercase">Nodos Críticos</span>
                            <span className={cn("text-xs font-semibold", cmd.simulacion_previa.nodos_criticos > 0 ? "text-red-500" : "text-text-primary")}>
                              {cmd.simulacion_previa.nodos_criticos}
                            </span>
                          </div>
                          <div className="flex flex-col">
                            <span className="text-[9px] text-text-muted uppercase">Delta Max</span>
                            <span className={cn("text-xs font-semibold", cmd.riesgo_alto ? "text-red-500" : "text-text-primary")}>
                              {cmd.simulacion_previa.delta_min_mca.toFixed(2)} mca
                            </span>
                          </div>
                        </div>
                      </div>
                    )}

                    {cmd.motivo_rechazo && (
                      <span className="text-[11px] text-red-500 mt-2">
                        Motivo: {cmd.motivo_rechazo}
                      </span>
                    )}

                    {/* Acciones de Aprobación */}
                    {cmd.estado === 'simulacion_exitosa' && (
                      <div className="flex gap-2 mt-3">
                        <button
                          onClick={() => handleRechazar(cmd.id)}
                          disabled={loading}
                          className="flex-1 py-1.5 px-2.5 rounded-md text-[11px] font-semibold border border-border-default text-red-500 hover:bg-red-500/10 transition-colors"
                        >
                          Rechazar
                        </button>
                        <button
                          onClick={() => handleAprobar(cmd.id)}
                          disabled={loading}
                          className="flex-1 py-1.5 px-2.5 rounded-md text-[11px] font-semibold border border-transparent bg-emerald-500 text-white hover:bg-emerald-600 transition-colors"
                        >
                          {loading ? '...' : 'Aprobar y Ejecutar'}
                        </button>
                      </div>
                    )}
                    
                    <span className="text-[10px] text-text-muted mt-2">
                      Creado: {new Date(cmd.creado_en).toLocaleString('es-CO')}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </FloatingPanel>
    </div>
  );
}
