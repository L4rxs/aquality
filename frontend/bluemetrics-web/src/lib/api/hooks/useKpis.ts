import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';

export interface KpiResumen {
  ianc_global_pct: number;
  presion_promedio_mca: number;
  alertas_activas: number;
  cloro_fuera_rango: number;
  ultima_simulacion: string;
}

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
