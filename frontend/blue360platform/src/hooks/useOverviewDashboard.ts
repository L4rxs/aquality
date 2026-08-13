import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { toast } from "sonner";

export type OverviewData = {
  // Pulso del gemelo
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
    ultima_carga_inp: string;
  };

  // Motor IA
  ia: {
    nhits_version: string;
    nhits_mape_7d: number;
    ultima_prediccion: string;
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

// Datos mock locales por defecto
const defaultMockData: OverviewData = {
  ianc_pct: 28.4,
  ianc_delta: -1.2,
  demanda_actual_lps: 12.3,
  demanda_tendencia: 'up',
  ia_precision_mape: 97.2,

  modelo_epanet: {
    nodos: 247,
    tuberias: 312,
    tanques: 3,
    bombas: 2,
    presion_media_mca: 18.4,
    rango_presion: { min: 6.4, max: 32.1 },
    version: "Cereté v3.2",
    calibrado: true,
    ultima_carga_inp: new Date(Date.now() - 1000 * 60 * 60 * 48).toISOString(),
  },

  ia: {
    nhits_version: "N-HiTS v2.1",
    nhits_mape_7d: 3.2,
    ultima_prediccion: new Date(Date.now() - 1000 * 60 * 12).toISOString(),
    stumpy_anomalias_7d: 5,
    stumpy_breakdown: { critical: 3, warning: 2, info: 0 },
  },

  balance: { 
    ianc_pct: 28.4, 
    perdidas_reales_pct: 14, 
    perdidas_aparentes_pct: 33, 
    consumo_autorizado_pct: 24.6, 
    cmn_l_con_dia: 1082,
    historial_7d: [31.2, 30.8, 30.5, 29.8, 29.5, 29.0, 28.4],
    recomendaciones: [
      "Priorizar inspección en sector BQ_MIRAFLORES — pérdidas reales concentradas.",
      "CMN nocturno sugiere fuga activa > 3 L/s en zona sur."
    ]
  },

  alertas: {
    activas: 6,
    nuevas_24h: 3,
    recientes: [
      {
        id: 9001,
        tipo: "Presión Baja",
        severidad: "critical",
        descripcion: "[BQ_LA_ESPERANZA_1] Presión 6.4 mca — por debajo del mínimo normativo (10 mca). Posible fuga severa.",
      },
      {
        id: 9002,
        tipo: "Rotura Probable",
        severidad: "critical",
        descripcion: "[BQ_MIRAFLORES_2] Caída brusca de presión de -7.2 mca en 30m. Patrón transitorio anómalo.",
      },
      {
        id: 9003,
        tipo: "Demanda Anómala",
        severidad: "warning",
        descripcion: "[BQ_20_DE_JULIO] Demanda de agua nula con presiones elevadas (>28 mca). Posible medidor trabado.",
      },
    ],
  },
};

export function useOverviewDashboard(municipioId: number | null) {
  return useQuery<OverviewData>({
    queryKey: ["overview-dashboard", municipioId],
    queryFn: async () => {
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
        console.warn("[BLUE360] Overview API offline u ocurrió un error. Usando datos mock.");
        toast.info("Hub: Mostrando datos de demostración (backend offline)");
        
        if (municipioId === 2) {
            return {
                ...defaultMockData,
                ianc_pct: 32.1,
                ianc_delta: 2.1,
                demanda_actual_lps: 15.8,
                demanda_tendencia: 'down',
                ia_precision_mape: 94.5,
                modelo_epanet: {
                    ...defaultMockData.modelo_epanet,
                    nodos: 180,
                    tuberias: 220,
                    presion_media_mca: 16.2,
                    version: "Ciénaga de Oro v1.5",
                },
                balance: { 
                  ...defaultMockData.balance,
                  ianc_pct: 32.1, 
                  perdidas_reales_pct: 18, 
                  perdidas_aparentes_pct: 30, 
                  consumo_autorizado_pct: 19.9, 
                  cmn_l_con_dia: 1250,
                  historial_7d: [30.0, 30.5, 30.8, 31.0, 31.5, 31.8, 32.1],
                  recomendaciones: [
                    "El IANC ha empeorado un 2.1% esta semana. Revisar calibración de macromedidores."
                  ]
                },
                alertas: {
                  ...defaultMockData.alertas,
                  activas: 12,
                }
            };
        }
        return defaultMockData;
      }
    },
    staleTime: 60000,
    refetchInterval: 120000, // 2 mins
  });
}
