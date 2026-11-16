import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoTimeline } from "@/lib/demo/overviewDemo";

export type TimelineEvent = {
  id: string;
  tipo: 'nhits' | 'stumpy' | 'simulacion' | 'balance';
  mensaje: string;
  timestamp: string;
  metadata?: string;
};

export function useTimeline(municipioId: number = 1) {
  return useQuery<TimelineEvent[]>({
    queryKey: ["timeline", municipioId],
    queryFn: async () => {
      if (DEMO_MODE) return getDemoTimeline();

      try {
        const response = await apiClient.get<{ eventos: TimelineEvent[] }>("/overview/timeline", {
          params: { municipio_id: municipioId, limit: 20 },
        });

        // Timeline vacio real: devolver [] honesto (nunca eventos inventados).
        return response.data.eventos || [];
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      } catch (error) {
        console.warn("[BLUE360] Error cargando timeline (API offline). Sin datos.");
        return [];
      }
    },
    refetchInterval: 60000,
    staleTime: 45000,
  });
}
