import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { toast } from "sonner";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoOverview } from "@/lib/demo/overviewDemo";

export type OverviewData = {
  // Pulso del gemelo
  sin_datos?: boolean;
  ianc_pct: number;
  ianc_delta: number;
  demanda_actual_lps: number;
  demanda_tendencia: 'up' | 'down' | 'stable';
  ia_precision_mape: number;

  // Modelo EPANET
  modelo_epanet: {
    nodos: number;
    tuberias: number;
    tanques: number;
    bombas: number;
    presion_media_mca: number;
    rango_presion: { min: number; max: number };
    version: string;
    calibrado: boolean;
    ultima_carga_inp: string | null;
  };

  // Motor IA
  ia: {
    nhits_version: string;
    nhits_mape_7d: number;
    ultima_prediccion: string | null;
    ia_sin_datos?: boolean;
    stumpy_anomalias_7d: number;
    stumpy_breakdown: { critical: number; warning: number; info: number };
  };

  // Balance Detallado
  balance: {
    ianc_pct: number;
    perdidas_reales_pct: number;
    perdidas_aparentes_pct: number;
    consumo_autorizado_pct: number;
    cmn_l_con_dia: number;
    historial_7d: number[];
    recomendaciones: string[];
  };
  
  // Alertas
  alertas: {
    activas: number;
    nuevas_24h: number;
    recientes: Array<{ id: number; tipo: string; severidad: string; descripcion: string }>;
  };
};

// Estado vacio honesto: ceros y nulos, nunca datos inventados.
// Se usa antes del primer fetch y si el backend esta offline.
const defaultMockData: OverviewData = {
  sin_datos: true,
  ianc_pct: 0,
  ianc_delta: 0,
  demanda_actual_lps: 0,
  demanda_tendencia: 'stable',
  ia_precision_mape: 0,

  modelo_epanet: {
    nodos: 0,
    tuberias: 0,
    tanques: 0,
    bombas: 0,
    presion_media_mca: 0,
    rango_presion: { min: 0, max: 0 },
    version: "Sin datos",
    calibrado: false,
    ultima_carga_inp: null,
  },

  ia: {
    nhits_version: "N-HiTS (sin metadatos)",
    nhits_mape_7d: 0,
    ultima_prediccion: null,
    ia_sin_datos: true,
    stumpy_anomalias_7d: 0,
    stumpy_breakdown: { critical: 0, warning: 0, info: 0 },
  },

  balance: {
    ianc_pct: 0,
    perdidas_reales_pct: 0,
    perdidas_aparentes_pct: 0,
    consumo_autorizado_pct: 0,
    cmn_l_con_dia: 0,
    historial_7d: [],
    recomendaciones: ["Sin datos suficientes en base de datos para generar recomendaciones."],
  },

  alertas: {
    activas: 0,
    nuevas_24h: 0,
    recientes: [],
  },
};

export function useOverviewDashboard(municipioId: number | null) {
  return useQuery<OverviewData>({
    queryKey: ["overview-dashboard", municipioId],
    queryFn: async () => {
      // Modo demo: datos simulados, sin llamar al backend
      if (DEMO_MODE) return getDemoOverview(municipioId);

      try {
        const { data } = await apiClient.get<OverviewData>("/overview/dashboard", {
          params: { municipio_id: municipioId || 1 }
        });
        
        // Deep merge with defaultMockData to ensure all new fields exist
        // even if the backend hasn't reloaded and returns the old schema
        return {
          ...defaultMockData,
          ...data,
          modelo_epanet: { ...defaultMockData.modelo_epanet, ...(data.modelo_epanet || {}) },
          ia: { ...defaultMockData.ia, ...(data.ia || {}) },
          balance: { ...defaultMockData.balance, ...(data.balance || {}) },
          alertas: { ...defaultMockData.alertas, ...(data.alertas || {}) },
        };
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      } catch (error) {
        console.warn("[BLUE360] Overview API offline u ocurrió un error. Mostrando estado sin datos.");
        toast.info("Hub: backend offline — mostrando estado sin datos");

        return defaultMockData;
      }
    },
    staleTime: 60000,
    refetchInterval: 120000, // 2 mins
  });
}
