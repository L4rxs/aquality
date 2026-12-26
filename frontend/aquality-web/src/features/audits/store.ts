// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { create } from "zustand";

export type Severity = "incumple" | "advertencia" | "informativo";
export type SourceType = "normativa" | "criterio_tecnico" | "criterio_operativo";

export const SOURCE_TYPE_TEXT: Record<SourceType, string> = {
  normativa: "Normativa",
  criterio_tecnico: "Criterio técnico",
  criterio_operativo: "Criterio operativo",
};

export type Finding = {
  scenario: string;
  rule_code: string | null;
  article: string | null;
  /** F27: tipo de fuente de la regla (solo "normativa" puede rechazar). */
  source_type?: SourceType | null;
  severity: Severity;
  element_type: string;
  element_id: string;
  value: number | null;
  limit: number | null;
  unit: string | null;
  hour: number | null;
  message: string;
  lon: number | null;
  lat: number | null;
};

/** Red del proyecto auditado: nodos (Point) y tramos (LineString) con su id. */
export type NetworkGeoJSON = {
  type: "FeatureCollection";
  features: GeoJSON.Feature<GeoJSON.Point | GeoJSON.LineString, { id: string; [key: string]: unknown }>[];
};

type MapAuditState = {
  /** Red del proyecto (EPSG:4326) que se dibuja en el mapa */
  network: NetworkGeoJSON | null;
  findings: Finding[];
  visibleSeverities: Severity[];
  activeFinding: Finding | null;
  setNetwork: (network: NetworkGeoJSON | null) => void;
  setFindings: (h: Finding[]) => void;
  toggleSeverity: (s: Severity) => void;
  setActiveFinding: (h: Finding | null) => void;
  clear: () => void;
};

export const useMapAudit = create<MapAuditState>((set) => ({
  network: null,
  findings: [],
  visibleSeverities: ["incumple", "advertencia", "informativo"],
  activeFinding: null,
  setNetwork: (network) => set({ network }),
  setFindings: (findings) => set({ findings }),
  toggleSeverity: (s) =>
    set((st) => ({
      visibleSeverities: st.visibleSeverities.includes(s)
        ? st.visibleSeverities.filter((x) => x !== s)
        : [...st.visibleSeverities, s],
    })),
  setActiveFinding: (activeFinding) => set({ activeFinding }),
  clear: () => set({ network: null, findings: [], activeFinding: null }),
}));
