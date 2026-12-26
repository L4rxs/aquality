// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24a: our own hydraulic iconography and map glyphs.
import type { LayerSpecification } from "maplibre-gl";
import { describe, expect, it } from "vitest";
import { HYDRAULIC_ICONS, valveIcon } from "./hydraulicIcons";
import { ownSource, transformStyle, glyphsUrl } from "./baseStyle";
import * as styles from "./styles";
import { isControlValve, MAP_MAX_ZOOM, SHUTDOWN_VALVES_ZOOM, CONTROL_VALVES_ZOOM, PUMPS_ZOOM } from "./styles";

describe("iconos hidráulicos", () => {
  it("hay un icono por elemento del alcance y por tipo de válvula", () => {
    for (const n of ["union", "tanque", "embalse", "bomba", "hidrante", "sensor", "medidor", "flecha"]) {
      expect(HYDRAULIC_ICONS).toHaveProperty(n);
    }
    for (const t of ["cierre", "prv", "psv", "pbv", "fcv", "tcv", "gpv", "generica"]) {
      expect(HYDRAULIC_ICONS).toHaveProperty(`valvula-${t}`);
    }
  });

  it("cada icono tiene nombre en español para la leyenda y los lectores de pantalla", () => {
    for (const d of Object.values(HYDRAULIC_ICONS)) expect(d.name.length).toBeGreaterThan(3);
  });

  it("tipo de válvula: TCV con consigna 0 o sin consigna es de cierre", () => {
    expect(valveIcon("prv", 30)).toBe("valvula-prv");
    expect(valveIcon("TCV", 0)).toBe("valvula-cierre");
    expect(valveIcon("TCV", null)).toBe("valvula-cierre");
    expect(valveIcon("TCV", 4)).toBe("valvula-tcv");
    expect(valveIcon(null, null)).toBe("valvula-generica");
  });

  it("zoom: regulación y bombas desde la z15, cierre desde la z17", () => {
    expect(CONTROL_VALVES_ZOOM).toBe(15);
    expect(PUMPS_ZOOM).toBe(15);
    expect(SHUTDOWN_VALVES_ZOOM).toBe(17);
    expect(JSON.stringify(isControlValve)).toContain("PRV");
  });

  it("toda capa de la red llega a verse antes del acercamiento máximo del mapa", () => {
    const layers = Object.values(styles)
      .flat()
      .filter((v): v is LayerSpecification => typeof v === "object" && v !== null && "source-layer" in v);
    expect(layers.length).toBeGreaterThan(10);
    expect(layers.filter((l) => (l.minzoom ?? 0) >= MAP_MAX_ZOOM).map((l) => l.id)).toEqual([]);
  });
});

describe("estilo base con glifos propios", () => {
  it("la negrita del mapa base pasa a Atkinson Bold y el resto a Regular", () => {
    expect(ownSource(["Montserrat Bold"])).toEqual(["AtkinsonNext-Bold"]);
    expect(ownSource(["Open Sans Regular"])).toEqual(["AtkinsonNext-Regular"]);
  });

  it("transformStyle apunta los glifos a la plataforma y cambia text-font", () => {
    const s = transformStyle(undefined, {
      version: 8,
      glyphs: "https://tiles.basemaps.cartocdn.com/fonts/{fontstack}/{range}.pbf",
      sources: {},
      layers: [
        { id: "a", type: "symbol", source: "x", layout: { "text-field": "n", "text-font": ["Montserrat Medium"] } },
        { id: "b", type: "background" },
      ],
    } as never);
    expect(s.glyphs).toBe(glyphsUrl());
    expect((s.layers[0] as { layout: Record<string, unknown> }).layout["text-font"]).toEqual(["AtkinsonNext-Regular"]);
    expect(s.layers[1]).toEqual({ id: "b", type: "background" });
  });
});
