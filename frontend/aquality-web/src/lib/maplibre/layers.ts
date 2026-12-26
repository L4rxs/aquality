// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Orden y ciclo de vida de las capas del mapa (paso 0 de F9).
 *
 * Problema que resuelve (verificación de F6 + F12 en el PC del usuario): las
 * capas aparecían de forma intermitente, la red tapaba los nodos ajustados de
 * `/calibrations` y se acumulaban peticiones fallidas. Las causas eran:
 *  - cada capa se agregaba sin `beforeId`, así que su orden dependía de quién
 *    llegara primero (y la red se volvía a agregar encima tras recargar el
 *    estilo);
 *  - las capas esperaban `map.isStyleLoaded()`, que es falso mientras hay
 *    teselas cargando: si el último `styledata` llegaba con teselas en vuelo,
 *    la capa no se agregaba nunca;
 *  - los íconos ■/▲ se registraban de forma asíncrona y las capas de símbolos
 *    se agregaban "cuando hubiera íconos", en algún `styledata` posterior.
 *
 * Aquí el orden es explícito y no depende del momento:
 *   mapa base → red (tuberías y nodos) → resultados (líneas y círculos)
 *   → símbolos (■ alarma, ▲ advertencia) → herramientas.
 * Cada grupo tiene una "ranura": una capa vacía e invisible que marca su techo.
 * Toda capa se agrega con `beforeId` = la ranura de su grupo.
 *
 * Las ranuras y las formas ■/▲ se crean de forma síncrona en `style.load`
 * (`prepararEstilo`), que dispara `EVENTO_CAPAS_LISTAS`. Las capas de cada
 * pantalla se (re)crean con ese evento, no con cada `styledata`.
 */
import { useEffect, useRef } from "react";
import type maplibregl from "maplibre-gl";
import { markFramed } from "./networkCamera";
import { MAP_COLORS } from "@/lib/maplibre/styles";

export type LayerGroup = "red" | "resultados" | "simbolos" | "herramientas";

/** Techo de cada grupo: las capas del grupo se insertan justo debajo. */
export const SLOTS: Record<LayerGroup, string> = {
  red: "aq-ranura-red",
  resultados: "aq-ranura-resultados",
  simbolos: "aq-ranura-simbolos",
  herramientas: "aq-ranura-herramientas",
};

/** De abajo hacia arriba. */
const SLOT_ORDER: LayerGroup[] = ["red", "resultados", "simbolos", "herramientas"];

/** Se dispara cuando las ranuras y las formas ■/▲ existen en el estilo actual. */
export const LAYERS_READY_EVENT = "aq:capas-listas";
/** Se dispara cuando las capas de la red (tuberías y nodos) se agregaron. */
export const NETWORK_READY_EVENT = "aq:red-lista";

const ICON_SIZE = 64;

type Drawing = (ctx: CanvasRenderingContext2D) => void;

// Formas base, en blanco para colorearlas desde el estilo (SDF). El estado se
// codifica con forma además de color: punto = normal, triángulo = advertencia,
// cuadrado = alarma, ficha = activo singular.
const SHAPES: Record<string, Drawing> = {
  "dot-sdf": (c) => {
    c.beginPath();
    c.arc(32, 32, 20, 0, Math.PI * 2);
    c.fill();
  },
  "square-sdf": (c) => c.fillRect(9, 9, 46, 46),
  "triangle-sdf": (c) => {
    c.beginPath();
    c.moveTo(32, 6);
    c.lineTo(60, 56);
    c.lineTo(4, 56);
    c.closePath();
    c.fill();
  },
  "asset-sdf": (c) => {
    c.beginPath();
    c.roundRect(5, 5, 54, 54, 10);
    c.fill();
  },
};

/**
 * Registra las formas ■/▲ (y el punto y la ficha) de forma síncrona, una sola
 * vez por estilo. Así una capa de símbolos nunca se agrega antes que su ícono.
 */
export function registerShapes(map: maplibregl.Map): void {
  for (const [id, draw] of Object.entries(SHAPES)) {
    if (map.hasImage(id)) continue;
    const canvas = document.createElement("canvas");
    canvas.width = ICON_SIZE;
    canvas.height = ICON_SIZE;
    const ctx = canvas.getContext("2d");
    if (!ctx) continue;
    ctx.fillStyle = "#FFFFFF";
    draw(ctx);
    const data = ctx.getImageData(0, 0, ICON_SIZE, ICON_SIZE);
    map.addImage(id, { width: ICON_SIZE, height: ICON_SIZE, data: new Uint8Array(data.data.buffer) }, {
      pixelRatio: 2,
      sdf: true,
    });
  }
}

/** Trama diagonal de alarma para rellenar zonas (F24a): deja ver la red debajo. */
export function registerFrames(map: maplibregl.Map): void {
  if (map.hasImage("aq-trama-alarma")) return;
  const t = 16;
  const canvas = document.createElement("canvas");
  canvas.width = t;
  canvas.height = t;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.strokeStyle = MAP_COLORS.alarm;
  ctx.lineWidth = 2;
  ctx.beginPath();
  // Diagonal continua entre baldosas: la línea principal y sus dos esquinas
  ctx.moveTo(0, t);
  ctx.lineTo(t, 0);
  ctx.moveTo(-t / 2, t / 2);
  ctx.lineTo(t / 2, -t / 2);
  ctx.moveTo(t / 2, t * 1.5);
  ctx.lineTo(t * 1.5, t / 2);
  ctx.stroke();
  const data = ctx.getImageData(0, 0, t, t);
  map.addImage("aq-trama-alarma", { width: t, height: t, data: new Uint8Array(data.data.buffer) }, { pixelRatio: 2 });
}

/** Prefijo de los íconos numerados (`aq-num-7`): el número del punto del plan. */
export const NUMBER_PREFIX = "aq-num-";
const NUMBER_SIZE = 52;

function drawNumber(n: number): { width: number; height: number; data: Uint8Array } | null {
  const canvas = document.createElement("canvas");
  canvas.width = NUMBER_SIZE;
  canvas.height = NUMBER_SIZE;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const r = NUMBER_SIZE / 2;
  // Ficha neutra (medir no es anormal): fondo del mapa, borde y número claros.
  ctx.beginPath();
  ctx.arc(r, r, r - 3, 0, Math.PI * 2);
  ctx.fillStyle = MAP_COLORS.base;
  ctx.fill();
  ctx.lineWidth = 4;
  ctx.strokeStyle = MAP_COLORS.selection;
  ctx.stroke();
  ctx.fillStyle = MAP_COLORS.selection;
  ctx.font = `bold ${n >= 100 ? 18 : 24}px system-ui, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(String(n), r, r + 1);
  const data = ctx.getImageData(0, 0, NUMBER_SIZE, NUMBER_SIZE);
  return { width: NUMBER_SIZE, height: NUMBER_SIZE, data: new Uint8Array(data.data.buffer) };
}

/**
 * Íconos numerados bajo demanda: una capa que pide `aq-num-N` recibe su ficha
 * en el mismo instante (`styleimagemissing` admite `addImage` síncrono). No
 * dependen de las fuentes tipográficas del mapa base (el satélite no tiene, y
 * una instalación sin Internet tampoco). Se registra una vez por mapa.
 */
export function registerNumbersOnDemand(map: maplibregl.Map): void {
  map.on("styleimagemissing", (e: { id: string }) => {
    if (!e.id.startsWith(NUMBER_PREFIX) || map.hasImage(e.id)) return;
    const n = Number(e.id.slice(NUMBER_PREFIX.length));
    if (!Number.isInteger(n) || n < 1 || n > 999) return;
    const img = drawNumber(n);
    if (img) map.addImage(e.id, img, { pixelRatio: 2 });
  });
}

/** ¿El estilo actual ya tiene sus ranuras? (Es la condición para agregar capas.) */
export function layersReady(map: maplibregl.Map): boolean {
  try {
    return Boolean(map.style) && Boolean(map.getLayer(SLOTS.herramientas));
  } catch {
    // El estilo se está reemplazando: todavía no.
    return false;
  }
}

/**
 * Prepara un estilo recién cargado (inicial o tras cambiar el mapa base):
 * formas ■/▲ y ranuras, y avisa a las capas de cada pantalla.
 */
export function prepareStyle(map: maplibregl.Map): void {
  registerShapes(map);
  registerFrames(map);
  for (const group of SLOT_ORDER) {
    const id = SLOTS[group];
    if (!map.getLayer(id)) {
      map.addLayer({ id, type: "background", layout: { visibility: "none" }, paint: {} });
    }
  }
  map.fire(LAYERS_READY_EVENT);
}

/** Agrega una capa en su grupo (debajo de la ranura del grupo). No la duplica. */
export function addLayer(map: maplibregl.Map, spec: maplibregl.LayerSpecification, group: LayerGroup): void {
  if (map.getLayer(spec.id)) return;
  map.addLayer(spec, SLOTS[group]);
}

export type GroupedLayer = { spec: maplibregl.LayerSpecification; group: LayerGroup };

type LayerOptions = {
  /** Id de la fuente GeoJSON propia de la pantalla. */
  source: string;
  /** Datos; `null` retira la fuente y sus capas. */
  data: GeoJSON.FeatureCollection | null;
  /**
   * Capas sobre la fuente. Deben venir memorizadas (`useMemo`): si cambian, se
   * recrean; si solo cambian los datos, se actualiza la fuente.
   */
  layers: GroupedLayer[];
};

function remove(map: maplibregl.Map, source: string, ids: string[]): void {
  if (!map.style) return;
  try {
    for (const id of ids) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(source)) map.removeSource(source);
  } catch {
    // El mapa se está destruyendo: no queda nada que retirar.
  }
}

/**
 * Fuente GeoJSON con sus capas, en su grupo y con orden determinista.
 *
 * - Se agrega en cuanto el estilo tiene ranuras (sin esperar a las teselas).
 * - Tras cambiar el mapa base (nuevo `style.load`) se vuelve a agregar una vez.
 * - Cambiar los datos solo llama a `setData` (no recrea capas ni pide nada).
 * - Al desmontar la pantalla se retira.
 */
export function useGeoJSONLayer(map: maplibregl.Map | null, { source, data, layers }: LayerOptions): void {
  const createdLayers = useRef<GroupedLayer[] | null>(null);

  useEffect(() => {
    if (!map) return;
    const ids = layers.map((c) => c.spec.id);
    if (!data) {
      remove(map, source, ids);
      createdLayers.current = null;
      return;
    }
    const apply = () => {
      if (!layersReady(map)) return;
      const src = map.getSource(source) as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(data);
      else map.addSource(source, { type: "geojson", data: data });
      if (createdLayers.current !== layers) {
        // Especificación nueva (p. ej. llegaron los umbrales): se recrean.
        for (const c of createdLayers.current ?? []) if (map.getLayer(c.spec.id)) map.removeLayer(c.spec.id);
        createdLayers.current = layers;
      }
      for (const c of layers) addLayer(map, c.spec, c.group);
    };
    const afterNewStyle = () => {
      // El estilo nuevo no trae la fuente ni las capas: se crean de nuevo.
      createdLayers.current = null;
      apply();
    };
    apply();
    map.on(LAYERS_READY_EVENT, afterNewStyle);
    return () => {
      map.off(LAYERS_READY_EVENT, afterNewStyle);
    };
  }, [map, source, data, layers]);

  // Al salir de la pantalla (o al cambiar de fuente) se retiran sus capas.
  useEffect(() => {
    if (!map) return;
    return () => {
      remove(map, source, (createdLayers.current ?? []).map((c) => c.spec.id));
      createdLayers.current = null;
    };
  }, [map, source]);
}

type TileLayerOptions = {
  /** Id de la fuente vectorial propia de la pantalla. */
  source: string;
  /** Plantilla de URL de las teselas; `null` retira la fuente y sus capas. */
  url: string | null;
  /** Capas sobre la fuente (memorizadas, como en `useCapaGeoJSON`). */
  layers: GroupedLayer[];
};

/**
 * Fuente de teselas vectoriales propia de una pantalla, con sus capas (F24b).
 * Mismo ciclo que `useCapaGeoJSON`: se agrega cuando el estilo tiene ranuras,
 * vuelve tras cambiar el mapa base, cambiar la URL solo llama a `setTiles` y se
 * retira al salir de la pantalla. El navegador guarda solo las teselas que se ven.
 */
export function useTilesLayer(map: maplibregl.Map | null, { source, url, layers }: TileLayerOptions): void {
  const createdLayers = useRef<GroupedLayer[] | null>(null);

  useEffect(() => {
    if (!map) return;
    const ids = layers.map((c) => c.spec.id);
    if (!url) {
      remove(map, source, ids);
      createdLayers.current = null;
      return;
    }
    const apply = () => {
      if (!layersReady(map)) return;
      const src = map.getSource(source) as maplibregl.VectorTileSource | undefined;
      if (src) {
        if (src.tiles?.[0] !== url) src.setTiles([url]);
      } else map.addSource(source, { type: "vector", tiles: [url], minzoom: 0, maxzoom: 14 });
      if (createdLayers.current !== layers) {
        for (const c of createdLayers.current ?? []) if (map.getLayer(c.spec.id)) map.removeLayer(c.spec.id);
        createdLayers.current = layers;
      }
      for (const c of layers) addLayer(map, c.spec, c.group);
    };
    const afterNewStyle = () => {
      createdLayers.current = null;
      apply();
    };
    apply();
    map.on(LAYERS_READY_EVENT, afterNewStyle);
    return () => {
      map.off(LAYERS_READY_EVENT, afterNewStyle);
    };
  }, [map, source, url, layers]);

  useEffect(() => {
    if (!map) return;
    return () => {
      remove(map, source, (createdLayers.current ?? []).map((c) => c.spec.id));
      createdLayers.current = null;
    };
  }, [map, source]);
}

/**
 * Encuadra el mapa a un conjunto de puntos [lon, lat]. Con un solo punto se
 * centra en él. No hace nada sin puntos.
 */
export function frame(
  map: maplibregl.Map,
  points: Array<[number, number]>,
  options: { padding?: maplibregl.PaddingOptions | number; maxZoom?: number; duration?: number } = {}
): void {
  if (points.length === 0) return;
  let [minx, miny, maxx, maxy] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of points) {
    minx = Math.min(minx, x);
    miny = Math.min(miny, y);
    maxx = Math.max(maxx, x);
    maxy = Math.max(maxy, y);
  }
  const { padding = 80, maxZoom = 16, duration = 800 } = options;
  markFramed(map);
  map.fitBounds(
    [
      [minx, miny],
      [maxx, maxy],
    ],
    { padding, maxZoom, duration }
  );
}

/**
 * Tiempo que tardan los paneles en ceder su ancho al mapa (`padding` animado
 * en 300 ms). Un `easeTo` de padding corta cualquier encuadre en curso, así
 * que el encuadre que sigue a abrir un panel espera a que termine (F24a).
 */
export const MARGIN_WAIT_MS = 350;

/** `encuadrar` cuando los paneles ya cedieron su ancho; devuelve la cancelación. */
export function frameWhenMarginsSettle(
  map: maplibregl.Map,
  points: Array<[number, number]>,
  options: Parameters<typeof frame>[2] = {}
): () => void {
  const t = setTimeout(() => frame(map, points, options), MARGIN_WAIT_MS);
  return () => clearTimeout(t);
}

/** Todos los vértices [lon, lat] de una geometría GeoJSON. */
export function verticesOf(geom: GeoJSON.Geometry | null | undefined): Array<[number, number]> {
  if (!geom) return [];
  if (geom.type === "GeometryCollection") return geom.geometries.flatMap(verticesOf);
  const out: Array<[number, number]> = [];
  const walk = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === "number") out.push([c[0] as number, c[1] as number]);
    else if (Array.isArray(c)) c.forEach(walk);
  };
  walk(geom.coordinates);
  return out;
}
