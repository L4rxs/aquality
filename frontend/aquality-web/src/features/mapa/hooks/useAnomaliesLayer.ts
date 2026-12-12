// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import maplibregl from "maplibre-gl";
import { Anomalia } from "@/hooks/useAnomalias";
import { useScenarioStore } from "@/store/scenarioStore";
import {
  MAP_COLORS,
  colorPorEstado,
  formaPorEstado,
  ordenPorEstado,
  tamanoNodo,
  type UmbralesPresion,
} from "@/lib/maplibre/styles";
import { capasListas, EVENTO_RED_LISTA } from "@/lib/maplibre/capas";
import type { EstadoPresion } from "@/hooks/useEstadoPresion";
import { instanteColombia } from "@/lib/format";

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
  anomalias: Anomalia[] | undefined,
  umbrales: UmbralesPresion,
  estadoPresion?: EstadoPresion
) {
  const { simulationDate, simulationHour } = useScenarioStore();

  useEffect(() => {
    if (!mapInstance) return;

    const simTime = instanteColombia(simulationDate, simulationHour);
    const activas = (anomalias ?? []).filter((a) => new Date(a.creada_en) <= simTime);

    // Paso 0 de F9: los nodos de las alertas de presión de la última simulación
    // (■ bajo la mínima, ▲ sobre la máxima), los mismos que cuenta el panel.
    // Un nodo en ambas listas queda con la forma más grave.
    const criticalIds = [
      ...new Set([
        ...activas.filter((a) => a.severidad === "critical").map((a) => a.nodo_id),
        ...(estadoPresion?.bajo_minimo.nodos ?? []).map((n) => n.nodo_id),
      ]),
    ];
    const enCritico = new Set(criticalIds);
    const warningIds = [
      ...new Set([
        ...activas.filter((a) => a.severidad === "warning").map((a) => a.nodo_id),
        ...(estadoPresion?.sobre_maximo.nodos ?? []).map((n) => n.nodo_id),
      ]),
    ].filter((id) => !enCritico.has(id));

    // Envuelve la expresión por presión con un "match" por id de nodo anómalo
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const conAnomalias = (porDefecto: any, critico: string, advertencia: string) => {
      if (criticalIds.length === 0 && warningIds.length === 0) return porDefecto;
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const expr: any[] = ["match", ["to-string", ["coalesce", ["get", "id"], ["id"]]]];
      if (criticalIds.length > 0) expr.push(criticalIds, critico);
      if (warningIds.length > 0) expr.push(warningIds, advertencia);
      expr.push(porDefecto);
      return expr;
    };

    const update = () => {
      if (!capasListas(mapInstance) || !mapInstance.getLayer("nodos-junction-layer")) return;
      try {
        mapInstance.setPaintProperty(
          "nodos-junction-layer",
          "icon-color",
          conAnomalias(colorPorEstado(umbrales), MAP_COLORS.alarm, MAP_COLORS.warning)
        );
        mapInstance.setLayoutProperty(
          "nodos-junction-layer",
          "icon-image",
          conAnomalias(formaPorEstado(umbrales), "square-sdf", "triangle-sdf")
        );
        mapInstance.setLayoutProperty("nodos-junction-layer", "icon-size", tamanoNodo(umbrales));
        mapInstance.setLayoutProperty("nodos-junction-layer", "symbol-sort-key", ordenPorEstado(umbrales));
      } catch (e) {
        console.warn("[AQUALITY] No se pudo aplicar el estado de anomalías al mapa:", e);
      }
    };

    update();
    // Tras un cambio de mapa base la red se recrea: volver a aplicar una vez
    // (antes se aplicaba en cada `styledata`, que también dispara este cambio).
    mapInstance.on(EVENTO_RED_LISTA, update);
    return () => {
      mapInstance.off(EVENTO_RED_LISTA, update);
    };
  }, [mapInstance, anomalias, estadoPresion, simulationDate, simulationHour, umbrales]);

  return null;
}
