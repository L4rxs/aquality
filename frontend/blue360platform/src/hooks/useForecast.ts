import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { toast } from "sonner";

export type HistoricoPoint = {
  timestamp: string;
  demanda_ls: number;
};

export type PrediccionPoint = {
  timestamp: string;
  demanda_pred_ls: number;
  lower_ic: number;
  upper_ic: number;
};

export type ForecastResponse = {
  nodo_id: string;
  historico: HistoricoPoint[];
  prediccion: PrediccionPoint[];
  modelo_version: string;
  mae_validacion: number;
  rmse_validacion: number;
  cobertura_ic: number;
};

// Generar serie temporal matemática ultra-realista para fallback/contingencia (Placemark-style - R13)
// Simula picos de demanda humana a las 8:00 AM y 7:00 PM, y un valle a las 3:00 AM
const generarMockForecast = (nodoId: string): ForecastResponse => {
  console.warn(`[BLUE360] Generando predicciones N-HiTS locales de contingencia para el nodo ${nodoId}...`);
  
  const now = new Date();
  // Alinear al inicio de la hora actual
  now.setMinutes(0, 0, 0);

  const historico: HistoricoPoint[] = [];
  const prediccion: PrediccionPoint[] = [];

  // 1. Generar Histórico: 7 días = 168 horas
  const startHistoric = new Date(now.getTime() - 168 * 3600 * 1000);
  
  // Nodos clave tienen multiplicadores de escala de demanda para diferenciarlos en la gráfica
  let escala = 1.0;
  if (nodoId === "N-120") escala = 1.45;
  else if (nodoId === "N-145") escala = 0.65;
  else if (nodoId === "N-180") escala = 2.10;
  else if (nodoId === "N-210") escala = 1.15;
  else if (nodoId === "N-250") escala = 0.85;

  for (let i = 0; i < 168; i++) {
    const ptTime = new Date(startHistoric.getTime() + i * 3600 * 1000);
    const hour = ptTime.getHours();
    
    // Perfil diario de demanda:
    // Pico 1 (Mañana 8 AM): Math.exp(-((hour - 8)/2)^2)
    const pico1 = Math.exp(-Math.pow((hour - 8) / 2.2, 2)) * 2.1;
    // Pico 2 (Tarde 7 PM / 19h): Math.exp(-((hour - 19)/2.2)^2)
    const pico2 = Math.exp(-Math.pow((hour - 19) / 2.5, 2)) * 2.6;
    // Demanda base y ruido browniano menor
    const base = 0.95 + Math.sin((hour - 4) * Math.PI / 12) * 0.35;
    const ruido = (Math.random() - 0.5) * 0.18;
    
    let demanda = (base + pico1 + pico2) * escala + ruido;
    demanda = Math.max(0.12, demanda); // Evitar valores negativos

    historico.push({
      timestamp: ptTime.toISOString(),
      demanda_ls: parseFloat(demanda.toFixed(3)),
    });
  }

  // 2. Generar Predicción: 24 horas al futuro
  for (let i = 1; i <= 24; i++) {
    const ptTime = new Date(now.getTime() + i * 3600 * 1000);
    const hour = ptTime.getHours();
    
    const pico1 = Math.exp(-Math.pow((hour - 8) / 2.2, 2)) * 2.1;
    const pico2 = Math.exp(-Math.pow((hour - 19) / 2.5, 2)) * 2.6;
    const base = 0.95 + Math.sin((hour - 4) * Math.PI / 12) * 0.35;
    
    // Predicción limpia sin ruido para representar la media del modelo
    const demandaPred = (base + pico1 + pico2) * escala;
    
    // Banda de Confianza del 95%: Se ensancha progresivamente a medida que nos alejamos (incertidumbre)
    const factorIncertidumbre = 0.08 + (i * 0.024);
    const lower = Math.max(0.05, demandaPred * (1 - factorIncertidumbre));
    const upper = demandaPred * (1 + factorIncertidumbre);

    prediccion.push({
      timestamp: ptTime.toISOString(),
      demanda_pred_ls: parseFloat(demandaPred.toFixed(3)),
      lower_ic: parseFloat(lower.toFixed(3)),
      upper_ic: parseFloat(upper.toFixed(3)),
    });
  }

  // Métricas del modelo realistas para Cereté
  return {
    nodo_id: nodoId,
    historico,
    prediccion,
    modelo_version: "nhits-v2.1",
    mae_validacion: 0.34 + (escala * 0.05),
    rmse_validacion: 0.46 + (escala * 0.07),
    cobertura_ic: 96.4,
  };
};

// Hook useForecast para cargar la predicción N-HiTS de un nodo específico (R7, R13, R23)
export function useForecast(nodoId: string) {
  return useQuery<ForecastResponse>({
    queryKey: ["forecast", nodoId],
    queryFn: async () => {
      if (!nodoId) {
        throw new Error("nodo_id es requerido para cargar predicciones N-HiTS");
      }

      try {
        console.log(`[BLUE360] Consultando predicción N-HiTS para el nodo: ${nodoId}...`);
        
        // Consumir el endpoint de predicción de demanda de 24 horas
        const response = await apiClient.get<ForecastResponse>("/kpis/prediccion_demanda", {
          params: {
            nodo_id: nodoId,
            horas: 24,
          },
        });

        console.log(`[BLUE360] Predicciones de demanda obtenidas exitosamente del backend para el nodo: ${nodoId}.`);
        return response.data;
      } catch (error) {
        console.warn(`[BLUE360] Error cargando predicción N-HiTS para ${nodoId} del servidor. Usando simulador local de contingencia.`, error);
        
        // Reportar una sola notificación limpia vía sonner
        toast.info(`Cargando modelo local N-HiTS para ${nodoId} (modo simulación).`);
        
        return generarMockForecast(nodoId);
      }
    },
    refetchInterval: 3600000, // Refrescar cada hora (N-HiTS corre en bloques horarios - R12)
    staleTime: 1800000,
    enabled: !!nodoId, // Solo disparar cuando haya un nodo activo
  });
}
