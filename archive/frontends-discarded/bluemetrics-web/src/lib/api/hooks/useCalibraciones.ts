import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { Calibracion } from '@/lib/types/hydraulic';

export function useCalibraciones() {
  return useQuery<Calibracion[]>({
    queryKey: ['calibraciones', 'historial'],
    queryFn: async () => {
      const response = await apiClient.get<any>('/calibracion/historial');
      return response.data.calibraciones;
    },
    staleTime: 300_000,
  });
}

export function useUploadCalibracionCsv() {
  const queryClient = useQueryClient();
  
  return useMutation({
    mutationFn: async (file: File) => {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('municipio_codigo', 'cerete');
      
      const response = await apiClient.post('/calibracion/upload', formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });
      return response.data;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['calibraciones', 'historial'] });
    },
  });
}
