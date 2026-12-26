// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

// Estado de presión de la red según la última simulación (paso 0 de F9).
// Única fuente del panel de /mapa, del contador de la barra superior y de los
// ■/▲ de presión en el mapa: las alertas agrupadas vigentes de F5 con sus
// nodos y los umbrales de auditoria_reglas (GET /red/estado-presion).

export type NodoFuera = { nodo_id: string; presion_mca: number };

export type ResumenPresion = {
  /** Nodos fuera del umbral; `null` si no hay regla (p. ej. red sin población). */
  conteo: number | null;
  sin_regla: boolean;
  nota?: string | null;
  evaluados: number | null;
  umbral_mca: number | null;
  periodo: { inicio: string; fin: string } | null;
  nodos: NodoFuera[];
  /** false si los resultados del periodo cambiaron después de la alerta (el mapa marca los actuales). */
  nodos_coinciden?: boolean;
};

export type AlertaPresion = {
  id: number;
  tipo: "presion_baja" | "presion_alta";
  severidad: string;
  descripcion: string;
  accion_sugerida: string | null;
  creada_en: string;
  periodo: { inicio: string; fin: string } | null;
  nodos_afectados: number | null;
  peores: NodoFuera[];
};

export type EstadoPresion = {
  red_id: number;
  fuente: string;
  umbrales: { minima: number | null; maxima: number | null };
  bajo_minimo: ResumenPresion;
  sobre_maximo: ResumenPresion;
  alertas: AlertaPresion[];
};

export function useEstadoPresion(redId: number | null | undefined) {
  return useQuery<EstadoPresion>({
    queryKey: ["estado-presion", redId],
    queryFn: async () =>
      (await apiClient.get<EstadoPresion>("/red/estado-presion", { params: { red_id: redId } })).data,
    // Sin red elegida no hay estado (nunca una red supuesta); la demo no tiene API.
    enabled: redId != null && !DEMO_MODE,
    // La simulación es horaria: refrescar cada 5 min basta.
    refetchInterval: 300_000,
    staleTime: 60_000,
  });
}
