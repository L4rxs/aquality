// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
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

export function useTimeline(redId: number | null) {
  return useQuery<TimelineEvent[]>({
    queryKey: ["timeline", redId],
    enabled: redId != null,
    queryFn: async () => {
      if (DEMO_MODE) return getDemoTimeline();

      const response = await apiClient.get<{ eventos: TimelineEvent[] }>("/overview/timeline", {
        params: { red_id: redId, limit: 20 },
      });
      // Timeline vacío real: [] honesto (nunca eventos inventados). Un fallo
      // de la API queda como error de la consulta, no como "sin eventos".
      return response.data.eventos || [];
    },
    refetchInterval: 60000,
    staleTime: 45000,
  });
}
