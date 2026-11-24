"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import type { DetalleCalibracion } from "@/hooks/useCalibracion";

const SRC = "calibracion-nodos";
const L_AJUSTADO = "calibracion-nodos-ajustados";
const L_LIMITADO = "calibracion-nodos-limitados";
const CAPAS = [L_LIMITADO, L_AJUSTADO];

/**
 * Nodos ajustados por el candidato, en el mapa (DESIGN.md): anillo claro de
 * selección (neutro: ajustar no es anormal) y ▲ ámbar donde el factor se
 * limitó al rango permitido (la facturación pedía más o menos de lo que se
 * aplicó). Lo demás no se dibuja sobre la red.
 */
export default function CalibracionMapOverlay({ detalle }: { detalle: DetalleCalibracion | null }) {
  const { mapInstance } = useMapInstanceStore();

  const datos = useMemo(() => {
    if (!detalle) return null;
    return {
      type: "FeatureCollection" as const,
      features: detalle.nodos
        .filter((n) => n.lon != null && n.lat != null)
        .map((n) => ({
          type: "Feature" as const,
          geometry: { type: "Point" as const, coordinates: [n.lon as number, n.lat as number] },
          properties: { id: n.nodo_id, limitado: n.fue_limitado === true },
        })),
    };
  }, [detalle]);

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
          id: L_AJUSTADO, type: "circle", source: SRC,
          paint: {
            "circle-radius": 7, "circle-color": MAP_COLORS.base, "circle-opacity": 0,
            "circle-stroke-color": MAP_COLORS.selection, "circle-stroke-width": 2.5,
          },
        });
      }
      if (!map.getLayer(L_LIMITADO) && map.hasImage("triangle-sdf")) {
        map.addLayer({
          id: L_LIMITADO, type: "symbol", source: SRC, filter: ["==", ["get", "limitado"], true],
          layout: { "icon-image": "triangle-sdf", "icon-size": 0.4, "icon-allow-overlap": true, "icon-ignore-placement": true },
          paint: { "icon-color": MAP_COLORS.warning, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1 },
        });
      }
    };
    aplicar();
    map.on("styledata", aplicar);
    return () => {
      map.off("styledata", aplicar);
    };
  }, [mapInstance, datos]);

  // Retirar las capas al salir de /calibracion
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
