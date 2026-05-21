import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Alerta } from '@/lib/types/hydraulic';

export function useAlertas(severidad?: string) {
  return useQuery<Alerta[]>({
    queryKey: ['alertas', severidad ?? 'todas'],
    queryFn: async () => {
      const params = severidad ? `?severidad=${severidad}` : '';
      const response = await apiClient.get<Alerta[]>(`/alertas${params}`);
      return response.data;
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}
