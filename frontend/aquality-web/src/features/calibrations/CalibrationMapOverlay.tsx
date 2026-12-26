// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useMemo } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { SYMBOL_HALO, MAP_COLORS, STATUS_SIZE } from "@/lib/maplibre/styles";
import { useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import type { CalibrationDetail } from "@/hooks/useCalibrations";

const SRC = "calibracion-nodos";

// Anillo neutro en "resultados" (encima de la red) y ▲ en "símbolos": el orden
// no depende de cuándo llegue cada cosa (ver lib/maplibre/layers.ts).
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
 * Nodos ajustados por el candidato, en el mapa (DESIGN.md): anillo claro de
 * selección (neutro: ajustar no es anormal) y ▲ ámbar donde el factor se
 * limitó al rango permitido (la facturación pedía más o menos de lo que se
 * aplicó). Lo demás no se dibuja sobre la red.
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
