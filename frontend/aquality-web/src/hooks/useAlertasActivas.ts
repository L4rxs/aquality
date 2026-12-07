// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

/** Alerta vigente de cualquier origen (GET /alertas?activa=true). */
export type AlertaActiva = {
  id: number;
  nodo_id: string | null;
  tipo: string;
  severidad: "critical" | "warning" | "info";
  origen: string;
  descripcion: string;
  creada_en: string;
  lat: number | null;
  lon: number | null;
};

/** Un grupo de alertas del mismo tipo, severidad y origen. */
export type GrupoAlertas = {
  clave: string;
  tipo: string;
  severidad: AlertaActiva["severidad"];
  origen: string;
  alertas: AlertaActiva[];
  nodos: string[];
  ultima: string;
};

const PRIORIDAD: Record<AlertaActiva["severidad"], number> = { critical: 0, warning: 1, info: 2 };

export const NOMBRE_TIPO: Record<string, string> = {
  presion_baja: "Presión baja",
  presion_alta: "Presión alta",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
  cloro_bajo: "Cloro bajo",
  sin_servicio: "Sin servicio",
};

export const NOMBRE_ORIGEN: Record<string, string> = {
  simulacion: "simulación",
  telemetria: "telemetría",
  ia_telemetria: "detector sobre telemetría",
  ia_sobre_simulacion: "detector sobre la simulación",
  manual: "registro manual",
};

function severidadDe(s: string): AlertaActiva["severidad"] {
  return s === "critical" || s === "alta" ? "critical" : s === "warning" ? "warning" : "info";
}

/**
 * Agrupa las alertas por tipo, severidad y origen. Orden: alarmas primero,
 * luego advertencias e informativas; dentro de cada severidad, el grupo más
 * numeroso y después el más reciente.
 */
export function agruparAlertas(alertas: AlertaActiva[]): GrupoAlertas[] {
  const grupos = new Map<string, GrupoAlertas>();
  for (const a of alertas) {
    const clave = `${a.severidad}|${a.tipo}|${a.origen}`;
    const g = grupos.get(clave) ?? { clave, tipo: a.tipo, severidad: a.severidad, origen: a.origen, alertas: [], nodos: [], ultima: a.creada_en };
    g.alertas.push(a);
    if (a.nodo_id && !g.nodos.includes(a.nodo_id)) g.nodos.push(a.nodo_id);
    if (a.creada_en > g.ultima) g.ultima = a.creada_en;
    grupos.set(clave, g);
  }
  return [...grupos.values()].sort(
    (x, y) =>
      PRIORIDAD[x.severidad] - PRIORIDAD[y.severidad] ||
      y.alertas.length - x.alertas.length ||
      y.ultima.localeCompare(x.ultima)
  );
}

/** Alertas vigentes de la red, de todos los orígenes, para la vista agrupada. */
export function useAlertasActivas(redId: number | null) {
  return useQuery<AlertaActiva[]>({
    queryKey: ["alertas-activas", redId],
    enabled: redId != null,
    queryFn: async () => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any -- respuesta de /alertas sin tipo generado
      const { data } = await apiClient.get<{ alertas: any[] }>("/alertas", {
        params: { activa: true, limit: 200, red_id: redId },
      });
      return (data.alertas ?? []).map((a) => ({
        id: a.id,
        nodo_id: a.nodo_id ?? null,
        tipo: a.tipo,
        severidad: severidadDe(a.severidad),
        origen: a.origen ?? "manual",
        descripcion: a.descripcion,
        creada_en: a.created_at,
        lat: typeof a.lat === "number" ? a.lat : null,
        lon: typeof a.lon === "number" ? a.lon : null,
      }));
    },
    refetchInterval: 60_000,
    staleTime: 45_000,
  });
}
