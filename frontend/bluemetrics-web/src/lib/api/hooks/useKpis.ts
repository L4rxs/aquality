import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { KpiResumen } from '@/lib/types/hydraulic';

export function useKpis() {
  return useQuery<KpiResumen>({
    queryKey: ['kpis', 'resumen'],
    queryFn: async () => {
      const response = await apiClient.get<KpiResumen>('/kpis/resumen');
      return response.data;
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}
