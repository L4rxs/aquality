// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";

export type Severidad = "incumple" | "advertencia" | "informativo";
export type TipoFuente = "normativa" | "criterio_tecnico" | "criterio_operativo";

export const TIPO_FUENTE_TXT: Record<TipoFuente, string> = {
  normativa: "Normativa",
  criterio_tecnico: "Criterio técnico",
  criterio_operativo: "Criterio operativo",
};

export type Hallazgo = {
  escenario: string;
  regla_codigo: string | null;
  articulo: string | null;
  /** F27: tipo de fuente de la regla (solo "normativa" puede rechazar). */
  tipo_fuente?: TipoFuente | null;
  severidad: Severidad;
  elemento_tipo: string;
  elemento_id: string;
  valor: number | null;
  limite: number | null;
  unidad: string | null;
  hora: number | null;
  mensaje: string;
  lon: number | null;
  lat: number | null;
};

/** Red del proyecto auditado: nodos (Point) y tramos (LineString) con su id. */
export type GeoJSONRed = {
  type: "FeatureCollection";
  features: GeoJSON.Feature<GeoJSON.Point | GeoJSON.LineString, { id: string; [key: string]: unknown }>[];
};

type AuditoriaMapaState = {
  /** Red del proyecto (EPSG:4326) que se dibuja en el mapa */
  red: GeoJSONRed | null;
  hallazgos: Hallazgo[];
  severidadesVisibles: Severidad[];
  hallazgoActivo: Hallazgo | null;
  setRed: (red: GeoJSONRed | null) => void;
  setHallazgos: (h: Hallazgo[]) => void;
  toggleSeveridad: (s: Severidad) => void;
  setHallazgoActivo: (h: Hallazgo | null) => void;
  limpiar: () => void;
};

export const useAuditoriaMapa = create<AuditoriaMapaState>((set) => ({
  red: null,
  hallazgos: [],
  severidadesVisibles: ["incumple", "advertencia", "informativo"],
  hallazgoActivo: null,
  setRed: (red) => set({ red }),
  setHallazgos: (hallazgos) => set({ hallazgos }),
  toggleSeveridad: (s) =>
    set((st) => ({
      severidadesVisibles: st.severidadesVisibles.includes(s)
        ? st.severidadesVisibles.filter((x) => x !== s)
        : [...st.severidadesVisibles, s],
    })),
  setHallazgoActivo: (hallazgoActivo) => set({ hallazgoActivo }),
  limpiar: () => set({ red: null, hallazgos: [], hallazgoActivo: null }),
}));
