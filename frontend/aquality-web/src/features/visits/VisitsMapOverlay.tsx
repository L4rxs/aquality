// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useRef } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { encuadrarTrasMargenes, PREFIJO_NUMERO, useCapaGeoJSON, type CapaEnGrupo } from "@/lib/maplibre/layers";

const SRC = "visitas-puntos";

/** Un punto del plan (o de la vista previa) para el mapa. */
export type PuntoMapa = {
  nodo_id: string;
  /** Número del punto, el mismo de la tabla y del PDF. `null`: sugerido sin elegir. */
  numero: number | null;
  lat: number | null;
  lon: number | null;
};

// Sugerencias sin elegir: anillo tenue. Elegidos y puntos del plan: ficha con su
// número. Todo neutro (medir no es un estado anormal, DESIGN.md).
const CAPAS: CapaEnGrupo[] = [
  {
    grupo: "resultados",
    spec: {
      id: "visitas-puntos-sin-elegir", type: "circle", source: SRC, filter: ["!", ["has", "numero"]],
      paint: {
        "circle-radius": 6, "circle-color": MAP_COLORS.base, "circle-opacity": 0,
        "circle-stroke-color": MAP_COLORS.pipeHover, "circle-stroke-width": 1.5,
      },
    },
  },
  {
    grupo: "simbolos",
    spec: {
      id: "visitas-puntos-numero", type: "symbol", source: SRC, filter: ["has", "numero"],
      layout: {
        "icon-image": ["concat", PREFIJO_NUMERO, ["to-string", ["get", "numero"]]],
        "icon-allow-overlap": true, "icon-ignore-placement": true,
        // El 1 encima del 2 cuando se tocan
        "symbol-sort-key": ["-", 0, ["get", "numero"]],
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
export default function VisitasMapOverlay({ puntos, clave }: { puntos: PuntoMapa[] | null; clave: string | null }) {
  const { mapInstance } = useMapInstanceStore();

  const conUbicacion = useMemo(
    () => (puntos ?? []).filter((p): p is PuntoMapa & { lat: number; lon: number } => p.lon != null && p.lat != null),
    [puntos]
  );

  const datos = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!puntos) return null;
    return {
      type: "FeatureCollection",
      features: conUbicacion.map((p) => ({
        type: "Feature",
        geometry: { type: "Point", coordinates: [p.lon, p.lat] },
        properties: p.numero != null ? { id: p.nodo_id, numero: p.numero } : { id: p.nodo_id },
      })),
    };
  }, [puntos, conUbicacion]);

  useCapaGeoJSON(mapInstance, { fuente: SRC, datos, capas: CAPAS });

  // Encuadrar a los puntos una vez por plan o vista previa
  const encuadrado = useRef<string | null>(null);
  const cancelar = useRef<(() => void) | null>(null);
  useEffect(() => () => cancelar.current?.(), []);
  useEffect(() => {
    if (!mapInstance || !clave || conUbicacion.length === 0 || encuadrado.current === clave) return;
    encuadrado.current = clave;
    // El sondeo trae puntos nuevos cada pocos segundos: solo se cancela al salir o por otro plan
    cancelar.current?.();
    cancelar.current = encuadrarTrasMargenes(
      mapInstance,
      conUbicacion.map((p) => [p.lon, p.lat]),
      // A la derecha va la columna de controles del mapa (≈ 70 px): margen mayor
      { padding: { top: 70, bottom: 70, left: 60, right: 110 }, maxZoom: 16 }
    );
  }, [mapInstance, clave, conUbicacion]);

  return null;
}
