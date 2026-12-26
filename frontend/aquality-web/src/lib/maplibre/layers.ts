// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Order and life cycle of the map layers (step 0 of F9).
 *
 * Problem it solves (verification of F6 + F12 on the user's PC): the layers appeared
 * intermittently, the network covered the adjusted nodes of `/calibrations` and failed requests
 * piled up. The causes were:
 *  - each layer was added without `beforeId`, so its order depended on who arrived first (and the
 *    network was added on top again after reloading the style);
 *  - the layers waited for `map.isStyleLoaded()`, which is false while tiles are loading: if the
 *    last `styledata` arrived with tiles in flight, the layer was never added;
 *  - the ■/▲ icons were registered asynchronously and the symbol layers were added "when there were
 *    icons", in some later `styledata`.
 *
 * Here the order is explicit and does not depend on the moment:
 *   base map → network (pipes and nodes) → results (lines and circles)
 *   → symbols (■ alarm, ▲ warning) → tools.
 * Each group has a "slot": an empty, invisible layer that marks its ceiling. Every layer is added
 * with `beforeId` = the slot of its group.
 *
 * The slots and the ■/▲ shapes are created synchronously in `style.load` (`prepareStyle`), which
 * fires `LAYERS_READY_EVENT`. The layers of each screen are (re)created with that event, not with
 * each `styledata`.
 */
import { useEffect, useRef } from "react";
import type maplibregl from "maplibre-gl";
import { markFramed } from "./networkCamera";
import { MAP_COLORS } from "@/lib/maplibre/styles";

export type LayerGroup = "red" | "resultados" | "simbolos" | "herramientas";

/** Ceiling of each group: the layers of the group are inserted right below. */
export const SLOTS: Record<LayerGroup, string> = {
  red: "aq-ranura-red",
  resultados: "aq-ranura-resultados",
  simbolos: "aq-ranura-simbolos",
  herramientas: "aq-ranura-herramientas",
};

/** From bottom to top. */
const SLOT_ORDER: LayerGroup[] = ["red", "resultados", "simbolos", "herramientas"];

/** Fired when the slots and the ■/▲ shapes exist in the current style. */
export const LAYERS_READY_EVENT = "aq:capas-listas";
/** Fired when the network layers (pipes and nodes) were added. */
export const NETWORK_READY_EVENT = "aq:red-lista";

const ICON_SIZE = 64;

type Drawing = (ctx: CanvasRenderingContext2D) => void;

// Base shapes, in white so they can be coloured from the style (SDF). The status is coded with
// shape besides colour: dot = normal, triangle = warning, square = alarm, token = singular asset.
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
 * Registers the ■/▲ shapes (and the dot and the token) synchronously, only once per style. This way
 * a symbol layer is never added before its icon.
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

/** Diagonal alarm hatch to fill zones (F24a): it lets the network below be seen. */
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
  // Continuous diagonal between tiles: the main line and its two corners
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

/** Prefix of the numbered icons (`aq-num-7`): the number of the point of the plan. */
export const NUMBER_PREFIX = "aq-num-";
const NUMBER_SIZE = 52;

function drawNumber(n: number): { width: number; height: number; data: Uint8Array } | null {
  const canvas = document.createElement("canvas");
  canvas.width = NUMBER_SIZE;
  canvas.height = NUMBER_SIZE;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const r = NUMBER_SIZE / 2;
  // Neutral token (measuring is not abnormal): map background, light border and number.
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
 * Numbered icons on demand: a layer that asks for `aq-num-N` receives its token at that instant
 * (`styleimagemissing` allows a synchronous `addImage`). They do not depend on the fonts of the
 * base map (the satellite has none, and neither does an installation without Internet). It is
 * registered once per map.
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

/** Does the current style already have its slots? (It is the condition to add layers.) */
export function layersReady(map: maplibregl.Map): boolean {
  try {
    return Boolean(map.style) && Boolean(map.getLayer(SLOTS.herramientas));
  } catch {
    // The style is being replaced: not yet.
    return false;
  }
}

/**
 * Prepares a freshly loaded style (initial or after changing the base map): ■/▲ shapes and slots,
 * and tells the layers of each screen.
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

/** Adds a layer in its group (below the slot of the group). It does not duplicate it. */
export function addLayer(map: maplibregl.Map, spec: maplibregl.LayerSpecification, group: LayerGroup): void {
  if (map.getLayer(spec.id)) return;
  map.addLayer(spec, SLOTS[group]);
}

export type GroupedLayer = { spec: maplibregl.LayerSpecification; group: LayerGroup };

type LayerOptions = {
  /** Id of the screen's own GeoJSON source. */
  source: string;
  /** Data; `null` removes the source and its layers. */
  data: GeoJSON.FeatureCollection | null;
  /**
   * Layers over the source. They must come memoised (`useMemo`): if they change, they are
   * recreated; if only the data changes, the source is updated.
   */
  layers: GroupedLayer[];
};

function remove(map: maplibregl.Map, source: string, ids: string[]): void {
  if (!map.style) return;
  try {
    for (const id of ids) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(source)) map.removeSource(source);
  } catch {
    // The map is being destroyed: there is nothing left to remove.
  }
}

/**
 * GeoJSON source with its layers, in their group and with a deterministic order.
 *
 * - It is added as soon as the style has slots (without waiting for the tiles).
 * - After changing the base map (new `style.load`) it is added again once.
 * - Changing the data only calls `setData` (it does not recreate layers or request anything).
 * - It is removed when the screen unmounts.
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
        // New specification (e.g. the thresholds arrived): they are recreated.
        for (const c of createdLayers.current ?? []) if (map.getLayer(c.spec.id)) map.removeLayer(c.spec.id);
        createdLayers.current = layers;
      }
      for (const c of layers) addLayer(map, c.spec, c.group);
    };
    const afterNewStyle = () => {
      // The new style brings neither the source nor the layers: they are created again.
      createdLayers.current = null;
      apply();
    };
    apply();
    map.on(LAYERS_READY_EVENT, afterNewStyle);
    return () => {
      map.off(LAYERS_READY_EVENT, afterNewStyle);
    };
  }, [map, source, data, layers]);

  // Leaving the screen (or changing the source) removes its layers.
  useEffect(() => {
    if (!map) return;
    return () => {
      remove(map, source, (createdLayers.current ?? []).map((c) => c.spec.id));
      createdLayers.current = null;
    };
  }, [map, source]);
}

type TileLayerOptions = {
  /** Id of the screen's own vector source. */
  source: string;
  /** URL template of the tiles; `null` removes the source and its layers. */
  url: string | null;
  /** Layers over the source (memoised, as in `useGeoJSONLayer`). */
  layers: GroupedLayer[];
};

/**
 * Vector tile source of a screen, with its layers (F24b). Same cycle as `useGeoJSONLayer`: it is
 * added when the style has slots, comes back after changing the base map, changing the URL only
 * calls `setTiles` and it is removed on leaving the screen. The browser only keeps the tiles that
 * are seen.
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
 * Frames the map to a set of [lon, lat] points. With a single point it centres on it. It does
 * nothing without points.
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
 * Time the panels take to give up their width to the map (`padding` animated in 300 ms). An
 * `easeTo` of padding cuts any framing in progress, so the framing that follows opening a panel
 * waits for it to end (F24a).
 */
export const MARGIN_WAIT_MS = 350;

/** Frames once the panels have given up their width; it returns the cancellation. */
export function frameWhenMarginsSettle(
  map: maplibregl.Map,
  points: Array<[number, number]>,
  options: Parameters<typeof frame>[2] = {}
): () => void {
  const t = setTimeout(() => frame(map, points, options), MARGIN_WAIT_MS);
  return () => clearTimeout(t);
}

/** Every [lon, lat] vertex of a GeoJSON geometry. */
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
