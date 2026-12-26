// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { SYMBOL_HALO, MAP_COLORS, STATUS_SIZE } from "@/lib/maplibre/styles";
import { LAYERS_READY_EVENT, NETWORK_READY_EVENT, frameWhenMarginsSettle, useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import { useSectorsLayer } from "@/features/map/hooks/useSectorsLayer";
import type { ContingencyResult } from "@/hooks/useContingency";

const SOURCE = "contingency-source";
const BASE_NODES = "nodos-junction-layer";
const LOW_PRESSURE = ["bajo_minimo", "empeora_bajo_minimo"];

// Same marks as the shutdown analysis (DESIGN.md): ■ no water, ▲ low pressure
const LAYERS: GroupedLayer[] = [
  {
    group: "simbolos",
    spec: {
      id: "contingency-nodes",
      type: "symbol",
      source: SOURCE,
      layout: {
        "icon-image": ["case", ["get", "out"], "square-sdf", "triangle-sdf"],
        "icon-size": STATUS_SIZE,
        "icon-allow-overlap": true,
        "icon-ignore-placement": true,
      },
      paint: { "icon-color": ["case", ["get", "out"], MAP_COLORS.alarm, MAP_COLORS.warning], ...SYMBOL_HALO },
    },
  },
];

export default function ContingencyMapOverlay({ result, networkId }: { result: ContingencyResult | null; networkId: number | null }) {
  const { mapInstance } = useMapInstanceStore();
  useSectorsLayer(mapInstance, networkId);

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
    mapInstance.on(LAYERS_READY_EVENT, hide); // the base map was replaced
    mapInstance.on(NETWORK_READY_EVENT, hide);
    return () => {
      mapInstance.off(LAYERS_READY_EVENT, hide);
      mapInstance.off(NETWORK_READY_EVENT, hide);
      set("visible");
    };
  }, [mapInstance, showing]);

  useGeoJSONLayer(mapInstance, { source: SOURCE, data: data, layers: LAYERS });

  useEffect(() => {
    if (!mapInstance || !data || data.features.length === 0) return;
    const points = data.features.map((f) => f.geometry.coordinates as [number, number]);
    return frameWhenMarginsSettle(mapInstance, points, { padding: 60, maxZoom: 16, duration: 900 });
  }, [mapInstance, data]);

  return null;
}
