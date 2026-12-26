// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import type { ExpressionSpecification } from "maplibre-gl";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNetworkNodes } from "@/hooks/useNetworkNodes";
import { CONFIDENCE_STYLE, SYMBOL_HALO, MAP_COLORS, STATUS_SIZE } from "@/lib/maplibre/styles";
import { useGeoJSONLayer, type GroupedLayer } from "@/lib/maplibre/layers";
import { useValidationThresholds } from "@/hooks/usePressureThresholds";

const SOURCE = "confianza-nodos";
const LAYER = "confianza-nodos-circle";
// Double coding (DESIGN.md): N3 with a high |Δ| is drawn with a traffic light shape
const SHAPE_LAYER = "confianza-nodos-forma";

/**
 * "Confianza del modelo" layer (Week 2): each node with its N0–N3 level according to the real
 * evidence behind it. Data from GET /network-elements/nodes (it does not depend on the Martin
 * tiles). It is turned on in Capas → "Confianza del modelo".
 */
export default function ConfidenceMapLayer() {
  const isActive = useMapStore((s) => s.activeLayers.includes("confianza"));
  const levels = useMapStore((s) => s.confidenceLevels);
  const selectElement = useMapStore((s) => s.selectElement);
  const { mapInstance } = useMapInstanceStore();
  const networkId = useActiveNetworkId();
  const { data: nodes } = useNetworkNodes(networkId);
  // F6: |measured − simulated| thresholds from audit_rules (without a value: not marked)
  const { validation } = useValidationThresholds(networkId);

  const geojson = useMemo<GeoJSON.FeatureCollection>(
    () => ({
      type: "FeatureCollection",
      features: (nodes ?? [])
        .filter((n) => n.lon != null && n.lat != null && levels.includes(n.level))
        .map((n) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon as number, n.lat as number] },
          properties: {
            id: n.id,
            type: n.type,
            level: n.level,
            delta_abs: n.delta_mwc != null ? Math.abs(n.delta_mwc) : -1,
          },
        })),
    }),
    [nodes, levels]
  );

  // Only N3 with a high |Δ| takes the traffic light: shape (■ alarm, ▲ warning) + colour. The
  // layers go in their groups (see lib/maplibre/layers.ts): the level circle in "resultados" and
  // the shape in "simbolos", always above the network.
  const layers = useMemo<GroupedLayer[]>(() => {
    const byLevel = (prop: "fill" | "stroke" | "radius"): ExpressionSpecification => [
      "match", ["get", "level"],
      0, CONFIDENCE_STYLE[0][prop],
      1, CONFIDENCE_STYLE[1][prop],
      2, CONFIDENCE_STYLE[2][prop],
      CONFIDENCE_STYLE[3][prop],
    ];
    const exceeds = (threshold: number | null): ExpressionSpecification => (threshold == null ? ["==", 1, 0] : [">", ["get", "delta_abs"], threshold]);
    const isAlarm: ExpressionSpecification = ["all", ["==", ["get", "level"], 3], exceeds(validation.alarm)];
    const isWarning: ExpressionSpecification = ["all", ["==", ["get", "level"], 3], exceeds(validation.warning)];
    const withShape: ExpressionSpecification = ["any", isAlarm, isWarning];
    return [
      {
        group: "resultados",
        spec: {
          id: LAYER,
          type: "circle",
          source: SOURCE,
          paint: {
            "circle-radius": byLevel("radius"),
            "circle-color": byLevel("fill"),
            // Where there is a traffic light shape, the circle is hidden (the shape replaces it)
            "circle-opacity": ["case", withShape, 0, 1],
            "circle-stroke-opacity": ["case", withShape, 0, 1],
            "circle-stroke-color": byLevel("stroke"),
            "circle-stroke-width": ["match", ["get", "level"], 0, 1.5, 3, 2.5, 0],
          },
        },
      },
      {
        group: "simbolos",
        spec: {
          id: SHAPE_LAYER,
          type: "symbol",
          source: SOURCE,
          filter: withShape,
          layout: {
            "icon-image": ["case", isAlarm, "square-sdf", "triangle-sdf"],
            "icon-size": STATUS_SIZE,
            "icon-allow-overlap": true,
            "icon-ignore-placement": true,
          },
          paint: {
            "icon-color": ["case", isAlarm, MAP_COLORS.alarm, MAP_COLORS.warning],
            ...SYMBOL_HALO,
          },
        },
      },
    ];
  }, [validation]);

  useGeoJSONLayer(mapInstance, { source: SOURCE, data: isActive ? geojson : null, layers });

  // Click on a node of the layer: it opens in the inspector
  useEffect(() => {
    const map = mapInstance;
    if (!map || !isActive) return;
    const onClick = (e: maplibregl.MapLayerMouseEvent) => {
      const f = e.features?.[0];
      if (!f) return;
      selectElement({ id: String(f.properties?.id), type: "nodo", properties: { ...f.properties } });
    };
    map.on("click", LAYER, onClick);
    map.on("click", SHAPE_LAYER, onClick);
    return () => {
      map.off("click", LAYER, onClick);
      map.off("click", SHAPE_LAYER, onClick);
    };
  }, [mapInstance, isActive, selectElement]);

  return null;
}
