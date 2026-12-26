// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// TIPOS DE DATOS PARA EL BALANCE HÍDRICO (R23: Comentarios en español, R4: TS Strict)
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
// HOOK useBalanceHidrico — solo datos de GET /water-balance/nrw (Semana 1, R4)
//
// - Sin históricos de contingencia ni toasts de "modo local".
// - Sin sectores: el backend no sectoriza (no hay DMA/macromedición por
//   sector); antes se repartía el caudal con pesos e IANC fijos inventados.
// - Importante: hoy el backend calcula el IANC a partir de la SIMULACIÓN, no
//   de macromedición vs facturación. La UI debe rotularlo como estimación.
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
      const lastRecord = history[0] ?? null; // orden DESC: el primero es el último
      return {
        network: lastRecord?.network ?? networkCode ?? "",
        lastRecord,
        sectors: [],
        history,
      };
    },
    refetchInterval: 1800000, // Balance regulatorio: cada 30 min
    staleTime: 900000,
  });
}
