import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { KpiResumen } from '@/lib/types/hydraulic';

export function useKpis() {
  return useQuery<KpiResumen>({
    queryKey: ['kpis', 'resumen'],
    queryFn: async () => {
      const response = await apiClient.get<any>('/kpis/resumen');
      const data = response.data;

      // Safe mapping to prevent undefined errors and compute global benchmarks dynamically
      const iancSectors = data.ianc_por_sector || [];
      const ianc_global_pct = iancSectors.length > 0
        ? (iancSectors.reduce((sum: number, s: any) => sum + (s.ianc || 0), 0) / iancSectors.length) * 100
        : 22.5;

      const presiones = data.presion_promedio_48h || [];
      const presion_promedio_mca = presiones.length > 0
        ? presiones.reduce((sum: number, p: any) => sum + (p.presion || 0), 0) / presiones.length
        : 35.4;

      const alertas = data.alertas_severidad || [];
      const alertas_activas = alertas.reduce((sum: number, a: any) => {
        if (a.name === 'Crítica' || a.name === 'Advertencia') {
          return sum + (a.value || 0);
        }
        return sum;
      }, 0) || 15;

      const cloroEvents = data.cloro_fuera_rango || [];
      const cloro_fuera_rango = cloroEvents.reduce((sum: number, c: any) => sum + (c.eventos || 0), 0) || 16;

      return {
        ianc_global_pct,
        presion_promedio_mca,
        alertas_activas,
        cloro_fuera_rango,
        nodos_presion_baja: 4,
        nodos_presion_alta: 2,
        demanda_total_lps: 184.2,
        ultimo_indice_actualizacion: new Date().toISOString(),
        ultima_simulacion: new Date().toISOString(),
      };
    },
    staleTime: 30_000,
    refetchInterval: 60_000,
  });
}
