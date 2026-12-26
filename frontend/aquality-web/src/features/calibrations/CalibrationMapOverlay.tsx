// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useMemo } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { SYMBOL_HALO, MAP_COLORS, STATUS_SIZE } from "@/lib/maplibre/styles";
import { useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import type { CalibrationDetail } from "@/hooks/useCalibrations";

const SRC = "calibracion-nodos";

// Neutral ring in "resultados" (above the network) and ▲ in "simbolos": the order does not depend
// on when each thing arrives (see lib/maplibre/layers.ts).
const LAYERS: GroupedLayer[] = [
  {
    group: "resultados",
    spec: {
      id: "calibracion-nodos-ajustados", type: "circle", source: SRC,
      paint: {
        "circle-radius": 7, "circle-color": MAP_COLORS.base, "circle-opacity": 0,
        "circle-stroke-color": MAP_COLORS.selection, "circle-stroke-width": 2.5,
      },
    },
  },
  {
    group: "simbolos",
    spec: {
      id: "calibracion-nodos-limitados", type: "symbol", source: SRC, filter: ["==", ["get", "limited"], true],
      layout: { "icon-image": "triangle-sdf", "icon-size": STATUS_SIZE, "icon-allow-overlap": true, "icon-ignore-placement": true },
      paint: { "icon-color": MAP_COLORS.warning, ...SYMBOL_HALO },
    },
  },
];

/**
 * Nodes adjusted by the candidate, on the map (DESIGN.md): light selection ring (neutral: adjusting
 * is not abnormal) and amber ▲ where the factor was limited to the allowed range (the billing asked
 * for more or less than what was applied). Nothing else is drawn over the network.
 */
export default function CalibrationMapOverlay({ detail }: { detail: CalibrationDetail | null }) {
  const { mapInstance } = useMapInstanceStore();

  const data = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!detail) return null;
    return {
      type: "FeatureCollection",
      features: detail.nodes
        .filter((n) => n.lon != null && n.lat != null)
        .map((n) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon as number, n.lat as number] },
          properties: { id: n.node_id, limited: n.was_clamped === true },
        })),
    };
  }, [detail]);

  useGeoJSONLayer(mapInstance, { source: SRC, data, layers: LAYERS });
  return null;
}
