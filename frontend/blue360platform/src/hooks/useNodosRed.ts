import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useMapStore } from "@/store/mapStore";

export type NodoRed = {
  id: string;
  tipo: string;
  elevacion: number | null;
  demanda_base: number | null;
  lat: number | null;
  lon: number | null;
};

/** Municipio activo, con el mismo criterio que la TopBar (sin selección → red 1). */
export function useMunicipioActivoId(): number {
  const selected = useMapStore((s) => s.selectedNetworkId);
  return selected ?? 1;
}

/** Nodos REALES de la red activa (GET /red/nodos). */
export function useNodosRed(municipioId: number) {
  return useQuery<NodoRed[]>({
    queryKey: ["nodos-red", municipioId],
    queryFn: async () => {
      const { data } = await apiClient.get("/red/nodos", {
        params: { municipio_id: municipioId, limit: 1000 },
      });
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      return (data?.features ?? []).map((f: any) => {
        const p = f.properties ?? {};
        const c = f.geometry?.coordinates;
        return {
          id: String(p.id),
          tipo: String(p.tipo ?? "junction"),
          elevacion: typeof p.elevacion === "number" ? p.elevacion : null,
          demanda_base: typeof p.demanda_base === "number" ? p.demanda_base : null,
          lon: Array.isArray(c) ? Number(c[0]) : null,
          lat: Array.isArray(c) ? Number(c[1]) : null,
        };
      });
    },
    staleTime: 300000,
  });
}

export type PuntoSerie = { timestamp: string; presion_mca: number | null; demanda_lps: number | null };

/** Serie horaria simulada REAL del nodo (GET /red/nodos/{id}/serie). */
export function useSerieNodo(nodoId: string | null, municipioId: number, horas = 24) {
  return useQuery<PuntoSerie[]>({
    queryKey: ["serie-nodo", municipioId, nodoId, horas],
    enabled: !!nodoId,
    queryFn: async () => {
      const { data } = await apiClient.get(`/red/nodos/${encodeURIComponent(nodoId!)}/serie`, {
        params: { municipio_id: municipioId, horas },
      });
      return (data?.puntos ?? []) as PuntoSerie[];
    },
    staleTime: 300000,
  });
}
