import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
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

export function useCreateEscenario() {
  const queryClient = useQueryClient();
  
  return useMutation({
    mutationFn: async (data: any) => {
      const response = await apiClient.post<{id: number}>('/escenarios', data);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['escenarios'] });
    },
  });
}

export function useSimularEscenario() {
  const queryClient = useQueryClient();
  
  return useMutation({
    mutationFn: async (id: number) => {
      const response = await apiClient.post(`/escenarios/${id}/simular`);
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['escenarios'] });
    },
  });
}

export function useEscenario(id: number | null) {
  return useQuery({
    queryKey: ['escenario', id],
    queryFn: async () => {
      if (!id) return null;
      const response = await apiClient.get(`/escenarios/${id}`);
      return response.data;
    },
    enabled: !!id,
  });
}
