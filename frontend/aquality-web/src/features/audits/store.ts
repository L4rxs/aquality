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
  /** F27: source type of the rule (only "normativa" can reject). */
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

/** Network of the audited project: nodes (Point) and pipes (LineString) with their id. */
export type NetworkGeoJSON = {
  type: "FeatureCollection";
  features: GeoJSON.Feature<GeoJSON.Point | GeoJSON.LineString, { id: string; [key: string]: unknown }>[];
};

type MapAuditState = {
  /** Network of the project (EPSG:4326) drawn on the map */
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
