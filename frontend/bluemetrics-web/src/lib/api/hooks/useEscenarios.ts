import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Escenario } from '@/lib/types/hydraulic';

export function useEscenarios() {
  return useQuery<Escenario[]>({
    queryKey: ['escenarios'],
    queryFn: async () => {
      const response = await apiClient.get<Escenario[]>('/escenarios');
      return response.data;
    },
  });
}
