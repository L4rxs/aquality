// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { HALO_SIMBOLO, MAP_COLORS, TAMANO_ESTADO } from "@/lib/maplibre/styles";
import { EVENTO_CAPAS_LISTAS, EVENTO_RED_LISTA, encuadrarTrasMargenes, useCapaGeoJSON, type CapaEnGrupo } from "@/lib/maplibre/layers";
import { useCapaSectores } from "@/features/map/hooks/useSectorsLayer";
import type { ContingencyResult } from "@/hooks/useContingency";

const SOURCE = "contingency-source";
const BASE_NODES = "nodos-junction-layer";
const LOW_PRESSURE = ["bajo_minimo", "empeora_bajo_minimo"];

// Same marks as the shutdown analysis (DESIGN.md): ■ no water, ▲ low pressure
const LAYERS: CapaEnGrupo[] = [
  {
    grupo: "simbolos",
    spec: {
      id: "contingency-nodes",
      type: "symbol",
      source: SOURCE,
      layout: {
        "icon-image": ["case", ["get", "out"], "square-sdf", "triangle-sdf"],
        "icon-size": TAMANO_ESTADO,
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
      paint: { "icon-color": ["case", ["get", "out"], MAP_COLORS.alarm, MAP_COLORS.warning], ...HALO_SIMBOLO },
    },
  },
];

export default function ContingencyMapOverlay({ result, networkId }: { result: ContingencyResult | null; networkId: number | null }) {
  const { mapInstance } = useMapInstanceStore();
  useCapaSectores(mapInstance, networkId);

  const data = useMemo<GeoJSON.FeatureCollection<GeoJSON.Point> | null>(() => {
    if (!result) return null;
    return {
      type: "FeatureCollection",
      features: result.nodes.flatMap((n) => {
        const out = n.state === "sin_servicio";
        if (n.lon == null || n.lat == null || !(out || LOW_PRESSURE.includes(n.state))) return [];
        return [
          { type: "Feature" as const, geometry: { type: "Point" as const, coordinates: [n.lon, n.lat] }, properties: { id: n.id, out } },
        ];
      }),
    };
  }, [result]);
  // The base map marks measured or last-simulated pressure with the same ■/▲: while the
  // failure is on screen only its marks are shown, or nobody could tell them apart.
  const showing = data !== null;
  useEffect(() => {
    if (!mapInstance || !showing) return;
    const set = (visibility: "none" | "visible") => {
      if (mapInstance.getLayer(BASE_NODES)) mapInstance.setLayoutProperty(BASE_NODES, "visibility", visibility);
    };
    const hide = () => set("none");
    hide();
    mapInstance.on(EVENTO_CAPAS_LISTAS, hide); // the base map was replaced
    mapInstance.on(EVENTO_RED_LISTA, hide);
    return () => {
      mapInstance.off(EVENTO_CAPAS_LISTAS, hide);
      mapInstance.off(EVENTO_RED_LISTA, hide);
      set("visible");
    };
  }, [mapInstance, showing]);

  useCapaGeoJSON(mapInstance, { fuente: SOURCE, datos: data, capas: LAYERS });

  useEffect(() => {
    if (!mapInstance || !data || data.features.length === 0) return;
    const points = data.features.map((f) => f.geometry.coordinates as [number, number]);
    return encuadrarTrasMargenes(mapInstance, points, { padding: 60, maxZoom: 16, duration: 900 });
  }, [mapInstance, data]);

  return null;
}
