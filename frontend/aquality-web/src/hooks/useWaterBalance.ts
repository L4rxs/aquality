// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// DATA TYPES OF THE WATER BALANCE (R4: TS Strict)
// ──────────────────────────────────────────────────────────────────────

export type SectorBalance = {
  id: string;
  name: string;
  inflow_ls: number;
  billed_flow_ls: number;
  lost_flow_ls: number;
  nrw_pct: number;
  sspd_alert: boolean;
};

export type NetworkBalance = {
  timestamp: string;
  network: string;
  inflow_ls: number;
  billed_ls: number;
  lost_ls: number;
  nrw_pct: number;
  sspd_alert: boolean;
};

export type CompleteBalance = {
  network: string;
  lastRecord: NetworkBalance | null;
  sectors: SectorBalance[];
  history: NetworkBalance[];
};

// ──────────────────────────────────────────────────────────────────────
// HOOK useWaterBalance — only data from GET /water-balance/nrw (Week 1, R4)
//
// - Without contingency histories or "modo local" toasts.
// - Without sectors: the backend does not split into sectors (there is no DMA/bulk metering per
//   sector); the flow used to be shared out with invented fixed weights and losses.
// - Important: today the backend computes the non-revenue water from the SIMULATION, not from bulk
//   metering vs billing. The UI must label it as an estimate.
// ──────────────────────────────────────────────────────────────────────

export function useWaterBalance(networkCode: string | null) {
  return useQuery<CompleteBalance>({
    queryKey: ["water-balance", networkCode],
    enabled: !!networkCode,
    queryFn: async () => {
      const response = await apiClient.get<{ total: number; data: NetworkBalance[] }>("/water-balance/nrw", {
        params: { network_code: networkCode },
      });
      const history: NetworkBalance[] = (response.data?.data ?? []).map((d) => ({
        timestamp: d.timestamp,
        network: d.network,
        inflow_ls: d.inflow_ls,
        billed_ls: d.billed_ls,
        lost_ls: d.lost_ls,
        nrw_pct: d.nrw_pct,
        sspd_alert: d.sspd_alert,
      }));
      const lastRecord = history[0] ?? null; // DESC order: the first one is the last record
      return {
        network: lastRecord?.network ?? networkCode ?? "",
        lastRecord,
        sectors: [],
        history,
      };
    },
    refetchInterval: 1800000, // Regulatory balance: every 30 min
    staleTime: 900000,
  });
}
