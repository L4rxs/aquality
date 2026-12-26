// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import maplibregl from "maplibre-gl";
import { Anomaly } from "@/hooks/useAnomalies";
import { useScenarioStore } from "@/store/scenarioStore";
import {
  MAP_COLORS,
  colorByStatus,
  shapeByStatus,
  statusOrder,
  nodeSize,
  type MapExpression,
  type PressureThresholds,
} from "@/lib/maplibre/styles";
import { layersReady, NETWORK_READY_EVENT } from "@/lib/maplibre/layers";
import type { PressureStatus } from "@/hooks/usePressureStatus";
import { colombiaInstant } from "@/lib/format";

/**
 * Reflects on the map the anomalies active at the simulation time. A node with an anomaly takes the
 * shape and colour of its severity (red square or amber triangle) even if its pressure is within
 * range. The detail is read in the inspector when the node is selected, not in a balloon over the
 * map.
 *
 * F5: the pressure status uses the thresholds of the network (audit_rules), not fixed values.
 */
export function useAnomaliesLayer(
  mapInstance: maplibregl.Map | null,
  anomalies: Anomaly[] | undefined,
  thresholds: PressureThresholds,
  pressureStatus?: PressureStatus
) {
  const { simulationDate, simulationHour } = useScenarioStore();

  useEffect(() => {
    if (!mapInstance) return;

    const simTime = colombiaInstant(simulationDate, simulationHour);
    const active = (anomalies ?? []).filter((a) => new Date(a.created_at) <= simTime);

    // Step 0 of F9: the nodes of the pressure alerts of the last simulation (■ below the minimum, ▲
    // above the maximum), the same ones the panel counts. A node in both lists keeps the more
    // severe shape.
    const criticalIds = [
      ...new Set([
        ...active.filter((a) => a.severity === "critical").map((a) => a.node_id),
        ...(pressureStatus?.below_minimum.nodes ?? []).map((n) => n.node_id),
      ]),
    ];
    const inCritical = new Set(criticalIds);
    const warningIds = [
      ...new Set([
        ...active.filter((a) => a.severity === "warning").map((a) => a.node_id),
        ...(pressureStatus?.above_maximum.nodes ?? []).map((n) => n.node_id),
      ]),
    ].filter((id) => !inCritical.has(id));

    // Wraps the pressure expression with a "match" by id of the anomalous node
    const withAnomalies = (defaultValue: MapExpression, critical: string, warning: string) => {
      if (criticalIds.length === 0 && warningIds.length === 0) return defaultValue;
      const expr: unknown[] = ["match", ["to-string", ["coalesce", ["get", "id"], ["id"]]]];
      if (criticalIds.length > 0) expr.push(criticalIds, critical);
      if (warningIds.length > 0) expr.push(warningIds, warning);
      expr.push(defaultValue);
      return expr as MapExpression;
    };

    const update = () => {
      if (!layersReady(mapInstance) || !mapInstance.getLayer("nodos-junction-layer")) return;
      try {
        mapInstance.setPaintProperty(
          "nodos-junction-layer",
          "icon-color",
          withAnomalies(colorByStatus(thresholds), MAP_COLORS.alarm, MAP_COLORS.warning)
        );
        mapInstance.setLayoutProperty(
          "nodos-junction-layer",
          "icon-image",
          withAnomalies(shapeByStatus(thresholds), "square-sdf", "triangle-sdf")
        );
        mapInstance.setLayoutProperty("nodos-junction-layer", "icon-size", nodeSize(thresholds));
        mapInstance.setLayoutProperty("nodos-junction-layer", "symbol-sort-key", statusOrder(thresholds));
      } catch (e) {
        console.warn("[AQUALITY] No se pudo aplicar el estado de anomalías al mapa:", e);
      }
    };

    update();
    // After a change of base map the network is recreated: apply it again once (it used to be
    // applied on every `styledata`, which this change also fires).
    mapInstance.on(NETWORK_READY_EVENT, update);
    return () => {
      mapInstance.off(NETWORK_READY_EVENT, update);
    };
  }, [mapInstance, anomalies, pressureStatus, simulationDate, simulationHour, thresholds]);

  return null;
}
