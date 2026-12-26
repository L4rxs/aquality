// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useMemo } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { HALO_SIMBOLO, MAP_COLORS, TAMANO_ESTADO } from "@/lib/maplibre/styles";
import { useCapaGeoJSON, type CapaEnGrupo } from "@/lib/maplibre/layers";
import type { DetalleCalibracion } from "@/hooks/useCalibrations";

const SRC = "calibracion-nodos";

// Anillo neutro en "resultados" (encima de la red) y ▲ en "símbolos": el orden
// no depende de cuándo llegue cada cosa (ver lib/maplibre/layers.ts).
const CAPAS: CapaEnGrupo[] = [
  {
    grupo: "resultados",
    spec: {
      id: "calibracion-nodos-ajustados", type: "circle", source: SRC,
      paint: {
        "circle-radius": 7, "circle-color": MAP_COLORS.base, "circle-opacity": 0,
        "circle-stroke-color": MAP_COLORS.selection, "circle-stroke-width": 2.5,
      },
    },
  },
  {
    grupo: "simbolos",
    spec: {
      id: "calibracion-nodos-limitados", type: "symbol", source: SRC, filter: ["==", ["get", "limitado"], true],
      layout: { "icon-image": "triangle-sdf", "icon-size": TAMANO_ESTADO, "icon-allow-overlap": true, "icon-ignore-placement": true },
      paint: { "icon-color": MAP_COLORS.warning, ...HALO_SIMBOLO },
    },
  },
];

/**
 * Nodos ajustados por el candidato, en el mapa (DESIGN.md): anillo claro de
 * selección (neutro: ajustar no es anormal) y ▲ ámbar donde el factor se
 * limitó al rango permitido (la facturación pedía más o menos de lo que se
 * aplicó). Lo demás no se dibuja sobre la red.
 */
export default function CalibracionMapOverlay({ detalle }: { detalle: DetalleCalibracion | null }) {
  const { mapInstance } = useMapInstanceStore();

  const datos = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!detalle) return null;
    return {
      type: "FeatureCollection",
      features: detalle.nodos
        .filter((n) => n.lon != null && n.lat != null)
        .map((n) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon as number, n.lat as number] },
          properties: { id: n.nodo_id, limitado: n.fue_limitado === true },
        })),
    };
  }, [detalle]);

  useCapaGeoJSON(mapInstance, { fuente: SRC, datos, capas: CAPAS });
  return null;
}
