// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24a: the legend only explains what is visible and does not exceed 8 lines.
import { describe, expect, it } from "vitest";
import { groupLegend, legendEntries, MAX_LEGEND_LINES, type VisibleEntity } from "./legend";

const pipe = (d: unknown, extra: Record<string, unknown> = {}): VisibleEntity => ({
  layer: "tuberias-core-layer",
  properties: { type: "pipe", diameter_mm: d, ...extra },
});
const valve = (type: string | null, setpoint: unknown = null, status = "activa"): VisibleEntity => ({
  layer: "valvulas-regulacion",
  properties: { type: "valve", valve_type: type, setpoint: setpoint, initial_status: status },
});
const union = (image: string, element?: string): VisibleEntity => ({
  layer: "nodos-junction-layer",
  properties: { type: "junction", ...(element ? { element: element } : {}) },
  image,
});

describe("legendEntries", () => {
  it("sin nada visible no hay leyenda", () => {
    expect(legendEntries([])).toEqual([]);
  });

  it("rango de diámetros en es-CO y tuberías sin diámetro aparte", () => {
    const e = legendEntries([pipe("100.00"), pipe(1200), pipe(null)]);
    expect(e.find((x) => x.key === "tuberia")?.text).toContain("Ø 100 a 1.200 mm");
    expect(e.some((x) => x.key === "tuberia-sin")).toBe(true);
  });

  it("■ y ▲ con los umbrales de la red, y la unión normal", () => {
    const e = legendEntries([union("square-sdf"), union("triangle-sdf"), union("dot-sdf")], { minimum: 15, maximum: 50.5 });
    expect(e.map((x) => x.key)).toEqual(["alarma", "advertencia", "union"]);
    expect(e[0].text).toContain("15 mca");
    expect(e[1].text).toContain("50,5 mca");
  });

  it("un ■ manda sobre el símbolo del hidrante (doble codificación)", () => {
    const e = legendEntries([union("square-sdf", "hidrante")]);
    expect(e.map((x) => x.key)).toEqual(["alarma"]);
    expect(legendEntries([union("aqh-hidrante", "hidrante")]).map((x) => x.key)).toEqual(["hidrante"]);
  });

  it("the ▲ of a stretch has its own entry, and a normal stretch none", () => {
    const zone = (warning: boolean): VisibleEntity => ({ layer: "flow-zones-names", properties: { name: "Norte", warning } });
    expect(legendEntries([zone(true)]).map((x) => x.key)).toEqual(["flow-zone-loss"]);
    expect(legendEntries([zone(false)])).toEqual([]);
  });

  it("válvulas por tipo: TCV con consigna 0 es de cierre, cerradas aparte", () => {
    const e = legendEntries([valve("PRV", 30), valve("TCV", 0), valve("TCV", "5.0"), valve("TCV", 0, "cerrada")]);
    expect(e.filter((x) => x.group === "valvulas").map((x) => x.key)).toEqual([
      "valvula-cierre",
      "valvula-cierre-cerrada",
      "valvula-prv",
      "valvula-tcv",
    ]);
  });

  it("flujo: una entrada por clase de velocidad visible y flechas con movimiento reducido", () => {
    const f = (q: number, v: number): VisibleEntity => ({ layer: "flujo-pos-1-f0", properties: { flow_lps: q, velocity_ms: v } });
    const e = legendEntries([f(2, 0.1), f(-3, 1.5), f(0.001, 2), { layer: "flujo-flechas", properties: {} }]);
    expect(e.filter((x) => x.group === "flujo").map((x) => x.key)).toEqual(["flujo-0", "flujo-1", "flujo-3"]);
  });
});

describe("groupLegend", () => {
  it("una familia de una sola entrada no se pliega", () => {
    const l = groupLegend(legendEntries([pipe(100), valve("PRV", 1)]));
    expect(l.every((x) => x.type === "entrada")).toBe(true);
  });

  it("todo a la vez cabe en 8 líneas, con las familias plegadas", () => {
    const everything: VisibleEntity[] = [
      union("square-sdf"),
      union("triangle-sdf"),
      union("dot-sdf"),
      union("aqh-hidrante", "hidrante"),
      union("aqh-sensor", "sensor"),
      union("aqh-medidor", "medidor"),
      { layer: "nodos-icon-layer", properties: { type: "tank" } },
      { layer: "nodos-icon-layer", properties: { type: "reservoir" } },
      { layer: "bombas-icono-layer", properties: {} },
      ...["PRV", "PSV", "PBV", "FCV", "GPV"].map((t) => valve(t, 1)),
      valve("TCV", 0),
      valve(null),
      pipe(100),
      pipe(null),
      pipe(200, { initial_status: "cerrada" }),
      { layer: "flujo-pos-1-f0", properties: { flow_lps: 1, velocity_ms: 0.1 } },
      { layer: "flujo-pos-1-f0", properties: { flow_lps: 1, velocity_ms: 0.5 } },
    ];
    const lines = groupLegend(legendEntries(everything));
    expect(lines.length).toBeLessThanOrEqual(MAX_LEGEND_LINES);
    const valves = lines.find((x) => x.type === "grupo" && x.group === "valvulas");
    expect(valves && valves.type === "grupo" && valves.text).toBe("Válvulas (7)");
  });
});

it("los nudos de una contingencia dicen que es una falla simulada, no una presión medida", () => {
  const node = (image: string): VisibleEntity => ({ layer: "contingency-nodes", properties: {}, image });
  const texts = legendEntries([node("square-sdf"), node("triangle-sdf")], { minimum: 15, maximum: 60 }).map((e) => e.text);
  expect(texts).toEqual(["Sin agua por la falla simulada", "Presión baja por la falla simulada"]);
});
