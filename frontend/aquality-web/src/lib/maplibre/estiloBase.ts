// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Estilos del mapa base con glifos propios (F24a).
 *
 * Las etiquetas de la red (identificadores, diámetros, tipos de válvula) necesitan
 * glifos. Los de CARTO solo existen con su estilo y con Internet; el satélite no
 * trae ninguno y una instalación sin salida tampoco los tendría. Por eso la
 * plataforma sirve los suyos (`public/mapa/glifos`, Atkinson Hyperlegible Next y
 * Mono, licencia OFL, rangos latinos) y todo estilo pasa por `transformarEstilo`:
 * - `glyphs` apunta a los glifos propios;
 * - las etiquetas del mapa base pasan a la tipografía de la interfaz (negrita si
 *   la original lo era), así el mapa base no pide fuentes que no existen aquí.
 */
import type maplibregl from "maplibre-gl";

export const ESTILO_OSCURO_URL = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";

export const ESTILO_SATELITE: maplibregl.StyleSpecification = {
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
export const RUTA_GLIFOS = "/mapa/glifos/{fontstack}/{range}.pbf";

export function urlGlifos(origen: string = typeof window === "undefined" ? "" : window.location.origin): string {
  return `${origen}${RUTA_GLIFOS}`;
}

/** Tipografía propia que reemplaza a una del mapa base. */
export function fuentePropia(fuentes: unknown): string[] {
  const texto = Array.isArray(fuentes) ? fuentes.join(" ") : String(fuentes ?? "");
  return /bold|semibold|black|heavy/i.test(texto) ? ["AtkinsonNext-Bold"] : ["AtkinsonNext-Regular"];
}

/** `transformStyle` de MapLibre: glifos propios y tipografía de la interfaz en todas las etiquetas. */
export function transformarEstilo(
  _anterior: maplibregl.StyleSpecification | undefined,
  siguiente: maplibregl.StyleSpecification
): maplibregl.StyleSpecification {
  const layers = siguiente.layers.map((capa) => {
    if (capa.type !== "symbol" || !capa.layout || !("text-font" in capa.layout)) return capa;
    return { ...capa, layout: { ...capa.layout, "text-font": fuentePropia(capa.layout["text-font"]) } };
  });
  return { ...siguiente, glyphs: urlGlifos(), layers } as maplibregl.StyleSpecification;
}
