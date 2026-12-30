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
  technical_alert: boolean;
};

export type NetworkBalance = {
  timestamp: string;
  network: string;
  inflow_ls: number;
  billed_ls: number;
  /** Null in the balances of the model, which cannot measure losses */
  lost_ls: number | null;
  nrw_pct: number | null;
  technical_alert: boolean;
  simulated_min_demand_lps: number | null;
};

export type CompleteBalance = {
  network: string;
  nrw_limit_pct: number | null;
  lastRecord: NetworkBalance | null;
  sectors: SectorBalance[];
  history: NetworkBalance[];
};

// ──────────────────────────────────────────────────────────────────────
// HOOK useWaterBalance — only data from GET /water-balance/nrw (Week 1, R4)
//
// - Without contingency histories or "modo local" toasts.
// - Threshold comes from audit_rules via API (`nrw_limit_pct`), never hardcoded.
// - The records come from the SIMULATION, which cannot measure losses: the loss and the non-revenue water
//   are null until there is bulk metering and billing. A 0 % would say that the network loses nothing.
// ──────────────────────────────────────────────────────────────────────

export function useWaterBalance(networkCode: string | null) {
  return useQuery<CompleteBalance>({
    queryKey: ["water-balance", networkCode],
    enabled: !!networkCode,
    queryFn: async () => {
      const response = await apiClient.get<{
        total?: number;
        nrw_limit_pct?: number | null;
        data: Array<{
          timestamp: string;
          network: string;
          inflow_ls: number;
          billed_ls: number;
          lost_ls: number | null;
          nrw_pct: number | null;
          technical_alert?: boolean;
          simulated_min_demand_lps?: number | null;
        }>;
      }>("/water-balance/nrw", {
        params: { network_code: networkCode },
      });
      const history: NetworkBalance[] = (response.data?.data ?? []).map((d) => ({
        timestamp: d.timestamp,
        network: d.network,
        inflow_ls: d.inflow_ls,
        billed_ls: d.billed_ls,
        lost_ls: d.lost_ls,
        nrw_pct: d.nrw_pct,
        technical_alert: Boolean(d.technical_alert),
        simulated_min_demand_lps:
          typeof d.simulated_min_demand_lps === "number" ? d.simulated_min_demand_lps : null,
      }));
      const lastRecord = history[0] ?? null; // DESC order: the first one is the last record
      return {
        network: lastRecord?.network ?? networkCode ?? "",
        nrw_limit_pct: typeof response.data?.nrw_limit_pct === "number" ? response.data.nrw_limit_pct : null,
        lastRecord,
        sectors: [],
        history,
      };
    },
    refetchInterval: 1800000, // Every 30 min
    staleTime: 900000,
  });
}
