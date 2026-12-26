// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import type { ExpressionSpecification } from "maplibre-gl";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { SYMBOL_HALO, MAP_COLORS, STATUS_SIZE } from "@/lib/maplibre/styles";
import { useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import { useMapAudit, type Finding, type Severity } from "./store";

const SRC = "auditoria-red";
const STATUS_COLOR: ExpressionSpecification = [
  "match", ["get", "status"],
  "incumple", MAP_COLORS.alarm,
  "advertencia", MAP_COLORS.warning,
  MAP_COLORS.pipeHover,
];

// Pipes and nodes that comply go in "resultados"; ■/▲ in "simbolos", always on top (see
// lib/maplibre/layers.ts).
const LAYERS: GroupedLayer[] = [
  {
    group: "resultados",
    spec: {
      id: "auditoria-tubos", type: "line", source: SRC, filter: ["==", ["geometry-type"], "LineString"],
      paint: { "line-color": STATUS_COLOR, "line-width": ["case", ["==", ["get", "status"], "cumple"], 2.5, 4] },
      layout: { "line-cap": "round", "line-join": "round" },
    },
  },
  {
    group: "resultados",
    spec: {
      id: "auditoria-nodos", type: "circle", source: SRC,
      filter: ["all", ["==", ["geometry-type"], "Point"], ["==", ["get", "status"], "cumple"]],
      paint: { "circle-radius": 4, "circle-color": MAP_COLORS.pipeHover, "circle-stroke-color": MAP_COLORS.base, "circle-stroke-width": 1 },
    },
  },
  {
    group: "simbolos",
    spec: {
      id: "auditoria-formas", type: "symbol", source: SRC,
      filter: ["all", ["==", ["geometry-type"], "Point"], ["!=", ["get", "status"], "cumple"]],
      layout: {
        "icon-image": ["case", ["==", ["get", "status"], "incumple"], "square-sdf", "triangle-sdf"],
        "icon-size": STATUS_SIZE, "icon-allow-overlap": true, "icon-ignore-placement": true,
      },
      paint: { "icon-color": STATUS_COLOR, ...SYMBOL_HALO },
    },
  },
];
const WEIGHT: Record<Severity, number> = { incumple: 3, advertencia: 2, informativo: 1 };

/**
 * Map of findings (regulatory traffic light) of the audited network. Complies = neutral grey;
 * warning = amber ▲; fails = red ■ (double coding of DESIGN.md). Pipes take the colour of their
 * worst finding.
 */
export default function FindingsLayer() {
  const { mapInstance } = useMapInstanceStore();
  const network = useMapAudit((s) => s.network);
  const findings = useMapAudit((s) => s.findings);
  const visible = useMapAudit((s) => s.visibleSeverities);
  const isActive = useMapAudit((s) => s.activeFinding);

  const data = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!network) return null;
    const worst = new Map<string, Finding>();
    for (const h of findings) {
      if (!visible.includes(h.severity)) continue;
      const prev = worst.get(h.element_id);
      if (!prev || WEIGHT[h.severity] > WEIGHT[prev.severity]) worst.set(h.element_id, h);
    }
    return {
      type: "FeatureCollection",
      features: network.features.map((f) => {
        const h = worst.get(f.properties.id);
        return {
          ...f,
          properties: {
            ...f.properties,
            status: h ? h.severity : "cumple",
            message: h?.message ?? "",
          },
        };
      }),
    };
  }, [network, findings, visible]);

  useGeoJSONLayer(mapInstance, { source: SRC, data, layers: LAYERS });

  // Frame the audited network when it loads
  useEffect(() => {
    if (!mapInstance || !network || network.features.length === 0) return;
    let [minx, miny, maxx, maxy] = [Infinity, Infinity, -Infinity, -Infinity];
    for (const f of network.features) {
      const cs = f.geometry.type === "Point" ? [f.geometry.coordinates] : f.geometry.coordinates;
      for (const [x, y] of cs) {
        minx = Math.min(minx, x); miny = Math.min(miny, y); maxx = Math.max(maxx, x); maxy = Math.max(maxy, y);
      }
    }
    if (Number.isFinite(minx)) {
      mapInstance.fitBounds([[minx, miny], [maxx, maxy]], { padding: 80, duration: 800, maxZoom: 17 });
    }
  }, [mapInstance, network]);

  // Go to the finding selected in the panel
  useEffect(() => {
    if (mapInstance && isActive?.lon != null && isActive.lat != null) {
      mapInstance.flyTo({ center: [isActive.lon, isActive.lat], zoom: 17, duration: 900 });
    }
  }, [mapInstance, isActive]);

  return null;
}
