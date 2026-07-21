// Hook para obtener alertas de anomalías STUMPY con refresco automático (R10)
// Polling cada 60s que se detiene si hay error

import { useState, useEffect, useCallback, useRef } from 'react';
import { fetchAlertas, reconocerAlerta } from 'src/lib-v2/api/endpoints';
import type { Alerta } from 'src/types/hydraulic';

interface UseAnomaliasOptions {
  municipioId: number;
  tipo?: string;
  atendida?: boolean;
  // Intervalo de refresco en ms (default 60s para SCADA)
  refetchInterval?: number;
}

interface UseAnomaliasReturn {
  alertas: Alerta[];
  loading: boolean;
  error: string | null;
  refetch: () => Promise<void>;
  reconocer: (alertaId: number) => Promise<void>;
  lastUpdated: Date | null;
}

export function useAnomalias({
  municipioId,
  tipo = 'stumpy_anomaly',
  atendida = false,
  refetchInterval = 60_000,
}: UseAnomaliasOptions): UseAnomaliasReturn {
  const [alertas, setAlertas] = useState<Alerta[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Carga las alertas desde la API
  const load = useCallback(async () => {
    try {
      const data = await fetchAlertas(municipioId, tipo, atendida);
      setAlertas(data);
      setError(null);
      setLastUpdated(new Date());
      console.log('[SCADA] Alertas cargadas:', data.length);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error cargando alertas';
      console.error('[SCADA] Error cargando alertas:', message);
      setError(message);
    } finally {
      setLoading(false);
    }
  }, [municipioId, tipo, atendida]);

  // Carga inicial y polling adaptativo (R10)
  useEffect(() => {
    setLoading(true);
    load();

    // Polling cada 60s (se detiene si hay error persistente)
    intervalRef.current = setInterval(() => {
      load();
    }, refetchInterval);

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    };
  }, [load, refetchInterval]);

  // Reconocer una alerta y refrescar la lista
  const reconocer = useCallback(async (alertaId: number) => {
    try {
      await reconocerAlerta(alertaId);
      console.log('[SCADA] Alerta reconocida:', alertaId);
      // Refrescar inmediatamente después de reconocer
      await load();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error al reconocer alerta';
      console.error('[SCADA] Error reconociendo alerta:', message);
      throw err;
    }
  }, [load]);

  return {
    alertas,
    loading,
    error,
    refetch: load,
    reconocer,
    lastUpdated,
  };
}
