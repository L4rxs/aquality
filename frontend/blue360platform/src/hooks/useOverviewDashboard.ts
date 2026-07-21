import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export type OverviewData = {
  red: {
    sensores_ok: number;
    sensores_parcial: number;
    sensores_sin_datos: number;
    sensores_offline: number;
  };
  bombas: {
    bajo_eficiencia: number;
    eficiencia_promedio: number;
    consumo_kwh: number;
    ahorro_kwh: number;
  };
  tanques: {
    alarmas_nivel_alto: number;
    alarmas_nivel_bajo: number;
    almacenamiento_pct: number;
  };
  alertas: {
    activas: number;
    nuevas_24h: number;
    recientes: Array<{ id: number; tipo: string; severidad: string; descripcion: string }>;
  };
  balance: {
    ianc_pct: number;
    perdidas_reales_pct: number;
    perdidas_aparentes_pct: number;
    consumo_autorizado_pct: number;
    cmn_l_con_dia: number;
  };
  modelado: {
    simulaciones_exitosas_pct: number;
    ultima_simulacion: string | null;
    modelo_entrenado: boolean;
  };
};

// Datos mock locales por defecto
const defaultMockData: OverviewData = {
  red: { sensores_ok: 37, sensores_parcial: 2, sensores_sin_datos: 0, sensores_offline: 0 },
  bombas: { bajo_eficiencia: 0, eficiencia_promedio: 68, consumo_kwh: 44672, ahorro_kwh: 10218 },
  tanques: { alarmas_nivel_alto: 0, alarmas_nivel_bajo: 0, almacenamiento_pct: 91 },
  alertas: { activas: 74, nuevas_24h: 0, recientes: [] },
  balance: { ianc_pct: 28.4, perdidas_reales_pct: 14, perdidas_aparentes_pct: 33, consumo_autorizado_pct: 24.6, cmn_l_con_dia: 1082 },
  modelado: { simulaciones_exitosas_pct: 100, ultima_simulacion: "2026-06-05T12:00:00Z", modelo_entrenado: true },
};

export function useOverviewDashboard(municipioId: number | null) {
  return useQuery<OverviewData>({
    queryKey: ["overview-dashboard", municipioId],
    queryFn: async () => {
      // Simulamos una latencia de red de 500ms
      await new Promise(resolve => setTimeout(resolve, 500));
      
      // Retornar datos mock locales directamente para evitar el error 404
      // hasta que el backend esté desplegado/reiniciado
      if (municipioId === 2) {
          return {
              ...defaultMockData,
              red: { sensores_ok: 25, sensores_parcial: 5, sensores_sin_datos: 1, sensores_offline: 0 },
              bombas: { bajo_eficiencia: 1, eficiencia_promedio: 54, consumo_kwh: 32000, ahorro_kwh: 5000 },
              tanques: { alarmas_nivel_alto: 1, alarmas_nivel_bajo: 0, almacenamiento_pct: 75 },
              alertas: { activas: 42, nuevas_24h: 3, recientes: [] },
              balance: { ianc_pct: 32.1, perdidas_reales_pct: 18, perdidas_aparentes_pct: 30, consumo_autorizado_pct: 19.9, cmn_l_con_dia: 1250 },
          };
      }
      return defaultMockData;
    },
    staleTime: 60000,
    refetchInterval: 120000, // 2 mins
  });
}
