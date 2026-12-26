// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24a: la leyenda explica solo lo visible y no pasa de 8 líneas.
import { describe, expect, it } from "vitest";
import { agruparLeyenda, entradasLeyenda, MAX_LINEAS_LEYENDA, type EntidadVisible } from "./leyenda";

const tubo = (d: unknown, extra: Record<string, unknown> = {}): EntidadVisible => ({
  capa: "tuberias-core-layer",
  propiedades: { type: "pipe", diameter_mm: d, ...extra },
});
const valvula = (tipo: string | null, consigna: unknown = null, estado = "activa"): EntidadVisible => ({
  capa: "valvulas-regulacion",
  propiedades: { type: "valve", valve_type: tipo, setpoint: consigna, initial_status: estado },
});
const union = (imagen: string, elemento?: string): EntidadVisible => ({
  capa: "nodos-junction-layer",
  propiedades: { type: "junction", ...(elemento ? { element: elemento } : {}) },
  imagen,
});

describe("entradasLeyenda", () => {
  it("sin nada visible no hay leyenda", () => {
    expect(entradasLeyenda([])).toEqual([]);
  });

  it("rango de diámetros en es-CO y tuberías sin diámetro aparte", () => {
    const e = entradasLeyenda([tubo("100.00"), tubo(1200), tubo(null)]);
    expect(e.find((x) => x.clave === "tuberia")?.texto).toContain("Ø 100 a 1.200 mm");
    expect(e.some((x) => x.clave === "tuberia-sin")).toBe(true);
  });

  it("■ y ▲ con los umbrales de la red, y la unión normal", () => {
    const e = entradasLeyenda([union("square-sdf"), union("triangle-sdf"), union("dot-sdf")], { minima: 15, maxima: 50.5 });
    expect(e.map((x) => x.clave)).toEqual(["alarma", "advertencia", "union"]);
    expect(e[0].texto).toContain("15 mca");
    expect(e[1].texto).toContain("50,5 mca");
  });

  it("un ■ manda sobre el símbolo del hidrante (doble codificación)", () => {
    const e = entradasLeyenda([union("square-sdf", "hidrante")]);
    expect(e.map((x) => x.clave)).toEqual(["alarma"]);
    expect(entradasLeyenda([union("aqh-hidrante", "hidrante")]).map((x) => x.clave)).toEqual(["hidrante"]);
  });

  it("the ▲ of a stretch has its own entry, and a normal stretch none", () => {
    const zone = (warning: boolean): EntidadVisible => ({ capa: "flow-zones-names", propiedades: { name: "Norte", warning } });
    expect(entradasLeyenda([zone(true)]).map((x) => x.clave)).toEqual(["flow-zone-loss"]);
    expect(entradasLeyenda([zone(false)])).toEqual([]);
  });

  it("válvulas por tipo: TCV con consigna 0 es de cierre, cerradas aparte", () => {
    const e = entradasLeyenda([valvula("PRV", 30), valvula("TCV", 0), valvula("TCV", "5.0"), valvula("TCV", 0, "cerrada")]);
    expect(e.filter((x) => x.grupo === "valvulas").map((x) => x.clave)).toEqual([
      "valvula-cierre",
      "valvula-cierre-cerrada",
      "valvula-prv",
      "valvula-tcv",
    ]);
  });

  it("flujo: una entrada por clase de velocidad visible y flechas con movimiento reducido", () => {
    const f = (q: number, v: number): EntidadVisible => ({ capa: "flujo-pos-1-f0", propiedades: { flow_lps: q, velocity_ms: v } });
    const e = entradasLeyenda([f(2, 0.1), f(-3, 1.5), f(0.001, 2), { capa: "flujo-flechas", propiedades: {} }]);
    expect(e.filter((x) => x.grupo === "flujo").map((x) => x.clave)).toEqual(["flujo-0", "flujo-1", "flujo-3"]);
  });
});

describe("agruparLeyenda", () => {
  it("una familia de una sola entrada no se pliega", () => {
    const l = agruparLeyenda(entradasLeyenda([tubo(100), valvula("PRV", 1)]));
    expect(l.every((x) => x.tipo === "entrada")).toBe(true);
  });

  it("todo a la vez cabe en 8 líneas, con las familias plegadas", () => {
    const todo: EntidadVisible[] = [
      union("square-sdf"),
      union("triangle-sdf"),
      union("dot-sdf"),
      union("aqh-hidrante", "hidrante"),
      union("aqh-sensor", "sensor"),
      union("aqh-medidor", "medidor"),
      { capa: "nodos-icon-layer", propiedades: { type: "tank" } },
      { capa: "nodos-icon-layer", propiedades: { type: "reservoir" } },
      { capa: "bombas-icono-layer", propiedades: {} },
      ...["PRV", "PSV", "PBV", "FCV", "GPV"].map((t) => valvula(t, 1)),
      valvula("TCV", 0),
      valvula(null),
      tubo(100),
      tubo(null),
      tubo(200, { initial_status: "cerrada" }),
      { capa: "flujo-pos-1-f0", propiedades: { flow_lps: 1, velocity_ms: 0.1 } },
      { capa: "flujo-pos-1-f0", propiedades: { flow_lps: 1, velocity_ms: 0.5 } },
    ];
    const lineas = agruparLeyenda(entradasLeyenda(todo));
    expect(lineas.length).toBeLessThanOrEqual(MAX_LINEAS_LEYENDA);
    const valvulas = lineas.find((x) => x.tipo === "grupo" && x.grupo === "valvulas");
    expect(valvulas && valvulas.tipo === "grupo" && valvulas.texto).toBe("Válvulas (7)");
  });
});

it("los nudos de una contingencia dicen que es una falla simulada, no una presión medida", () => {
  const nodo = (imagen: string): EntidadVisible => ({ capa: "contingency-nodes", propiedades: {}, imagen });
  const textos = entradasLeyenda([nodo("square-sdf"), nodo("triangle-sdf")], { minima: 15, maxima: 60 }).map((e) => e.texto);
  expect(textos).toEqual(["Sin agua por la falla simulada", "Presión baja por la falla simulada"]);
});
