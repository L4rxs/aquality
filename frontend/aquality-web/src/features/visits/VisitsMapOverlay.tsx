// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useRef } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { frameWhenMarginsSettle, NUMBER_PREFIX, useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";

const SRC = "visitas-puntos";

/** Un punto del plan (o de la vista previa) para el mapa. */
export type MapPoint = {
  node_id: string;
  /** Número del punto, el mismo de la tabla y del PDF. `null`: sugerido sin elegir. */
  number: number | null;
  lat: number | null;
  lon: number | null;
};

// Sugerencias sin elegir: anillo tenue. Elegidos y puntos del plan: ficha con su
// número. Todo neutro (medir no es un estado anormal, DESIGN.md).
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
        // El 1 encima del 2 cuando se tocan
        "symbol-sort-key": ["-", 0, ["get", "number"]],
      },
    },
  },
];

/**
 * Puntos de la visita en el mapa, numerados igual que en la tabla y en la hoja
 * PDF. Antes de crear el plan muestra las sugerencias (las elegidas con el
 * número que tendrán). El mapa se encuadra a los puntos una vez por plan o por
 * vista previa, no en cada sondeo.
 *
 * `clave` identifica qué se muestra (p. ej. `plan-12` o `previa-3`): cuando
 * cambia, se vuelve a encuadrar.
 */
export default function VisitsMapOverlay({ points, key }: { points: MapPoint[] | null; key: string | null }) {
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

  // Encuadrar a los puntos una vez por plan o vista previa
  const framed = useRef<string | null>(null);
  const cancel = useRef<(() => void) | null>(null);
  useEffect(() => () => cancel.current?.(), []);
  useEffect(() => {
    if (!mapInstance || !key || withLocation.length === 0 || framed.current === key) return;
    framed.current = key;
    // El sondeo trae puntos nuevos cada pocos segundos: solo se cancela al salir o por otro plan
    cancel.current?.();
    cancel.current = frameWhenMarginsSettle(
      mapInstance,
      withLocation.map((p) => [p.lon, p.lat]),
      // A la derecha va la columna de controles del mapa (≈ 70 px): margen mayor
      { padding: { top: 70, bottom: 70, left: 60, right: 110 }, maxZoom: 16 }
    );
  }, [mapInstance, key, withLocation]);

  return null;
}
