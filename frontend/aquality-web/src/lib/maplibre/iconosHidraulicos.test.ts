// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24a: iconografía hidráulica propia y glifos propios del mapa.
import { describe, expect, it } from "vitest";
import { ICONOS_HIDRAULICOS, iconoValvula } from "./iconosHidraulicos";
import { fuentePropia, transformarEstilo, urlGlifos } from "./estiloBase";
import { esValvulaRegulacion, ZOOM_VALVULAS_CIERRE, ZOOM_VALVULAS_REGULACION, ZOOM_BOMBAS } from "./styles";

describe("iconos hidráulicos", () => {
  it("hay un icono por elemento del alcance y por tipo de válvula", () => {
    for (const n of ["union", "tanque", "embalse", "bomba", "hidrante", "sensor", "medidor", "flecha"]) {
      expect(ICONOS_HIDRAULICOS).toHaveProperty(n);
    }
    for (const t of ["cierre", "prv", "psv", "pbv", "fcv", "tcv", "gpv", "generica"]) {
      expect(ICONOS_HIDRAULICOS).toHaveProperty(`valvula-${t}`);
    }
  });

  it("cada icono tiene nombre en español para la leyenda y los lectores de pantalla", () => {
    for (const d of Object.values(ICONOS_HIDRAULICOS)) expect(d.nombre.length).toBeGreaterThan(3);
  });

  it("tipo de válvula: TCV con consigna 0 o sin consigna es de cierre", () => {
    expect(iconoValvula("prv", 30)).toBe("valvula-prv");
    expect(iconoValvula("TCV", 0)).toBe("valvula-cierre");
    expect(iconoValvula("TCV", null)).toBe("valvula-cierre");
    expect(iconoValvula("TCV", 4)).toBe("valvula-tcv");
    expect(iconoValvula(null, null)).toBe("valvula-generica");
  });

  it("zoom: regulación y bombas desde la z15, cierre desde la z17", () => {
    expect(ZOOM_VALVULAS_REGULACION).toBe(15);
    expect(ZOOM_BOMBAS).toBe(15);
    expect(ZOOM_VALVULAS_CIERRE).toBe(17);
    expect(JSON.stringify(esValvulaRegulacion)).toContain("PRV");
  });
});

describe("estilo base con glifos propios", () => {
  it("la negrita del mapa base pasa a Atkinson Bold y el resto a Regular", () => {
    expect(fuentePropia(["Montserrat Bold"])).toEqual(["AtkinsonNext-Bold"]);
    expect(fuentePropia(["Open Sans Regular"])).toEqual(["AtkinsonNext-Regular"]);
  });

  it("transformarEstilo apunta los glifos a la plataforma y cambia text-font", () => {
    const s = transformarEstilo(undefined, {
      version: 8,
      glyphs: "https://tiles.basemaps.cartocdn.com/fonts/{fontstack}/{range}.pbf",
      sources: {},
      layers: [
        { id: "a", type: "symbol", source: "x", layout: { "text-field": "n", "text-font": ["Montserrat Medium"] } },
        { id: "b", type: "background" },
      ],
    } as never);
    expect(s.glyphs).toBe(urlGlifos());
    expect((s.layers[0] as { layout: Record<string, unknown> }).layout["text-font"]).toEqual(["AtkinsonNext-Regular"]);
    expect(s.layers[1]).toEqual({ id: "b", type: "background" });
  });
});
