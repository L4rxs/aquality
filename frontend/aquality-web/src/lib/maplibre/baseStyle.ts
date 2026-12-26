// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Estilos del mapa base con glifos propios (F24a).
 *
 * Las etiquetas de la red (identificadores, diámetros, tipos de válvula) necesitan
 * glifos. Los de CARTO solo existen con su estilo y con Internet; el satélite no
 * trae ninguno y una instalación sin salida tampoco los tendría. Por eso la
 * plataforma sirve los suyos (`public/map/glyphs`, Atkinson Hyperlegible Next y
 * Mono, licencia OFL, rangos latinos) y todo estilo pasa por `transformarEstilo`:
 * - `glyphs` apunta a los glifos propios;
 * - las etiquetas del mapa base pasan a la tipografía de la interfaz (negrita si
 *   la original lo era), así el mapa base no pide fuentes que no existen aquí.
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

/** Ruta de los glifos (se resuelve contra el origen de la página: MapLibre pide una URL absoluta). */
export const GLYPHS_PATH = "/map/glyphs/{fontstack}/{range}.pbf";

export function glyphsUrl(origin: string = typeof window === "undefined" ? "" : window.location.origin): string {
  return `${origin}${GLYPHS_PATH}`;
}

/** Tipografía propia que reemplaza a una del mapa base. */
export function ownSource(sources: unknown): string[] {
  const text = Array.isArray(sources) ? sources.join(" ") : String(sources ?? "");
  return /bold|semibold|black|heavy/i.test(text) ? ["AtkinsonNext-Bold"] : ["AtkinsonNext-Regular"];
}

/** `transformStyle` de MapLibre: glifos propios y tipografía de la interfaz en todas las etiquetas. */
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
