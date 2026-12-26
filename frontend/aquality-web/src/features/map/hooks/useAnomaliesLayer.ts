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
 * Refleja en el mapa las anomalías vigentes a la hora de simulación.
 * Un nodo con anomalía toma la forma y el color de su severidad (cuadrado rojo o
 * triángulo ámbar) aunque su presión esté en rango. El detalle se lee en el
 * inspector al seleccionar el nodo, no en un globo sobre el mapa.
 *
 * F5: el estado por presión usa los umbrales de la red (auditoria_reglas), no
 * valores fijos.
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

    // Paso 0 de F9: los nodos de las alertas de presión de la última simulación
    // (■ bajo la mínima, ▲ sobre la máxima), los mismos que cuenta el panel.
    // Un nodo en ambas listas queda con la forma más grave.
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

    // Envuelve la expresión por presión con un "match" por id de nodo anómalo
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
    // Tras un cambio de mapa base la red se recrea: volver a aplicar una vez
    // (antes se aplicaba en cada `styledata`, que también dispara este cambio).
    mapInstance.on(NETWORK_READY_EVENT, update);
    return () => {
      mapInstance.off(NETWORK_READY_EVENT, update);
    };
  }, [mapInstance, anomalies, pressureStatus, simulationDate, simulationHour, thresholds]);

  return null;
}
