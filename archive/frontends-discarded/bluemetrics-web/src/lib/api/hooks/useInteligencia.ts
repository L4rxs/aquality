import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { PrediccionDemanda, AnomaliaDetectada } from '@/lib/types/hydraulic';

export function usePrediccionDemanda(nodoId: string) {
  return useQuery<PrediccionDemanda[]>({
    queryKey: ['ia', 'prediccion', nodoId],
    queryFn: async () => {
      const response = await apiClient.get<PrediccionDemanda[]>(
        `/kpis/prediccion_demanda?nodo_id=${nodoId}`
      );
      return response.data;
    },
    enabled: !!nodoId,
    staleTime: 5000,
    refetchInterval: 5000,
  });
}

export function useAnomalias() {
  return useQuery<AnomaliaDetectada[]>({
    queryKey: ['ia', 'anomalias'],
    queryFn: async () => {
      const response = await apiClient.get<AnomaliaDetectada[]>('/alertas?tipo=anomalia_ia');
      return response.data;
    },
    staleTime: 5000,
    refetchInterval: 5000,
  });
}
