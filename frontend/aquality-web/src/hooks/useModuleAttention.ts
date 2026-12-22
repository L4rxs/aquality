// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

export type AttentionLevel = "alarm" | "warning" | "notice" | "no_data";

/** One pending thing: what it is, where and since when. */
export type AttentionDetail = {
  title: string;
  note: string | null;
  network: string | null;
  since: string | null;
};

export type AttentionItem = {
  /** Module route without the leading slash. */
  module: string;
  level: AttentionLevel;
  count: number | null;
  message: string;
  /** Only the first ones, worst first; `count` is the real total. */
  details: AttentionDetail[];
};

export type ModuleAttention = {
  network_id: number | null;
  /** Most severe first. */
  items: AttentionItem[];
  /** Modules whose status could not be read: they are not "fine", they are unknown. */
  unavailable: string[];
};

/** Pending work per module, read when the launcher opens and refreshed while it stays open. */
export function useModuleAttention(networkId: number | null, open: boolean) {
  return useQuery<ModuleAttention>({
    queryKey: ["module-attention", networkId],
    queryFn: async () =>
      (await apiClient.get<ModuleAttention>("/modules/attention", { params: networkId == null ? {} : { network_id: networkId } }))
        .data,
    enabled: open && !DEMO_MODE,
    staleTime: 15_000,
    refetchInterval: open ? 60_000 : false,
  });
}
