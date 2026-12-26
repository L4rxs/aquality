// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useRef } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { frameWhenMarginsSettle, NUMBER_PREFIX, useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";

const SRC = "visitas-puntos";

/** A point of the plan (or of the preview) for the map. */
export type MapPoint = {
  node_id: string;
  /** Number of the point, the same as in the table and the PDF. `null`: suggested but not chosen. */
  number: number | null;
  lat: number | null;
  lon: number | null;
};

// Suggestions not chosen: faint ring. Chosen points and points of the plan: a token with their
// number. All neutral (measuring is not an abnormal state, DESIGN.md).
const LAYERS: GroupedLayer[] = [
  {
    group: "resultados",
    spec: {
      id: "visitas-puntos-sin-elegir", type: "circle", source: SRC, filter: ["!", ["has", "number"]],
      paint: {
        "circle-radius": 6, "circle-color": MAP_COLORS.base, "circle-opacity": 0,
        "circle-stroke-color": MAP_COLORS.pipeHover, "circle-stroke-width": 1.5,
      },
    },
  },
  {
    group: "simbolos",
    spec: {
      id: "visitas-puntos-numero", type: "symbol", source: SRC, filter: ["has", "number"],
      layout: {
        "icon-image": ["concat", NUMBER_PREFIX, ["to-string", ["get", "number"]]],
        "icon-allow-overlap": true, "icon-ignore-placement": true,
        // 1 on top of 2 when they touch
        "symbol-sort-key": ["-", 0, ["get", "number"]],
      },
    },
  },
];

/**
 * Points of the visit on the map, numbered as in the table and the PDF sheet. Before creating the
 * plan it shows the suggestions (the chosen ones with the number they will have). The map is framed
 * to the points once per plan or per preview, not on each poll.
 *
 * `viewKey` identifies what is shown (e.g. `plan-12` or `previa-3`): when it changes, it is framed
 * again.
 */
export default function VisitsMapOverlay({ points, viewKey }: { points: MapPoint[] | null; viewKey: string | null }) {
  const { mapInstance } = useMapInstanceStore();

  const withLocation = useMemo(
    () => (points ?? []).filter((p): p is MapPoint & { lat: number; lon: number } => p.lon != null && p.lat != null),
    [points]
  );

  const data = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!points) return null;
    return {
      type: "FeatureCollection",
      features: withLocation.map((p) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
        properties: p.number != null ? { id: p.node_id, number: p.number } : { id: p.node_id },
      })),
    };
  }, [points, withLocation]);

  useGeoJSONLayer(mapInstance, { source: SRC, data, layers: LAYERS });

  // Frame the points once per plan or preview
  const framed = useRef<string | null>(null);
  const cancel = useRef<(() => void) | null>(null);
  useEffect(() => () => cancel.current?.(), []);
  useEffect(() => {
    if (!mapInstance || !viewKey || withLocation.length === 0 || framed.current === viewKey) return;
    framed.current = viewKey;
    // The polling brings new points every few seconds: it is only cancelled on leaving or for
    // another plan
    cancel.current?.();
    cancel.current = frameWhenMarginsSettle(
      mapInstance,
      withLocation.map((p) => [p.lon, p.lat]),
      // The column of map controls goes on the right (≈ 70 px): larger margin
      { padding: { top: 70, bottom: 70, left: 60, right: 110 }, maxZoom: 16 }
    );
  }, [mapInstance, viewKey, withLocation]);

  return null;
}
