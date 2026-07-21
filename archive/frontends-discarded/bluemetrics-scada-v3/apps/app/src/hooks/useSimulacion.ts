// Hook para el ciclo completo de escenarios: crear → simular → poll → resultados (R10)
// Polling adaptativo: 2s iniciales, luego cada 5s hasta completado/error

import { useState, useCallback, useRef, useEffect } from 'react';
import {
  crearEscenario,
  simularEscenario,
  obtenerEscenario,
  listarEscenarios,
} from 'src/lib-v2/api/endpoints';
import type {
  Escenario,
  EscenarioDetalle,
  SimulacionResponse,
  Modificacion,
} from 'src/types/hydraulic';

type SimulacionPhase =
  | 'idle'
  | 'creating'
  | 'created'
  | 'simulating'
  | 'polling'
  | 'completed'
  | 'error';

interface UseSimulacionReturn {
  // Estado
  phase: SimulacionPhase;
  escenarios: Escenario[];
  activeEscenario: EscenarioDetalle | null;
  taskId: string | null;
  error: string | null;

  // Acciones
  loadEscenarios: (municipioCodigo?: string) => Promise<void>;
  crear: (
    nombre: string,
    descripcion: string,
    municipioCodigo: string,
    modificaciones: Modificacion[]
  ) => Promise<number | null>;
  simular: (escenarioId: number) => Promise<void>;
  loadDetalle: (escenarioId: number) => Promise<void>;
  reset: () => void;
}

export function useSimulacion(): UseSimulacionReturn {
  const [phase, setPhase] = useState<SimulacionPhase>('idle');
  const [escenarios, setEscenarios] = useState<Escenario[]>([]);
  const [activeEscenario, setActiveEscenario] = useState<EscenarioDetalle | null>(null);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Limpiar polling al desmontar
  useEffect(() => {
    return () => {
      if (pollingRef.current) {
        clearInterval(pollingRef.current);
      }
    };
  }, []);

  // Cargar lista de escenarios existentes
  const loadEscenarios = useCallback(async (municipioCodigo: string = 'cerete') => {
    try {
      const data = await listarEscenarios(municipioCodigo);
      setEscenarios(data);
      console.log('[SCADA] Escenarios cargados:', data.length);
    } catch (err) {
      console.error('[SCADA] Error cargando escenarios:', err);
    }
  }, []);

  // Crear un nuevo escenario (borrador)
  const crear = useCallback(async (
    nombre: string,
    descripcion: string,
    municipioCodigo: string,
    modificaciones: Modificacion[]
  ): Promise<number | null> => {
    setPhase('creating');
    setError(null);

    try {
      const escenario = await crearEscenario({
        nombre,
        descripcion,
        municipio_codigo: municipioCodigo,
        modificaciones: modificaciones.map((m) => ({
          tipo: m.tipo,
          elemento_id: m.elemento_id,
          parametros: m.parametros,
          descripcion: m.descripcion,
        })),
      });

      setPhase('created');
      console.log('[SCADA] Escenario creado:', escenario.id, escenario.nombre);

      // Refrescar lista
      await loadEscenarios(municipioCodigo);

      return escenario.id;
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error creando escenario';
      console.error('[SCADA] Error creando escenario:', message);
      setError(message);
      setPhase('error');
      return null;
    }
  }, [loadEscenarios]);

  // Disparar simulación y comenzar polling adaptativo (R10)
  const simular = useCallback(async (escenarioId: number) => {
    setPhase('simulating');
    setError(null);

    try {
      const response: SimulacionResponse = await simularEscenario(escenarioId);
      setTaskId(response.task_id);
      setPhase('polling');
      console.log('[SCADA] Simulación encolada:', response.task_id);

      // Polling adaptativo: 2s las primeras 5 veces, luego cada 5s
      let pollCount = 0;
      pollingRef.current = setInterval(async () => {
        pollCount++;
        try {
          const detalle = await obtenerEscenario(escenarioId);

          if (detalle.estado === 'completado') {
            // Simulación terminó exitosamente
            if (pollingRef.current) clearInterval(pollingRef.current);
            setActiveEscenario(detalle);
            setPhase('completed');
            console.log(
              '[SCADA] Simulación completada:',
              escenarioId,
              '→',
              detalle.resumen_resultados?.total_nodos,
              'nodos analizados'
            );
          } else if (detalle.estado === 'error') {
            // Simulación falló
            if (pollingRef.current) clearInterval(pollingRef.current);
            setActiveEscenario(detalle);
            setError(detalle.notas_resultado ?? 'Error en la simulación');
            setPhase('error');
            console.error('[SCADA] Simulación falló:', escenarioId);
          }
          // Si sigue en 'simulando', continuar polling
        } catch (err) {
          console.warn('[SCADA] Error en polling:', err);
          // Si superamos 60 polls (~5 min), detener
          if (pollCount > 60) {
            if (pollingRef.current) clearInterval(pollingRef.current);
            setError('Timeout: la simulación no respondió en 5 minutos');
            setPhase('error');
          }
        }
      }, pollCount < 5 ? 2000 : 5000);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error iniciando simulación';
      console.error('[SCADA] Error iniciando simulación:', message);
      setError(message);
      setPhase('error');
    }
  }, []);

  // Cargar detalle de un escenario existente (para ver resultados)
  const loadDetalle = useCallback(async (escenarioId: number) => {
    try {
      const detalle = await obtenerEscenario(escenarioId);
      setActiveEscenario(detalle);
      setPhase(detalle.estado === 'completado' ? 'completed' : 'idle');
      console.log('[SCADA] Detalle escenario cargado:', escenarioId, detalle.estado);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error cargando detalle';
      console.error('[SCADA] Error cargando detalle:', message);
      setError(message);
    }
  }, []);

  // Reset al estado inicial
  const reset = useCallback(() => {
    if (pollingRef.current) clearInterval(pollingRef.current);
    setPhase('idle');
    setActiveEscenario(null);
    setTaskId(null);
    setError(null);
  }, []);

  return {
    phase,
    escenarios,
    activeEscenario,
    taskId,
    error,
    loadEscenarios,
    crear,
    simular,
    loadDetalle,
    reset,
  };
}
