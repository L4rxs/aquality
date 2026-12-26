// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F25: "Añadir red" in two steps. The network is only created on confirmation and only a network
// explicitly chosen, by typing its name, is replaced.
import { describe, expect, it } from "vitest";
import {
  confirmationBody,
  initialDecision,
  missing,
  type CoordinateStatus,
  type PreliminaryReport,
  type ExistingNetwork,
} from "./useNetworkImport";

function report(status: CoordinateStatus, isSuitable = true): PreliminaryReport {
  return {
    file: {
      name: "red.inp",
      bytes: 1000,
      sha256: "x",
      encoding: "Latin-1",
      encoding_detail: "",
      lines: 10,
      normalized_utf8: true,
    },
    suggested_name: "Red Ciénaga",
    model: {
      flow_units: "LPS",
      headloss_formula: "H-W",
      formula_name: "Hazen-Williams",
      demand_model: "DDA",
      times: { duration: "24:00", hydraulic_step: "0:15" },
      quality: { parameter: "NONE" },
    },
    elements: { junctions: 3 },
    coordinates: {
      status,
      message: "",
      nodes_with_coordinates: 3,
      nodes_without_coordinates: 0,
      candidates: [],
      detected_crs: status === "detectado" ? "EPSG:9377" : null,
      reference_nodes: [],
    },
    diagnosis: { problems: [], blockers: isSuitable ? 0 : 1, warnings: 0, components: 1 },
    test_simulation: { ok: isSuitable, message: "" },
    honored: [],
    unsupported: [],
    is_suitable: isSuitable,
  };
}

const networks: ExistingNetwork[] = [
  { id: 4, code: "cerete", name: "Cereté", is_active: true, is_demo: true, nodes: 10, updated_at: null },
];

describe("faltantes", () => {
  it("pide la población (Art. 61) o confirmar que no se conoce", () => {
    const inf = report("detectado");
    const d = initialDecision(inf);
    expect(missing(inf, d, networks).join()).toMatch(/población/);
    expect(missing(inf, { ...d, population: "98000" }, networks)).toEqual([]);
    expect(missing(inf, { ...d, unknownPopulation: true }, networks)).toEqual([]);
  });

  it("si el sistema es ambiguo, exige elegirlo (o importar sin mapa)", () => {
    const inf = report("ambiguo");
    const d = { ...initialDecision(inf), population: "1000" };
    expect(missing(inf, d, networks).join()).toMatch(/sistema de coordenadas/);
    expect(missing(inf, { ...d, crs: "EPSG:3116" }, networks)).toEqual([]);
    expect(missing(inf, { ...d, noMap: true }, networks)).toEqual([]);
  });

  it("coordenadas locales: dos o más puntos de control", () => {
    const inf = report("locales");
    const d = { ...initialDecision(inf), population: "1000" };
    const one = [{ node: "1", lat: 8.8, lon: -75.8 }];
    expect(missing(inf, { ...d, controlPoints: one }, networks).join()).toMatch(/puntos de control/);
    expect(
      missing(inf, { ...d, controlPoints: [...one, { node: "2", lat: 8.81, lon: -75.79 }] }, networks)
    ).toEqual([]);
  });

  it("sin coordenadas: se importa sin mapa por defecto", () => {
    const inf = report("sin_coordenadas");
    const d = initialDecision(inf);
    expect(d.noMap).toBe(true);
    expect(missing(inf, { ...d, population: "10" }, networks)).toEqual([]);
  });

  it("reemplazar exige escribir el nombre exacto de la red elegida", () => {
    const inf = report("detectado");
    const d = { ...initialDecision(inf), population: "1000", replaceId: 4 };
    expect(missing(inf, { ...d, confirmationText: "cerete" }, networks).join()).toMatch(/Cereté/);
    expect(missing(inf, { ...d, confirmationText: "Cereté" }, networks)).toEqual([]);
  });

  it("un modelo con errores bloqueantes no se puede confirmar", () => {
    const inf = report("detectado", false);
    expect(missing(inf, { ...initialDecision(inf), population: "5" }, networks).join()).toMatch(/bloqueantes/);
  });
});

describe("confirmationBody", () => {
  it("no manda reemplazo si no se eligió red", () => {
    const inf = report("detectado");
    const c = confirmationBody(inf, { ...initialDecision(inf), population: "98000", confirmationText: "x" });
    expect(c).toMatchObject({ population: 98000, crs: "EPSG:9377", existing_network_id: null, confirmation_text: null });
  });

  it("solo manda puntos de control con coordenadas locales", () => {
    const inf = report("locales");
    const pts = [
      { node: "1", lat: 8.8, lon: -75.8 },
      { node: "2", lat: 8.81, lon: -75.79 },
    ];
    const c = confirmationBody(inf, { ...initialDecision(inf), unknownPopulation: true, controlPoints: pts });
    expect(c).toMatchObject({ population: null, population_unknown: true, control_points: pts, crs: null });
  });
});
