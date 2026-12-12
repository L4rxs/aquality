// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { traerTodasLasPaginas } from "@/lib/api/paginar";
import { useMapStore } from "@/store/mapStore";

export type NivelConfianza = 0 | 1 | 2 | 3;

export type NodoRed = {
  id: string;
  tipo: string;
  elevacion: number | null;
  demanda_base: number | null;
  lat: number | null;
  lon: number | null;
  // Confianza hidráulica (Semana 2)
  nivel: NivelConfianza;
  nivel_confianza: "topologia" | "simulado" | "calibrado_facturacion" | "validado_campo";
  confianza_calculada: boolean;
  presion_min_estimada: number | null;
  presion_max_estimada: number | null;
  presion_referencia: number | null;
  hora_referencia: number | null;
  ultima_validacion: string | null;
  delta_mca: number | null;
};

const num = (v: unknown) => (typeof v === "number" ? v : null);

/** Red activo, con el mismo criterio que la TopBar (sin selección → red 1). */
export function useRedActivaId(): number {
  const selected = useMapStore((s) => s.selectedNetworkId);
  return selected ?? 1;
}

/** Nodos REALES de la red activa (GET /red/nodos), todas las páginas: sin tope de tamaño (F25). */
export function useNodosRed(redId: number) {
  return useQuery<NodoRed[]>({
    queryKey: ["nodos-red", redId],
    queryFn: async () => {
      const features = await traerTodasLasPaginas("/red/nodos", { red_id: redId });
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      return features.map((f: any) => {
        const p = f.properties ?? {};
        const c = f.geometry?.coordinates;
        return {
          id: String(p.id),
          tipo: String(p.tipo ?? "junction"),
          elevacion: num(p.elevacion),
          demanda_base: num(p.demanda_base),
          lon: Array.isArray(c) ? Number(c[0]) : null,
          lat: Array.isArray(c) ? Number(c[1]) : null,
          nivel: (typeof p.nivel === "number" ? p.nivel : 0) as NivelConfianza,
          nivel_confianza: p.nivel_confianza ?? "topologia",
          confianza_calculada: !!p.confianza_calculada,
          presion_min_estimada: num(p.presion_min_estimada),
          presion_max_estimada: num(p.presion_max_estimada),
          presion_referencia: num(p.presion_referencia),
          hora_referencia: num(p.hora_referencia),
          ultima_validacion: p.ultima_validacion ?? null,
          delta_mca: num(p.delta_mca),
        };
      });
    },
    staleTime: 300000,
  });
}

export type PuntoSerie = { timestamp: string; presion_mca: number | null; demanda_lps: number | null };

/** Serie horaria simulada REAL del nodo (GET /red/nodos/{id}/serie). */
export function useSerieNodo(nodoId: string | null, redId: number, horas = 24) {
  return useQuery<PuntoSerie[]>({
    queryKey: ["serie-nodo", redId, nodoId, horas],
    enabled: !!nodoId,
    queryFn: async () => {
      const { data } = await apiClient.get(`/red/nodos/${encodeURIComponent(nodoId!)}/serie`, {
        params: { red_id: redId, horas },
      });
      return (data?.puntos ?? []) as PuntoSerie[];
    },
    staleTime: 300000,
  });
}
