"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import type { DetallePlan } from "@/hooks/useVisitas";

const SRC = "visitas-puntos";
const L_PUNTO = "visitas-puntos-anillo";
const CAPAS = [L_PUNTO];

/**
 * Puntos del plan de visita en el mapa (DESIGN.md): anillo claro de selección,
 * neutro (medir no es un estado anormal). Lo demás no se dibuja.
 */
export default function VisitasMapOverlay({ plan }: { plan: DetallePlan | null }) {
  const { mapInstance } = useMapInstanceStore();

  const datos = useMemo(() => {
    if (!plan) return null;
    return {
      type: "FeatureCollection" as const,
      features: plan.puntos
        .filter((p) => p.lon != null && p.lat != null)
        .map((p) => ({
          type: "Feature" as const,
          geometry: { type: "Point" as const, coordinates: [p.lon as number, p.lat as number] },
          properties: { id: p.nodo_id, numero: p.numero },
        })),
    };
  }, [plan]);

  useEffect(() => {
    const map = mapInstance;
    if (!map) return;
    const limpiar = () => {
      if (!map.style) return;
      for (const l of CAPAS) if (map.getLayer(l)) map.removeLayer(l);
      if (map.getSource(SRC)) map.removeSource(SRC);
    };
    if (!datos) {
      limpiar();
      return;
    }
    const aplicar = () => {
      if (!map.isStyleLoaded()) return;
      const src = map.getSource(SRC) as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData(datos);
      } else {
        map.addSource(SRC, { type: "geojson", data: datos });
        map.addLayer({
          id: L_PUNTO, type: "circle", source: SRC,
          paint: {
            "circle-radius": 8, "circle-color": MAP_COLORS.base, "circle-opacity": 0,
            "circle-stroke-color": MAP_COLORS.selection, "circle-stroke-width": 2.5,
          },
        });
      }
    };
    aplicar();
    map.on("styledata", aplicar);
    return () => {
      map.off("styledata", aplicar);
    };
  }, [mapInstance, datos]);

  // Retirar las capas al salir de /visitas
  useEffect(() => {
    const map = mapInstance;
    return () => {
      if (!map || !map.style) return;
      for (const l of CAPAS) if (map.getLayer(l)) map.removeLayer(l);
      if (map.getSource(SRC)) map.removeSource(SRC);
    };
  }, [mapInstance]);

  return null;
}
