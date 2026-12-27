// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import maplibregl from "maplibre-gl";

import { absoluteUrl } from "@/lib/config/runtime";
import { DEMO_MODE } from "@/lib/demo";
import { ICON_PREFIX } from "@/lib/maplibre/hydraulicIcons";

// ─────────────────────────────────────────────────────────────────────────────
// DATA SOURCES (MVT)
// The base of the tiles arrives at run time from /config.json (F1). In demo mode the browser generates
// the tiles (see lib/demo/tileProtocol.ts).
// ─────────────────────────────────────────────────────────────────────────────

const tileBase = (martinUrl: string) => (DEMO_MODE ? "demo:/" : absoluteUrl(martinUrl));

// Tiles of the network: they are requested up to z14 and above it z14 is overzoomed (with extent
// 4096, a z14 tile has ~0.6 m of resolution: more than enough for a water network). z15 and z16
// used to be requested too: each zoom in or flight between z14 and z16 requested the whole screen
// again, each tile with its query in the API. Now zooming in above z14 requests nothing.
const TILE_LIMITS = { maxzoom: 14 } as const;

/** Network whose tiles are requested: its id and the version of its imported model. */
export type TiledNetwork = { id: number; version?: string | null };
/** Without a chosen network (F13): every network of the user's organization. */
export type TileOrganization = { organizationId: number | null; version?: string | null };

/** Name of each layer in the tile functions (0020c). */
const MVT_NAMES = { nodos: "nodes", tuberias: "pipes" } as const;

/**
 * URL of the tiles of a layer (step 0A of F27).
 *
 * With a chosen network ONLY its tiles are requested (`mvt_network_*` functions of the API) with
 * `?network=<id>&v=<version>`: each URL is cached apart and the version changes on each import,
 * so a freshly imported network is seen at once. Besides, the tile brings a
 * single network and, below z13, only the trunk mains (less browser memory with large networks).
 *
 * Without a chosen network (F13) the tiles of every network of the user's organization are
 * requested (`?org=<id>`): the views of every network of the platform are no longer published and
 * the API only answers for the own organization. While the organization is unknown `org=0` is
 * requested, which is rejected (empty map).
 */
export function tilesUrl(
  martinUrl: string,
  layer: "nodos" | "tuberias",
  source: TiledNetwork | TileOrganization | null,
): string {
  if (DEMO_MODE) return `${tileBase(martinUrl)}/mvt_${MVT_NAMES[layer]}/{z}/{x}/{y}`;
  const v = encodeURIComponent(source?.version || "0");
  if (source != null && "id" in source) {
    return `${tileBase(martinUrl)}/mvt_network_${MVT_NAMES[layer]}/{z}/{x}/{y}?network=${source.id}&v=${v}`;
  }
  const org = source?.organizationId ?? 0;
  return `${tileBase(martinUrl)}/mvt_network_${MVT_NAMES[layer]}/{z}/{x}/{y}?org=${org}&v=${v}`;
}

/**
 * The tiles need the session cookie (E0b). Behind Caddy they are on the same origin and the browser
 * sends it by itself; in development the API is on another port and it has to be asked for.
 */
export function tileRequest(url: string, resourceType?: string): maplibregl.RequestParameters {
  return resourceType === "Tile" && url.includes("/tiles/mvt_network_") ? { url, credentials: "include" } : { url };
}

type TileSource = TiledNetwork | TileOrganization | null;

export const nodesSourceSpec = (martinUrl: string, network: TileSource = null) => ({
  type: "vector" as const,
  tiles: [tilesUrl(martinUrl, "nodos", network)],
  ...TILE_LIMITS,
});

export const pipesSourceSpec = (martinUrl: string, network: TileSource = null) => ({
  type: "vector" as const,
  tiles: [tilesUrl(martinUrl, "tuberias", network)],
  ...TILE_LIMITS,
});

// ─────────────────────────────────────────────────────────────────────────────
// MAP PALETTE ("Sala de Control", see DESIGN.md)
// MapLibre does not read CSS variables: these values replicate the tokens of the dark theme.
// Rule: normal goes in grey; only the abnormal carries colour, always with its own shape.
// ─────────────────────────────────────────────────────────────────────────────
export const MAP_COLORS = {
  base: "#141618",
  pipe: "#7A828B",
  pipeHover: "#C6CBD1",
  nodeNormal: "#7A828B",
  asset: "#C6CBD1",
  selection: "#E8EAEC",
  focus: "#8FB8DE",
  warning: "#F2B233",
  alarm: "#FF4D4D",
};

// Hydraulic confidence N0–N3 (Week 2). Without a decorative accent: the evidence is coded with
// luminance and shape in greys (N0 empty outline, N1 grey dot, N2 light dot, N3 light dot with a
// ring). Only a field validation with a high |Δ| takes a traffic light colour (amber 2–5 mca, red >
// 5 mca).
export const CONFIDENCE_STYLE = {
  0: { fill: "rgba(0,0,0,0)", stroke: "#646C75", radius: 4.5, tag: "N0 · Topología" },
  1: { fill: "#7A828B", stroke: "#7A828B", radius: 4, tag: "N1 · Simulado" },
  2: { fill: "#C6CBD1", stroke: "#C6CBD1", radius: 5, tag: "N2 · Calibrado (facturación)" },
  3: { fill: "#E8EAEC", stroke: "#E8EAEC", radius: 6, tag: "N3 · Validado en campo" },
} as const;
// Field validation (F6): |measured − simulated| marked ▲ and ■. They come from audit_rules
// (VALIDACION_DELTA_ADVERTENCIA / _ALARMA) with GET /network-elements/pressure-thresholds (hook
// useValidationThresholds); they used to be a fixed 2 and 5 mca here. Without a value from the rule
// nothing is marked.
export type ValidationThresholds = { warning: number | null; alarm: number | null };

/** Traffic light of a measured − simulated difference (in absolute value). */
export function deltaTrafficLight(abs: number | null, u: ValidationThresholds): "alarma" | "advertencia" | null {
  if (abs == null) return null;
  if (u.alarm != null && abs > u.alarm) return "alarma";
  if (u.warning != null && abs > u.warning) return "advertencia";
  return null;
}

// Pressure thresholds in nodes (F5): they come from audit_rules through the API (GET
// /network-elements/pressure-thresholds, hook usePressureThresholds): below the minimum of Art. 61
// is an alarm (■), above the static maximum of Art. 62 a warning (▲). Without a rule (null) nothing
// is marked. There is no fixed pressure value here.
export type PressureThresholds = { minimum: number | null; maximum: number | null };
export const NO_THRESHOLDS: PressureThresholds = { minimum: null, maximum: null };

/** Value of a layer property: a MapLibre expression or a constant. */
export type MapExpression = maplibregl.ExpressionSpecification | string;
type Expr = maplibregl.ExpressionSpecification;
type PressureState = "alarma" | "advertencia" | "normal";

/** Pressure of the node; without data it is null (a value is not invented). */
const pressure: Expr = ["coalesce", ["get", "avg_pressure"], ["get", "current_pressure"]];
const hasPressure: Expr = ["!=", pressure, null];

/** "alarma" | "advertencia" | "normal" according to the thresholds of the network. */
export function pressureStatus(u: PressureThresholds): Expr | PressureState {
  const cases: unknown[] = ["case"];
  if (u.minimum != null) cases.push(["all", hasPressure, ["<", ["to-number", pressure], u.minimum]], "alarma");
  if (u.maximum != null) cases.push(["all", hasPressure, [">", ["to-number", pressure], u.maximum]], "advertencia");
  if (cases.length === 1) return "normal";
  cases.push("normal");
  return cases as Expr;
}

/** Pressure status in the interface (same criterion as the map). */
export function pressureStatusOf(value: number | null | undefined, u: PressureThresholds): PressureState {
  if (value == null || !Number.isFinite(value)) return "normal";
  if (u.minimum != null && value < u.minimum) return "alarma";
  if (u.maximum != null && value > u.maximum) return "advertencia";
  return "normal";
}

/**
 * Element with its own symbol at the junction (F24a: hydrant, sensor or meter from `[TAGS]`); "" if
 * it has none.
 */
const element: Expr = ["coalesce", ["get", "element"], ""];
const isElement: Expr = ["!=", element, ""];

/** Symbol of a junction in the normal state: a dot, or that of its element (F24a). */
const normalSymbol: Expr = [
  "match", element,
  "hidrante", `${ICON_PREFIX}hidrante`,
  "sensor", `${ICON_PREFIX}sensor`,
  "medidor", `${ICON_PREFIX}medidor`,
  "dot-sdf",
];

/** Colour by pressure status. The elements (hydrant, sensor…) go in the light grey of the assets. */
export const colorByStatus = (u: PressureThresholds): Expr =>
  ["match", pressureStatus(u), "alarma", MAP_COLORS.alarm, "advertencia", MAP_COLORS.warning,
    ["case", isElement, MAP_COLORS.asset, MAP_COLORS.nodeNormal]];

/**
 * Shape by pressure status: square (alarm), triangle (warning), dot or symbol of the element
 * (normal).
 */
export const shapeByStatus = (u: PressureThresholds): Expr =>
  ["match", pressureStatus(u), "alarma", "square-sdf", "advertencia", "triangle-sdf", normalSymbol];

/**
 * Size of a ■/▲ by zoom in any results layer (F24a): the same curve as the nodes of the network, so
 * an abnormal state reads the same on the map, the confidence, the findings, the calibration and
 * the shutdowns.
 */
export const STATUS_SIZE: Expr = ["interpolate", ["linear"], ["zoom"], 10, 0.3, 13, 0.42, 15, 0.6, 18, 1.0];

/** Halo in the background colour for every symbol over the map (it reads over pipes). */
export const SYMBOL_HALO = { "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1.5 } as const;

/** The abnormal ones are drawn above the normal ones. */
export const statusOrder = (u: PressureThresholds): Expr =>
  ["match", pressureStatus(u), "alarma", 2, "advertencia", 1, 0];

/** Size of the node symbol: the normal ones are discreet, the abnormal ones stand out. */
export const nodeSize = (u: PressureThresholds): Expr => {
  const normal: Expr = ["==", pressureStatus(u), "normal"];
  // The abnormal status rules over the symbol of the element (double coding ■/▲). F24a: the ■/▲
  // grows with the zoom more slowly than before (23 px at size 1). At low zoom the neighbourhoods
  // with low pressure were continuous red stains; now each node can be told apart (7 px at z10, 10
  // at z13) and is never hidden.
  return [
    "interpolate", ["linear"], ["zoom"],
    10, ["case", ["all", normal, isElement], 0.45, normal, 0.22, 0.3],
    13, ["case", ["all", normal, isElement], 0.6, normal, 0.3, 0.42],
    15, ["case", ["all", normal, isElement], 0.8, normal, 0.42, 0.6],
    18, ["case", ["all", normal, isElement], 1.05, normal, 0.6, 1.0],
  ];
};

const diameterData: Expr = ["to-number", ["get", "diameter_mm"], 0];
const hasDiameter: Expr = [">", diameterData, 0];

/** Width (px) by diameter at a zoom: continuous, the mains read before the distribution pipes. */
const widthByDiameter = (k: number, extra: number): Expr => [
  "case",
  hasDiameter,
  ["+", extra, ["*", k, ["interpolate", ["linear"], diameterData, 50, 0.6, 100, 0.9, 200, 1.4, 400, 2.2, 800, 3.2]]],
  // Without a diameter in the model: fixed thin stroke (a diameter is not invented)
  ["+", extra, ["*", k, 0.5]],
];

/** Pipe width by diameter and zoom (F24a: continuous instead of three classes). */
const pipeWidth = (extra: number): Expr =>
  ["interpolate", ["linear"], ["zoom"], 10, widthByDiameter(0.8, extra * 0.5), 16, widthByDiameter(2.5, extra)];

/** Width of the flow dash: a fraction of the pipe, never less than 1 px. */
const flowWidth: Expr = [
  "interpolate", ["linear"], ["zoom"],
  13, ["max", 1, ["*", 0.45, widthByDiameter(1.6, 0)]],
  16, ["max", 1, ["*", 0.45, widthByDiameter(2.5, 0)]],
];

// ─────────────────────────────────────────────────────────────────────────────
// 1. PIPES: OUTLINE (wide click area and selection highlight)
// ─────────────────────────────────────────────────────────────────────────────
export const pipesCasingLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-casing-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  paint: {
    "line-width": pipeWidth(6),
    "line-color": [
      "case",
      ["boolean", ["feature-state", "selected"], false], MAP_COLORS.focus,
      ["boolean", ["feature-state", "hover"], false], MAP_COLORS.pipeHover,
      MAP_COLORS.base,
    ],
    "line-opacity": [
      "case",
      ["boolean", ["feature-state", "selected"], false], 0.9,
      ["boolean", ["feature-state", "hover"], false], 0.35,
      0.6,
    ],
  },
  layout: {
    "line-join": "round",
    "line-cap": "round",
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 2. PIPES: STROKE (neutral grey; white when selected)
// ─────────────────────────────────────────────────────────────────────────────
export const pipesCoreLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-core-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  paint: {
    "line-width": pipeWidth(0),
    "line-color": [
      "case",
      ["boolean", ["feature-state", "selected"], false], MAP_COLORS.selection,
      MAP_COLORS.pipe,
    ],
    "line-opacity": 1.0,
  },
  layout: {
    "line-join": "round",
    "line-cap": "round",
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 3. NODES: selection and hover RING
// ─────────────────────────────────────────────────────────────────────────────
export const nodesHaloLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-halo-layer",
  type: "circle",
  source: "nodos",
  "source-layer": "mvt_nodes",
  paint: {
    "circle-radius": [
      "interpolate", ["linear"], ["zoom"],
      10, 9,
      14, 14,
      18, 22,
    ],
    "circle-color": "transparent",
    "circle-stroke-color": [
      "case",
      ["boolean", ["feature-state", "selected"], false], MAP_COLORS.selection,
      MAP_COLORS.pipeHover,
    ],
    "circle-stroke-width": [
      "case",
      ["boolean", ["feature-state", "selected"], false], 2,
      ["boolean", ["feature-state", "hover"], false], 1.5,
      0,
    ],
    "circle-stroke-opacity": [
      "case",
      ["boolean", ["feature-state", "selected"], false], 1,
      ["boolean", ["feature-state", "hover"], false], 0.7,
      0,
    ],
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 4. CONSUMPTION NODES: shape and colour by pressure status
// ─────────────────────────────────────────────────────────────────────────────
export const nodesJunctionLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-junction-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  filter: ["==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    // Until the thresholds of the network arrive (useAnomaliesLayer) nothing is marked
    "icon-image": shapeByStatus(NO_THRESHOLDS),
    "icon-size": nodeSize(NO_THRESHOLDS),
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
    // The abnormal ones are drawn above the normal ones
    "symbol-sort-key": statusOrder(NO_THRESHOLDS),
  },
  paint: {
    "icon-color": colorByStatus(NO_THRESHOLDS),
    // Halo in the background colour: the symbol reads above the pipe
    "icon-halo-color": MAP_COLORS.base,
    "icon-halo-width": 1,
    "icon-opacity": 1,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 5. SINGULAR ASSETS (tanks, pumps, valves, intakes): neutral token
// ─────────────────────────────────────────────────────────────────────────────
const activeSize: Expr = [
  "interpolate", ["linear"], ["zoom"],
  10, 0.7,
  14, 1.1,
  18, 1.6,
];

export const nodesSymbolLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-symbol-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  filter: ["!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": "asset-sdf",
    "icon-size": activeSize,
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
  },
  paint: {
    "icon-color": MAP_COLORS.asset,
    "icon-opacity": 1,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 6. ICON of the singular asset, in dark ink over the token
// ─────────────────────────────────────────────────────────────────────────────
export const nodesIconLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-icon-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  filter: ["!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": [
      "match",
      ["downcase", ["coalesce", ["get", "type"], "junction"]],
      "reservoir", `${ICON_PREFIX}embalse`,
      "tank", `${ICON_PREFIX}tanque`,
      `${ICON_PREFIX}union`,
    ],
    "icon-size": activeSize,
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
  },
  paint: {
    // SDF icon in dark ink over the light token (DESIGN.md)
    "icon-color": MAP_COLORS.base,
    "icon-opacity": 1.0,
  },
};

// ═════════════════════════════════════════════════════════════════════════════
// F24a — NETWORK CARTOGRAPHY
// Every layer comes from the SAME tile sources ("tuberias" and "nodos"): the animated flow, the
// symbols and the labels neither duplicate sources nor load GeoJSON of the network (bounded memory
// in large networks, D-F11-5).
// ═════════════════════════════════════════════════════════════════════════════

/** Typefaces of the map (our own glyphs in /map/glyphs, see lib/maplibre/baseStyle.ts). */
export const MAP_FONTS = {
  text: ["AtkinsonNext-Regular"],
  bold: ["AtkinsonNext-Bold"],
  // DESIGN.md: monospaced only for asset identifiers
  id: ["AtkinsonMono-Regular"],
} as const;

const linkType: Expr = ["coalesce", ["get", "type"], "pipe"];
const flow: Expr = ["to-number", ["get", "flow_lps"], 0];
const velocity: Expr = ["to-number", ["get", "velocity_ms"], 0];

/** Image of the valve by type and setpoint, with the filled variant if it is closed. */
const valveImage: Expr = [
  "concat",
  ICON_PREFIX,
  [
    "match", ["upcase", ["coalesce", ["get", "valve_type"], ""]],
    "PRV", "valvula-prv",
    "PSV", "valvula-psv",
    "PBV", "valvula-pbv",
    "FCV", "valvula-fcv",
    "GPV", "valvula-gpv",
    // TCV with setpoint 0 = open gate: isolation valve (see valveIcon)
    "TCV", ["case", [">", ["to-number", ["get", "setpoint"], 0], 0], "valvula-tcv", "valvula-cierre"],
    "valvula-generica",
  ],
  ["case", ["==", ["get", "initial_status"], "cerrada"], "-cerrada", ""],
];

// ─────────────────────────────────────────────────────────────────────────────
// 7. CLOSED PIPES ([STATUS] CLOSED): broken stroke over the pipe
// ─────────────────────────────────────────────────────────────────────────────
export const pipesClosedLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-cerradas-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  filter: ["all", ["==", linkType, "pipe"], ["==", ["get", "initial_status"], "cerrada"]],
  paint: { "line-color": MAP_COLORS.base, "line-width": pipeWidth(0.5), "line-dasharray": [1.2, 1.2] },
  layout: { "line-cap": "butt" },
};

// ─────────────────────────────────────────────────────────────────────────────
// 8. ANIMATED FLOW: light dash that advances in the direction of the mean flow of the last
//    simulation. Six families over the same source (direction × speed), each with one layer per
//    phase of the dash (`DASH_PHASES`). The animation only alternates `line-opacity` (a constant):
//    in MapLibre 5 changing `line-dasharray` reprocesses every tile of the source in the worker, so
//    the dash is never changed. The layers of a family share filter and layout, and MapLibre groups
//    them in a single bucket: the geometry is not duplicated. With reduced motion they are hidden
//    and fixed arrows are shown.
// ─────────────────────────────────────────────────────────────────────────────
export const VELOCITY_CLASSES = [
  { class: 1, from: 0, to: 0.3, tag: "menos de 0,3 m/s" },
  { class: 2, from: 0.3, to: 1, tag: "0,3 a 1 m/s" },
  { class: 3, from: 1, to: Infinity, tag: "1 m/s o más" },
] as const;

/** Flow below which it is not animated (L/s): practically still pipe. */
export const COMPUTED_FLOW_MIN = 0.01;

export const FLOW_MIN_ZOOM = 14;

/**
 * Dash of 3 and gap of 3 (in line widths) shifted 0..5 units in the drawing direction of the pipe.
 * Going up through the phases makes the dash advance with the drawing (positive flow); going down,
 * against it (negative).
 */
export const DASH_PHASES: number[][] = [
  [3, 3],
  [0, 1, 3, 2],
  [0, 2, 3, 1],
  [0, 3, 3, 0],
  [1, 3, 2, 0],
  [2, 3, 1, 0],
];

export type FlowDirection = "pos" | "neg";

export const FLOW_OPACITY = 0.9;

export function flowId(direction: FlowDirection, speedClass: number, phase: number): string {
  return `flujo-${direction}-${speedClass}-f${phase}`;
}

export const flowLayers: maplibregl.LayerSpecification[] = (["pos", "neg"] as const).flatMap((direction) =>
  VELOCITY_CLASSES.flatMap(({ class: speedClass, from, to }) =>
    DASH_PHASES.map((dash, phase) => ({
      id: flowId(direction, speedClass, phase),
      type: "line" as const,
      source: "tuberias",
      "source-layer": "mvt_pipes",
      minzoom: FLOW_MIN_ZOOM,
      filter: [
        "all",
        ["!=", linkType, "valve"],
        direction === "pos" ? [">", flow, COMPUTED_FLOW_MIN] : ["<", flow, -COMPUTED_FLOW_MIN],
        [">=", velocity, from],
        ...(Number.isFinite(to) ? [["<", velocity, to] satisfies Expr] : []),
      ] as Expr,
      paint: {
        "line-color": MAP_COLORS.pipeHover,
        "line-width": flowWidth,
        "line-opacity": phase === 0 ? FLOW_OPACITY : 0,
        "line-opacity-transition": { duration: 0, delay: 0 },
        "line-dasharray": dash,
      },
      layout: { "line-cap": "butt", "line-join": "round" },
    }))
  )
);

export const flowArrowsLayerSpec: maplibregl.LayerSpecification = {
  id: "flujo-flechas",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: 15,
  filter: ["all", ["!=", linkType, "valve"], [">", ["abs", flow], COMPUTED_FLOW_MIN]],
  layout: {
    visibility: "none",
    "symbol-placement": "line",
    "symbol-spacing": 110,
    "icon-image": `${ICON_PREFIX}flecha`,
    "icon-size": ["interpolate", ["linear"], ["zoom"], 15, 0.42, 18, 0.62],
    "icon-rotate": ["case", ["<", flow, 0], 180, 0],
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
  },
  paint: { "icon-color": MAP_COLORS.pipeHover, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1 },
};

// ─────────────────────────────────────────────────────────────────────────────
// 9. VALVES AND PUMPS on their link (centre of the link, aligned with it)
// ─────────────────────────────────────────────────────────────────────────────
/**
 * Regulating valve: PRV, PSV, PBV, FCV, GPV and TCV with setpoint > 0. They are few and change the
 * behaviour of the network: seen from z15. The shut-off ones (TCV with setpoint 0) and those the
 * model leaves without a type are many and only isolate: from z17.
 */
export const isControlValve: Expr = [
  "match", ["upcase", ["coalesce", ["get", "valve_type"], ""]],
  ["PRV", "PSV", "PBV", "FCV", "GPV"], true,
  "TCV", [">", ["to-number", ["get", "setpoint"], 0], 0],
  false,
];

/** Closest zoom of the map: a layer whose `minzoom` reaches it is never drawn (see hydraulicIcons.test.ts). */
export const MAP_MAX_ZOOM = 18;
export const CONTROL_VALVES_ZOOM = 15;
export const SHUTDOWN_VALVES_ZOOM = 17;
export const PUMPS_ZOOM = 15;

const valvesLayer = (id: string, minzoom: number, regulation: boolean): maplibregl.LayerSpecification => ({
  id,
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom,
  filter: ["all", ["==", linkType, "valve"], regulation ? isControlValve : ["!", isControlValve]],
  layout: {
    "symbol-placement": "line-center",
    "icon-image": valveImage,
    "icon-size": ["interpolate", ["linear"], ["zoom"], 15, 0.6, 16, 0.8, 18, 1.1],
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
    "icon-ignore-placement": true,
  },
  paint: { "icon-color": MAP_COLORS.selection, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1.5 },
});

export const valvesControlLayerSpec = valvesLayer("valvulas-regulacion", CONTROL_VALVES_ZOOM, true);
export const valvesShutdownLayerSpec = valvesLayer("valvulas-cierre", SHUTDOWN_VALVES_ZOOM, false);
export const valveLayers = [valvesControlLayerSpec, valvesShutdownLayerSpec];

export const pumpsPlateLayerSpec: maplibregl.LayerSpecification = {
  id: "bombas-ficha-layer",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: PUMPS_ZOOM,
  filter: ["==", linkType, "pump"],
  layout: {
    "symbol-placement": "line-center",
    "icon-image": "asset-sdf",
    "icon-size": activeSize,
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
    "icon-ignore-placement": true,
  },
  paint: { "icon-color": MAP_COLORS.asset },
};

export const pumpsIconLayerSpec: maplibregl.LayerSpecification = {
  id: "bombas-icono-layer",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: PUMPS_ZOOM,
  filter: ["==", linkType, "pump"],
  layout: {
    "symbol-placement": "line-center",
    // The triangle points from the start node to the end node: the pumping direction
    "icon-image": `${ICON_PREFIX}bomba`,
    "icon-size": activeSize,
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
    "icon-ignore-placement": true,
  },
  paint: { "icon-color": MAP_COLORS.base },
};

// ─────────────────────────────────────────────────────────────────────────────
// 10. LABELS BY ZOOM: assets from z13, regulating valves and pumps from z16 (shut-off ones from
//     z17), diameters from z17 and junction identifiers from z17.5. Secondary text in grey with a
//     background halo; never below 12 px.
// ─────────────────────────────────────────────────────────────────────────────
const labelPaint = {
  "text-color": "#A8AFB7",
  "text-halo-color": MAP_COLORS.base,
  "text-halo-width": 1.5,
};

export const assetsLabelsLayerSpec: maplibregl.LayerSpecification = {
  id: "etiquetas-activos",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  minzoom: 13,
  filter: ["in", ["downcase", ["coalesce", ["get", "type"], ""]], ["literal", ["tank", "reservoir"]]],
  layout: {
    "text-field": ["get", "id"],
    "text-font": MAP_FONTS.id as unknown as string[],
    "text-size": 12,
    "text-offset": [0, 1.6],
    "text-anchor": "top",
    "text-optional": true,
  },
  paint: labelPaint,
};

export const linksLabelsLayerSpec: maplibregl.LayerSpecification = {
  id: "etiquetas-enlaces",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: 16,
  filter: [
    "any",
    // Labels of the shut-off valves only when their icons are seen (z17)
    ["all", ["==", linkType, "valve"], ["any", isControlValve, [">=", ["zoom"], SHUTDOWN_VALVES_ZOOM]]],
    ["==", linkType, "pump"],
    ["all", [">=", ["zoom"], 17], [">", diameterData, 0]],
  ],
  layout: {
    "symbol-placement": "line",
    "symbol-spacing": 260,
    "text-field": [
      "case",
      ["==", linkType, "valve"], ["concat", ["coalesce", ["get", "valve_type"], "Válvula"], " · ", ["get", "id"]],
      ["==", linkType, "pump"], ["get", "id"],
      ["concat", "Ø ", ["to-string", ["round", diameterData]], " mm"],
    ],
    "text-font": MAP_FONTS.text as unknown as string[],
    "text-size": 12,
    // Valves and pumps carry an icon at the centre of the link: the label is moved further away so
    // as not to cover it
    "text-offset": ["case", ["in", linkType, ["literal", ["valve", "pump"]]], ["literal", [0, -2]], ["literal", [0, -1.1]]],
    "text-keep-upright": true,
    "text-optional": true,
  },
  paint: labelPaint,
};

export const junctionsLabelsLayerSpec: maplibregl.LayerSpecification = {
  id: "etiquetas-uniones",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  minzoom: 17.5,
  filter: ["==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    "text-field": ["get", "id"],
    "text-font": MAP_FONTS.id as unknown as string[],
    "text-size": 12,
    "text-offset": [0.9, 0],
    "text-anchor": "left",
    "text-optional": true,
  },
  paint: labelPaint,
};

/** Own filter of a layer (background ones have none). */
export const filterOf = (spec: maplibregl.LayerSpecification): maplibregl.ExpressionSpecification | undefined =>
  "filter" in spec ? (spec.filter as maplibregl.ExpressionSpecification) : undefined;
