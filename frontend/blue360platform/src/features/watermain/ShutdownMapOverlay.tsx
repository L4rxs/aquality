"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import type { ResultadoCierre } from "@/hooks/useShutdownAnalysis";

const SRC = "cierre-fuente";
const L_TUBO = "cierre-tubo";
const L_ELEMENTOS = "cierre-elementos";
const L_CAIDA = "cierre-nodos-caida";
const L_FORMAS = "cierre-nodos-formas";
const CAPAS = [L_FORMAS, L_CAIDA, L_ELEMENTOS, L_TUBO];

type Props = {
  selectedPipeId: string | null;
  resultado: ResultadoCierre | null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  tuberiasGeoJSON: { features: Array<{ geometry: any; properties: { id: string } }> } | null;
};

/**
 * Impacto del cierre en el mapa (DESIGN.md): la tubería y los elementos que se
 * cierran en gris claro de selección; nodos sin servicio con ■ rojo, bajo el
 * mínimo con ▲ ámbar y con caída como punto neutro. Lo que no cambia no se
 * dibuja encima del mapa base de la red.
 */
export default function ShutdownMapOverlay({ selectedPipeId, resultado, tuberiasGeoJSON }: Props) {
  const { mapInstance } = useMapInstanceStore();

  const datos = useMemo(() => {
    if (!selectedPipeId || !tuberiasGeoJSON) return null;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const features: any[] = [];
    const geomTubo = new Map(tuberiasGeoJSON.features.map((f) => [f.properties.id, f.geometry]));
    const g = geomTubo.get(selectedPipeId);
    if (g) features.push({ type: "Feature", geometry: g, properties: { rol: "tubo", id: selectedPipeId } });
    if (resultado) {
      const pos = new Map(resultado.nodos.map((n) => [n.id, n]));
      for (const e of resultado.aislamiento.elementos_cerrados) {
        if (e.tipo === "tuberia") {
          const ge = geomTubo.get(e.id);
          if (ge && e.id !== selectedPipeId) features.push({ type: "Feature", geometry: ge, properties: { rol: "tubo", id: e.id } });
          continue;
        }
        // Válvula o bomba del modelo: se marca en el punto medio de sus nodos
        const a = pos.get(e.nodo_inicio);
        const b = pos.get(e.nodo_fin);
        if (a?.lon != null && a.lat != null && b?.lon != null && b.lat != null) {
          features.push({
            type: "Feature",
            geometry: { type: "Point", coordinates: [(a.lon + b.lon) / 2, (a.lat + b.lat) / 2] },
            properties: { rol: "elemento", id: e.id },
          });
        }
      }
      for (const n of resultado.nodos) {
        if (n.lon == null || n.lat == null) continue;
        // ■ sin servicio · ▲ bajo el mínimo o ya bajo él y empeora · punto gris con caída
        if (!["sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida"].includes(n.estado)) continue;
        features.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon, n.lat] },
          properties: { rol: "nodo", id: n.id, estado: n.estado },
        });
      }
    }
    return { type: "FeatureCollection" as const, features };
  }, [selectedPipeId, resultado, tuberiasGeoJSON]);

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
          id: L_TUBO, type: "line", source: SRC, filter: ["==", ["get", "rol"], "tubo"],
          paint: { "line-color": MAP_COLORS.selection, "line-width": 6, "line-dasharray": [1.5, 1] },
          layout: { "line-cap": "round" },
        });
        map.addLayer({
          id: L_ELEMENTOS, type: "circle", source: SRC, filter: ["==", ["get", "rol"], "elemento"],
          paint: {
            "circle-radius": 7, "circle-color": MAP_COLORS.base,
            "circle-stroke-color": MAP_COLORS.selection, "circle-stroke-width": 3,
          },
        });
        map.addLayer({
          id: L_CAIDA, type: "circle", source: SRC,
          filter: ["all", ["==", ["get", "rol"], "nodo"], ["==", ["get", "estado"], "con_caida"]],
          paint: {
            "circle-radius": 4, "circle-color": MAP_COLORS.pipeHover,
            "circle-stroke-color": MAP_COLORS.base, "circle-stroke-width": 1,
          },
        });
      }
      if (!map.getLayer(L_FORMAS) && map.hasImage("square-sdf") && map.hasImage("triangle-sdf")) {
        map.addLayer({
          id: L_FORMAS, type: "symbol", source: SRC,
          filter: ["all", ["==", ["get", "rol"], "nodo"], ["!=", ["get", "estado"], "con_caida"]],
          layout: {
            "icon-image": ["case", ["==", ["get", "estado"], "sin_servicio"], "square-sdf", "triangle-sdf"],
            "icon-size": 0.4, "icon-allow-overlap": true, "icon-ignore-placement": true,
          },
          paint: {
            "icon-color": ["case", ["==", ["get", "estado"], "sin_servicio"], MAP_COLORS.alarm, MAP_COLORS.warning],
            "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1,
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

  // Retirar las capas al salir de /watermain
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
