// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoTimeline } from "@/lib/demo/overviewDemo";

export type TimelineEvent = {
  id: string;
  type: 'forecast' | 'stumpy' | 'simulacion' | 'balance';
  message: string;
  timestamp: string;
  metadata?: string;
};

export function useTimeline(networkId: number | null) {
  return useQuery<TimelineEvent[]>({
    queryKey: ["timeline", networkId],
    enabled: networkId != null,
    queryFn: async () => {
      if (DEMO_MODE) return getDemoTimeline();

      const response = await apiClient.get<{ events: TimelineEvent[] }>("/overview/timeline", {
        params: { network_id: networkId, limit: 20 },
      });
      // Real empty timeline: an honest [] (never invented events). A failure of the API stays as an
      // error of the query, not as "sin eventos".
      return response.data.events || [];
    },
    refetchInterval: 60000,
    staleTime: 45000,
  });
}
