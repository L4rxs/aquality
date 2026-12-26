// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useFlowZonePipes, useFlowZones } from "@/hooks/useFlowZones";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { encuadrarTrasMargenes, useCapaGeoJSON, type CapaEnGrupo } from "@/lib/maplibre/layers";
import { FUENTES_MAPA, HALO_SIMBOLO, MAP_COLORS, TAMANO_ESTADO } from "@/lib/maplibre/styles";

const SOURCE = "flow-zones-source";
const WARNING = ["loss", "negative"];

// Normal in grey, abnormal in amber and always with its ▲ (DESIGN.md)
const LAYERS: CapaEnGrupo[] = [
  {
    grupo: "resultados",
    spec: {
      id: "flow-zones-pipes",
      type: "line",
      source: SOURCE,
      filter: ["==", ["geometry-type"], "LineString"],
      layout: { "line-cap": "round" },
      paint: {
        "line-color": ["case", ["get", "warning"], MAP_COLORS.warning, MAP_COLORS.selection],
        "line-width": 5,
        "line-opacity": 0.75,
      },
    },
  },
  {
    grupo: "simbolos",
    spec: {
      id: "flow-zones-names",
      type: "symbol",
      source: SOURCE,
      filter: ["==", ["geometry-type"], "Point"],
      layout: {
        "icon-image": ["case", ["get", "warning"], "triangle-sdf", ""],
        "icon-size": TAMANO_ESTADO,
        "icon-allow-overlap": true,
        "text-field": ["get", "name"],
        "text-font": FUENTES_MAPA.negrita as unknown as string[],
        "text-size": 13,
        "text-anchor": "top",
        "text-offset": [0, 0.9],
        "text-optional": true,
      },
      paint: {
        "icon-color": MAP_COLORS.warning,
        ...HALO_SIMBOLO,
        "text-color": MAP_COLORS.selection,
        "text-halo-color": MAP_COLORS.base,
        "text-halo-width": 2,
      },
    },
  },
];

/** Pipes of each stretch, with its name on the middle one. */
export default function BalanceMapOverlay() {
  const { mapInstance } = useMapInstanceStore();
  const networkId = useActiveNetworkId();
  const zones = useFlowZones(networkId).data?.zones;
  const pipes = useFlowZonePipes(networkId, !!zones?.length).data;

  const data = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!zones?.length || !pipes?.features.length) return null;
    const features: GeoJSON.Feature[] = [];
    for (const zone of zones) {
      const own = pipes.features.filter((f) => f.properties.zone_id === zone.id);
      const inside = own.filter((f) => f.properties.role === "inside");
      const lines = inside.length > 0 ? inside : own;
      if (lines.length === 0) continue;
      const properties = { name: zone.name, warning: WARNING.includes(zone.state) };
      features.push(...lines.map((f) => ({ type: "Feature" as const, geometry: f.geometry, properties })));
      const line = lines[Math.floor(lines.length / 2)].geometry.coordinates;
      const [a, b] = [line[Math.floor((line.length - 1) / 2)], line[Math.ceil((line.length - 1) / 2)]];
      features.push({
        type: "Feature",
        geometry: { type: "Point", coordinates: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2] },
        properties,
      });
    }
    return { type: "FeatureCollection", features };
  }, [zones, pipes]);

  useCapaGeoJSON(mapInstance, { fuente: SOURCE, datos: data, capas: LAYERS });

  // Only when the stretches change, not on every hourly refresh: the map stays where it was left
  const shown = zones?.map((z) => z.id).sort().join() ?? "";
  useEffect(() => {
    if (!mapInstance || !shown || !pipes?.features.length) return;
    const points = pipes.features.flatMap((f) => f.geometry.coordinates as [number, number][]);
    return encuadrarTrasMargenes(mapInstance, points, { padding: 60, maxZoom: 16, duration: 900 });
  }, [mapInstance, shown, pipes]);

  return null;
}
