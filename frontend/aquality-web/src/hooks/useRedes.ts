// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { useMapStore, type NetworkConfig } from "@/store/mapStore";
import { DEMO_MODE } from "@/lib/demo";
import { getDemoRedes } from "@/lib/demo/overviewDemo";

export type RedDisponible = {
  id: number;
  codigo: string;
  nombre: string;
  activo: boolean;
  /** Red de demostración: no es el modelo del operador (F25). Se muestra en la interfaz y los PDF. */
  es_demostracion?: boolean;
  /** Cambia en cada importación: va en la URL de las teselas de la red (paso 0A de F27). */
  teselas_version?: string;
  total_nodos: number;
  total_tuberias: number;
  // bbox [minx, miny, maxx, maxy] y centro [x, y] en EPSG:4326 (null sin nodos)
  bbox: [number, number, number, number] | null;
  centro: [number, number] | null;
};

export const REDES_QUERY_KEY = ["redes-disponibles"];

/** Lista dinamica de redes desde GET /api/v1/municipios/. */
export function useRedes() {
  return useQuery<RedDisponible[]>({
    queryKey: REDES_QUERY_KEY,
    queryFn: async () => {
      if (DEMO_MODE) return getDemoRedes();

      const { data } = await apiClient.get<RedDisponible[]>("/municipios/");
      return data;
    },
    staleTime: 60000,
  });
}

export function useInvalidateRedes() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: REDES_QUERY_KEY });
}

function zoomForBbox(bbox: [number, number, number, number] | null): number {
  if (!bbox) return 14;
  const span = Math.max(bbox[2] - bbox[0], bbox[3] - bbox[1]);
  if (span > 0.5) return 10;
  if (span > 0.2) return 11.5;
  if (span > 0.08) return 13;
  if (span > 0.03) return 14;
  return 15;
}

/** Registra las redes del backend en el store del mapa (centro real + zoom). */
export function RedesMapSync() {
  const { data } = useRedes();
  const register = useMapStore((s) => s.registerNetworkConfigs);
  useEffect(() => {
    if (!data) return;
    const configs: NetworkConfig[] = data.map((r) => ({
      id: r.id,
      name: r.nombre,
      center: r.centro ?? [-75.7924, 8.8842],
      zoom: zoomForBbox(r.bbox),
      teselasVersion: r.teselas_version,
    }));
    register(configs);
  }, [data, register]);
  return null;
}

/** Código de municipio (p. ej. 'cerete') para un id, resuelto con las redes reales. */
export function useCodigoMunicipio(municipioId: number | null | undefined): string | null {
  const { data } = useRedes();
  if (municipioId == null) return null;
  return data?.find((r) => r.id === municipioId)?.codigo ?? null;
}
