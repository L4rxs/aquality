// Hook para obtener predicciones de demanda N-HiTS
// Carga histórico 7d + predicción 24h + intervalo de confianza 95%

import { useState, useEffect, useCallback } from 'react';
import { fetchPrediccionDemanda } from 'src/lib-v2/api/endpoints';
import type { PrediccionDemanda } from 'src/types/hydraulic';

interface UseForecastOptions {
  nodoId: string | null;
  horas?: number;
}

interface UseForecastReturn {
  forecast: PrediccionDemanda | null;
  loading: boolean;
  error: string | null;
  refetch: () => Promise<void>;
}

export function useForecast({
  nodoId,
  horas = 24,
}: UseForecastOptions): UseForecastReturn {
  const [forecast, setForecast] = useState<PrediccionDemanda | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Carga la predicción de demanda para el nodo seleccionado
  const load = useCallback(async () => {
    if (!nodoId) {
      setForecast(null);
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const data = await fetchPrediccionDemanda(nodoId, horas);
      setForecast(data);
      console.log(
        '[SCADA] Predicción N-HiTS cargada:',
        nodoId,
        '→',
        data.prediccion.length,
        'puntos de predicción'
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Error cargando predicción';
      console.error('[SCADA] Error cargando predicción N-HiTS:', message);
      setError(message);
      setForecast(null);
    } finally {
      setLoading(false);
    }
  }, [nodoId, horas]);

  // Recargar cuando cambia el nodo seleccionado
  useEffect(() => {
    load();
  }, [load]);

  return {
    forecast,
    loading,
    error,
    refetch: load,
  };
}
