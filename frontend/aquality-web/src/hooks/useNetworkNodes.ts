// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { traerTodasLasPaginas } from "@/lib/api/paginate";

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

/** Propiedades de cada feature de GET /red/nodos. */
type NodeProperties = Omit<Partial<NodoRed>, "id" | "lat" | "lon" | "nivel"> & { id: string | number; nivel?: number | null };

const num = (v: unknown) => (typeof v === "number" ? v : null);

/** Nodos REALES de la red activa (GET /red/nodos), todas las páginas: sin tope de tamaño (F25). */
export function useNodosRed(redId: number | null) {
  return useQuery<NodoRed[]>({
    queryKey: ["nodos-red", redId],
    enabled: redId != null,
    queryFn: async () => {
      const features = await traerTodasLasPaginas<NodeProperties>("/red/nodos", { red_id: redId });
      return features.map((f) => {
        const p = f.properties;
        const c = f.geometry?.type === "Point" ? f.geometry.coordinates : null;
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
export function useSerieNodo(nodoId: string | null, redId: number | null, horas = 24) {
  return useQuery<PuntoSerie[]>({
    queryKey: ["serie-nodo", redId, nodoId, horas],
    enabled: !!nodoId && redId != null,
    queryFn: async () => {
      const { data } = await apiClient.get<{ puntos: PuntoSerie[] }>(`/red/nodos/${encodeURIComponent(nodoId!)}/serie`, {
        params: { red_id: redId, horas },
      });
      return data?.puntos ?? [];
    },
    staleTime: 300000,
  });
}
