// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import type { ScenarioResultPoint } from "@/hooks/useSimulation";
import type { MapElement } from "@/store/mapStore";

/** Results whose node has a location. The rest are not drawn: a place is never made up for them. */
export function located(results: ScenarioResultPoint[]) {
  return results.filter(
    (r): r is ScenarioResultPoint & { lat: number; lon: number } => Number.isFinite(r.lat) && Number.isFinite(r.lon)
  );
}

export function deltaFeatures(results: ScenarioResultPoint[]) {
  return {
    type: "FeatureCollection" as const,
    features: located(results).map((r) => ({
      type: "Feature" as const,
      geometry: { type: "Point" as const, coordinates: [r.lon, r.lat] },
      properties: { id: r.node_id, pressure_delta_mwc: r.pressure_delta_mwc },
    })),
  };
}

/** What the inspector shows of a node of the layer: its own data, and "Sin dato" for what is missing. */
export function deltaElement(r: ScenarioResultPoint): MapElement {
  return {
    id: r.node_id,
    type: "nodo",
    properties: {
      id: r.node_id,
      type: r.node_type ?? "junction",
      elevation: r.elevation,
      base_demand: r.base_demand,
      current_pressure: r.pressure_mwc,
      // It is a simulated pressure, not the current one of the network
      pressure_label:
        r.pressure_delta_mwc == null && r.simulation_hour != null
          ? `Sin suministro en el escenario desde la hora ${r.simulation_hour}`
          : r.simulation_hour == null ? "Presión en el escenario" : `Presión en el escenario, hora ${r.simulation_hour}`,
    },
  };
}
