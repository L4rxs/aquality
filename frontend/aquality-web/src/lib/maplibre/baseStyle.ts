// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Base map styles with our own glyphs (F24a).
 *
 * The labels of the network (identifiers, diameters, valve types) need glyphs. Those of CARTO only
 * exist with its style and with Internet; the satellite brings none and an installation without
 * outbound access would not have them either. That is why the platform serves its own
 * (`public/map/glyphs`, Atkinson Hyperlegible Next and Mono, OFL licence, Latin ranges) and every
 * style goes through `transformStyle`:
 * - `glyphs` points to our own glyphs;
 * - the labels of the base map move to the typeface of the interface (bold if the original was), so
 *   the base map does not ask for fonts that do not exist here.
 */
import type maplibregl from "maplibre-gl";

export const DARK_STYLE_URL = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";

export const SATELLITE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    "esri-satellite": {
      type: "raster",
      tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
      tileSize: 256,
      attribution: "Tiles &copy; Esri",
    },
  },
  layers: [{ id: "satellite-layer", type: "raster", source: "esri-satellite", minzoom: 0, maxzoom: 22 }],
};

/** Path of the glyphs (resolved against the origin of the page: MapLibre asks for an absolute URL). */
export const GLYPHS_PATH = "/map/glyphs/{fontstack}/{range}.pbf";

export function glyphsUrl(origin: string = typeof window === "undefined" ? "" : window.location.origin): string {
  return `${origin}${GLYPHS_PATH}`;
}

/** Own typeface that replaces one of the base map. */
export function ownSource(sources: unknown): string[] {
  const text = Array.isArray(sources) ? sources.join(" ") : String(sources ?? "");
  return /bold|semibold|black|heavy/i.test(text) ? ["AtkinsonNext-Bold"] : ["AtkinsonNext-Regular"];
}

/** MapLibre's `transformStyle`: our own glyphs and the typeface of the interface in every label. */
export function transformStyle(
  _previous: maplibregl.StyleSpecification | undefined,
  next: maplibregl.StyleSpecification
): maplibregl.StyleSpecification {
  const layers = next.layers.map((layer) => {
    if (layer.type !== "symbol" || !layer.layout || !("text-font" in layer.layout)) return layer;
    return { ...layer, layout: { ...layer.layout, "text-font": ownSource(layer.layout["text-font"]) } };
  });
  return { ...next, glyphs: glyphsUrl(), layers } as maplibregl.StyleSpecification;
}
