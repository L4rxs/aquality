import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Calibracion } from '@/lib/types/hydraulic';

export function useCalibraciones() {
  return useQuery<Calibracion[]>({
    queryKey: ['calibraciones', 'historial'],
    queryFn: async () => {
      const response = await apiClient.get<Calibracion[]>('/calibracion/historial');
      return response.data;
    },
    staleTime: 300_000,
  });
}
