// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// TIPOS DE DATOS PARA EL BALANCE HÍDRICO (R23: Comentarios en español, R4: TS Strict)
// ──────────────────────────────────────────────────────────────────────

export type SectorBalance = {
  id: string;
  nombre: string;
  caudal_entrada_ls: number;
  caudal_facturado_ls: number;
  caudal_perdido_ls: number;
  ianc_pct: number;
  alerta_sspd: boolean;
};

export type MunicipioBalance = {
  timestamp: string;
  municipio: string;
  entrada_ls: number;
  facturado_ls: number;
  perdido_ls: number;
  ianc_pct: number;
  alerta_sspd: boolean;
};

export type BalanceCompleto = {
  municipio: string;
  ultimoRegistro: MunicipioBalance | null;
  sectores: SectorBalance[];
  historico: MunicipioBalance[];
};

// ──────────────────────────────────────────────────────────────────────
// HOOK useBalanceHidrico — solo datos de GET /balance/ianc (Semana 1, R4)
//
// - Sin históricos de contingencia ni toasts de "modo local".
// - Sin sectores: el backend no sectoriza (no hay DMA/macromedición por
//   sector); antes se repartía el caudal con pesos e IANC fijos inventados.
// - Importante: hoy el backend calcula el IANC a partir de la SIMULACIÓN, no
//   de macromedición vs facturación. La UI debe rotularlo como estimación.
// ──────────────────────────────────────────────────────────────────────

export function useBalanceHidrico(municipioCodigo: string | null) {
  return useQuery<BalanceCompleto>({
    queryKey: ["balance-hidrico", municipioCodigo],
    enabled: !!municipioCodigo,
    queryFn: async () => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const response = await apiClient.get<{ total: number; datos: any[] }>("/balance/ianc", {
        params: { municipio: municipioCodigo },
      });
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const historico: MunicipioBalance[] = (response.data?.datos ?? []).map((d: any) => ({
        timestamp: d.timestamp,
        municipio: d.municipio,
        entrada_ls: d.entrada_ls,
        facturado_ls: d.facturado_ls,
        perdido_ls: d.perdido_ls,
        ianc_pct: d.ianc_pct,
        alerta_sspd: d.alerta_sspd,
      }));
      const ultimoRegistro = historico[0] ?? null; // orden DESC: el primero es el último
      return {
        municipio: ultimoRegistro?.municipio ?? municipioCodigo ?? "",
        ultimoRegistro,
        sectores: [],
        historico,
      };
    },
    refetchInterval: 1800000, // Balance regulatorio: cada 30 min
    staleTime: 900000,
  });
}
