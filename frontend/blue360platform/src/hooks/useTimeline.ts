import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export type TimelineEvent = {
  id: string;
  tipo: 'nhits' | 'stumpy' | 'simulacion' | 'balance';
  mensaje: string;
  timestamp: string;
  metadata?: string;
};

const MOCK_TIMELINE: TimelineEvent[] = [
  { id: '1', tipo: 'nhits', mensaje: 'Predicción de demanda 24h actualizada', timestamp: new Date(Date.now() - 1000 * 60 * 15).toISOString(), metadata: 'MAPE: 3.2%' },
  { id: '2', tipo: 'simulacion', mensaje: 'Simulación hidráulica completada', timestamp: new Date(Date.now() - 1000 * 60 * 60 * 2).toISOString(), metadata: 'Cereté v3.2 - 247 Nodos' },
  { id: '3', tipo: 'stumpy', mensaje: 'Análisis de anomalías (STUMPY) ejecutado', timestamp: new Date(Date.now() - 1000 * 60 * 60 * 4).toISOString(), metadata: '3 anomalías detectadas' },
  { id: '4', tipo: 'balance', mensaje: 'Balance hídrico diario recalculado', timestamp: new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString(), metadata: 'IANC Actual: 28.4%' },
];

export function useTimeline(municipioId: number = 1) {
  return useQuery<TimelineEvent[]>({
    queryKey: ["timeline", municipioId],
    queryFn: async () => {
      try {
        const response = await apiClient.get<{ eventos: TimelineEvent[] }>("/overview/timeline", {
          params: { municipio_id: municipioId, limit: 20 },
        });

        if (!response.data.eventos || response.data.eventos.length === 0) {
          console.warn("[BLUE360] API retornó timeline vacío. Usando mock.");
          return MOCK_TIMELINE;
        }

        return response.data.eventos;
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      } catch (error) {
        console.warn("[BLUE360] Error cargando timeline (API offline). Usando mock.");
        return MOCK_TIMELINE;
      }
    },
    refetchInterval: 60000,
    staleTime: 45000,
  });
}
