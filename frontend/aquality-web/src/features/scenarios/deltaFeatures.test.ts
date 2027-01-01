// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import type { ScenarioResultPoint } from "@/hooks/useSimulation";
import { deltaElement, deltaFeatures } from "./deltaFeatures";

const point = (x: Partial<ScenarioResultPoint>): ScenarioResultPoint => ({
  node_id: "J-1", simulation_hour: 7, pressure_mwc: 18.2, pressure_delta_mwc: -3.1,
  lat: 7.88, lon: -76.62, node_type: "junction", elevation: 31.5, base_demand: 0.4, ...x,
});

describe("capa de diferencia de presión", () => {
  it("dibuja cada nodo en su ubicación real y omite los que no tienen", () => {
    const { features } = deltaFeatures([
      point({}),
      point({ node_id: "N-101", lat: 7.89, lon: -76.63 }),
      point({ node_id: "J-3", lat: null, lon: null }),
      point({ node_id: "J-4", lat: undefined, lon: undefined }),
    ]);
    expect(features.map((f) => [f.properties.id, ...f.geometry.coordinates])).toEqual([
      ["J-1", -76.62, 7.88],
      ["N-101", -76.63, 7.89],
    ]);
  });

  it("el inspector recibe los datos del nodo, y null si faltan", () => {
    expect(deltaElement(point({})).properties).toMatchObject({
      elevation: 31.5, base_demand: 0.4, current_pressure: 18.2, pressure_label: "Presión en el escenario, hora 7",
    });
    expect(deltaElement(point({ elevation: null, base_demand: null, pressure_mwc: null })).properties).toMatchObject({
      elevation: null, base_demand: null, current_pressure: null,
    });
  });

  it("un nodo sin fuente lo dice, sin presión ni diferencia inventadas", () => {
    const lost = point({ simulation_hour: 13, pressure_mwc: null, pressure_delta_mwc: null });
    expect(deltaFeatures([lost]).features[0].properties.pressure_delta_mwc).toBeNull();
    expect(deltaElement(lost).properties).toMatchObject({
      current_pressure: null, pressure_label: "Sin suministro en el escenario desde la hora 13",
    });
  });
});
