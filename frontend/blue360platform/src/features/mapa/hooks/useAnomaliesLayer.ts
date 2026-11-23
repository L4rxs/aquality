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

/**
 * Refleja en el mapa las anomalías vigentes a la hora de simulación.
 * Un nodo con anomalía toma la forma y el color de su severidad (cuadrado rojo o
 * triángulo ámbar) aunque su presión esté en rango. El detalle se lee en el
 * inspector al seleccionar el nodo, no en un globo sobre el mapa.
 *
 * F5: el estado por presión usa los umbrales de la red (audit_rules), no
 * valores fijos.
 */
export function useAnomaliesLayer(
  mapInstance: maplibregl.Map | null,
  anomalias: Anomalia[] | undefined,
  umbrales: UmbralesPresion
) {
  const { simulationDate, simulationHour } = useScenarioStore();

  useEffect(() => {
    if (!mapInstance) return;

    const simTime = new Date(`${simulationDate}T00:00:00`);
    simTime.setMinutes(simTime.getMinutes() + simulationHour);
    const activas = (anomalias ?? []).filter((a) => new Date(a.creada_en) <= simTime);

    const criticalIds = activas.filter((a) => a.severidad === "critical").map((a) => a.nodo_id);
    const warningIds = activas.filter((a) => a.severidad === "warning").map((a) => a.nodo_id);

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
      if (!mapInstance.isStyleLoaded() || !mapInstance.getLayer("nodos-junction-layer")) return;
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
        console.warn("[BLUE360] No se pudo aplicar el estado de anomalías al mapa:", e);
      }
    };

    update();
    // Tras un cambio de mapa base las capas se recrean: volver a aplicar una vez
    mapInstance.on("styledata", update);
    return () => {
      mapInstance.off("styledata", update);
    };
  }, [mapInstance, anomalias, simulationDate, simulationHour, umbrales]);

  return null;
}
