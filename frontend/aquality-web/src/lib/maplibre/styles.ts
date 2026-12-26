// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import maplibregl from "maplibre-gl";

import { absoluteUrl } from "@/lib/config/runtime";
import { DEMO_MODE } from "@/lib/demo";
import { ICON_PREFIX } from "@/lib/maplibre/hydraulicIcons";

// ─────────────────────────────────────────────────────────────────────────────
// FUENTES DE DATOS (MVT)
// La base de Martin llega en tiempo de ejecución desde /config.json (F1).
// En modo demo las teselas las genera el navegador (ver lib/demo/tileProtocol.ts).
// ─────────────────────────────────────────────────────────────────────────────

const tileBase = (martinUrl: string) => (DEMO_MODE ? "demo:/" : absoluteUrl(martinUrl));

// Teselas de la red: se piden hasta la z14 y por encima se sobre-amplía la z14
// (con extent 4096, una tesela z14 tiene ~0,6 m de resolución: sobra para una
// red de acueducto). Antes se pedían también la z15 y la z16: cada acercamiento
// o vuelo entre z14 y z16 volvía a pedir toda la pantalla, cada tesela con su
// forward_auth en Caddy. Ahora acercarse por encima de z14 no pide nada.
const TILE_LIMITS = { maxzoom: 14 } as const;

/** Red cuyas teselas se piden: su id y la versión de su modelo importado. */
export type TiledNetwork = { id: number; version?: string | null };
/** Sin red elegida (F13): todas las redes de la organización del usuario. */
export type TileOrganization = { organizationId: number | null; version?: string | null };

/** Nombre de cada capa en Martin (0020c). */
const MVT_NAMES = { nodos: "nodes", tuberias: "pipes" } as const;

/**
 * URL de las teselas de una capa (paso 0A de F27).
 *
 * Con una red elegida se piden SOLO sus teselas (funciones `mvt_network_*` de
 * Martin) con `?network=<id>&v=<versión>`: Martin guarda en su caché cada URL por
 * separado y la versión cambia en cada importación, así que una red recién
 * importada se ve sin reiniciar Martin. Además la tesela trae una sola red y,
 * por debajo de la z13, solo lo troncal (menos memoria en el navegador con
 * redes grandes).
 *
 * Sin red elegida (F13) se piden las teselas de todas las redes de la
 * organización del usuario (`?org=<id>`): las vistas de todas las redes de la
 * plataforma ya no se publican y Caddy solo deja pasar la organización propia.
 * Mientras no se sabe la organización se pide `org=0`, que se rechaza (mapa vacío).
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
// PALETA DEL MAPA ("Sala de Control", ver DESIGN.md)
// MapLibre no lee variables CSS: estos valores replican los tokens del tema oscuro.
// Regla: lo normal va en gris; solo lo anormal lleva color, siempre con forma propia.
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

// Confianza hidráulica N0–N3 (Semana 2). Sin acento decorativo: la evidencia se
// codifica con luminancia y forma en grises (N0 contorno vacío, N1 punto gris,
// N2 punto claro, N3 punto claro con anillo). Solo una validación de campo con
// |Δ| alto toma color de semáforo (ámbar 2–5 mca, rojo > 5 mca).
export const CONFIDENCE_STYLE = {
  0: { fill: "rgba(0,0,0,0)", stroke: "#646C75", radius: 4.5, tag: "N0 · Topología" },
  1: { fill: "#7A828B", stroke: "#7A828B", radius: 4, tag: "N1 · Simulado" },
  2: { fill: "#C6CBD1", stroke: "#C6CBD1", radius: 5, tag: "N2 · Calibrado (facturación)" },
  3: { fill: "#E8EAEC", stroke: "#E8EAEC", radius: 6, tag: "N3 · Validado en campo" },
} as const;
// Validación de campo (F6): |medido − simulado| que se marca ▲ y ■. Llegan de
// auditoria_reglas (VALIDACION_DELTA_ADVERTENCIA / _ALARMA) con
// GET /network-elements/pressure-thresholds (hook useUmbralesValidacion); antes eran 2 y 5 mca
// fijos aquí. Sin valor de la regla no se marca nada.
export type ValidationThresholds = { warning: number | null; alarm: number | null };

/** Semáforo de una diferencia medido − simulado (en valor absoluto). */
export function deltaTrafficLight(abs: number | null, u: ValidationThresholds): "alarma" | "advertencia" | null {
  if (abs == null) return null;
  if (u.alarm != null && abs > u.alarm) return "alarma";
  if (u.warning != null && abs > u.warning) return "advertencia";
  return null;
}

// Umbrales de presión en nodos (F5): llegan de auditoria_reglas por la API
// (GET /network-elements/pressure-thresholds, hook useUmbralesPresion): bajo la mínima del
// Art. 61 es alarma (■), sobre la máxima estática del Art. 62 advertencia (▲).
// Sin regla (null) no se marca nada. Aquí no hay ningún valor de presión fijo.
export type PressureThresholds = { minimum: number | null; maximum: number | null };
export const NO_THRESHOLDS: PressureThresholds = { minimum: null, maximum: null };

/** Valor de una propiedad de capa: una expresión de MapLibre o una constante. */
export type MapExpression = maplibregl.ExpressionSpecification | string;
type Expr = maplibregl.ExpressionSpecification;
type PressureState = "alarma" | "advertencia" | "normal";

/** Presión del nodo; sin dato es null (no se inventa un valor). */
const pressure: Expr = ["coalesce", ["get", "avg_pressure"], ["get", "current_pressure"]];
const hasPressure: Expr = ["!=", pressure, null];

/** "alarma" | "advertencia" | "normal" según los umbrales de la red. */
export function pressureStatus(u: PressureThresholds): Expr | PressureState {
  const cases: unknown[] = ["case"];
  if (u.minimum != null) cases.push(["all", hasPressure, ["<", ["to-number", pressure], u.minimum]], "alarma");
  if (u.maximum != null) cases.push(["all", hasPressure, [">", ["to-number", pressure], u.maximum]], "advertencia");
  if (cases.length === 1) return "normal";
  cases.push("normal");
  return cases as Expr;
}

/** Estado de presión en la interfaz (mismo criterio que el mapa). */
export function pressureStatusOf(value: number | null | undefined, u: PressureThresholds): PressureState {
  if (value == null || !Number.isFinite(value)) return "normal";
  if (u.minimum != null && value < u.minimum) return "alarma";
  if (u.maximum != null && value > u.maximum) return "advertencia";
  return "normal";
}

/** Elemento con símbolo propio de la unión (F24a: hidrante, sensor o medidor de `[TAGS]`); "" si no tiene. */
const element: Expr = ["coalesce", ["get", "element"], ""];
const isElement: Expr = ["!=", element, ""];

/** Símbolo de una unión en estado normal: punto, o el de su elemento (F24a). */
const normalSymbol: Expr = [
  "match", element,
  "hidrante", `${ICON_PREFIX}hidrante`,
  "sensor", `${ICON_PREFIX}sensor`,
  "medidor", `${ICON_PREFIX}medidor`,
  "dot-sdf",
];

/** Color por estado de presión. Los elementos (hidrante, sensor…) van en el gris claro de los activos. */
export const colorByStatus = (u: PressureThresholds): Expr =>
  ["match", pressureStatus(u), "alarma", MAP_COLORS.alarm, "advertencia", MAP_COLORS.warning,
    ["case", isElement, MAP_COLORS.asset, MAP_COLORS.nodeNormal]];

/** Forma por estado de presión: cuadrado (alarma), triángulo (advertencia), punto o símbolo del elemento (normal). */
export const shapeByStatus = (u: PressureThresholds): Expr =>
  ["match", pressureStatus(u), "alarma", "square-sdf", "advertencia", "triangle-sdf", normalSymbol];

/**
 * Tamaño de un ■/▲ por zoom en cualquier capa de resultados (F24a): la misma
 * curva que los nudos de la red, para que un estado anormal se lea igual en
 * el mapa, la confianza, los hallazgos, la calibración y los cierres.
 */
export const STATUS_SIZE: Expr = ["interpolate", ["linear"], ["zoom"], 10, 0.3, 13, 0.42, 15, 0.6, 18, 1.0];

/** Halo del color del fondo para todo símbolo sobre el mapa (se lee sobre tuberías). */
export const SYMBOL_HALO = { "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1.5 } as const;

/** Los anormales se dibujan encima de los normales. */
export const statusOrder = (u: PressureThresholds): Expr =>
  ["match", pressureStatus(u), "alarma", 2, "advertencia", 1, 0];

/** Tamaño del símbolo de nodo: los normales son discretos, los anormales destacan. */
export const nodeSize = (u: PressureThresholds): Expr => {
  const normal: Expr = ["==", pressureStatus(u), "normal"];
  // El estado anormal manda sobre el símbolo del elemento (doble codificación ■/▲)
  // F24a: el ■/▲ crece con el zoom más despacio que antes (23 px a tamaño 1).
  // A zoom bajo los barrios con presión baja eran manchas rojas continuas; ahora
  // cada nudo se distingue (7 px en la z10, 10 en la z13) y nunca se oculta.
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

/** Ancho (px) por diámetro a un zoom: continuo, las matrices se leen antes que la distribución. */
const widthByDiameter = (k: number, extra: number): Expr => [
  "case",
  hasDiameter,
  ["+", extra, ["*", k, ["interpolate", ["linear"], diameterData, 50, 0.6, 100, 0.9, 200, 1.4, 400, 2.2, 800, 3.2]]],
  // Sin diámetro en el modelo: trazo fino fijo (no se inventa un diámetro)
  ["+", extra, ["*", k, 0.5]],
];

/** Grosor de tubería según diámetro y zoom (F24a: continuo en lugar de tres clases). */
const pipeWidth = (extra: number): Expr =>
  ["interpolate", ["linear"], ["zoom"], 10, widthByDiameter(0.8, extra * 0.5), 16, widthByDiameter(2.5, extra)];

/** Ancho de la raya del flujo: una fracción del tubo, nunca menor de 1 px. */
const flowWidth: Expr = [
  "interpolate", ["linear"], ["zoom"],
  13, ["max", 1, ["*", 0.45, widthByDiameter(1.6, 0)]],
  16, ["max", 1, ["*", 0.45, widthByDiameter(2.5, 0)]],
];

// ─────────────────────────────────────────────────────────────────────────────
// 1. TUBERÍAS: CONTORNO (zona de clic amplia y resalte de selección)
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
// 2. TUBERÍAS: TRAZO (gris neutro; blanco al seleccionar)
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
// 3. NODOS: ANILLO de selección y de paso del cursor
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
// 4. NODOS DE CONSUMO: forma y color por estado de presión
// ─────────────────────────────────────────────────────────────────────────────
export const nodesJunctionLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-junction-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  filter: ["==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    // Hasta que llegan los umbrales de la red (useAnomaliesLayer) nada se marca
    "icon-image": shapeByStatus(NO_THRESHOLDS),
    "icon-size": nodeSize(NO_THRESHOLDS),
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
    // Los anormales se dibujan encima de los normales
    "symbol-sort-key": statusOrder(NO_THRESHOLDS),
  },
  paint: {
    "icon-color": colorByStatus(NO_THRESHOLDS),
    // Halo del color del fondo: el símbolo se lee encima de la tubería
    "icon-halo-color": MAP_COLORS.base,
    "icon-halo-width": 1,
    "icon-opacity": 1,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 5. ACTIVOS SINGULARES (tanques, bombas, válvulas, captaciones): ficha neutra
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
// 6. ICONO del activo singular, en tinta oscura sobre la ficha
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
    // Ícono SDF en tinta oscura sobre la ficha clara (DESIGN.md)
    "icon-color": MAP_COLORS.base,
    "icon-opacity": 1.0,
  },
};

// ═════════════════════════════════════════════════════════════════════════════
// F24a — CARTOGRAFÍA DE LA RED
// Todas las capas salen de las MISMAS fuentes de teselas ("tuberias" y "nodos"):
// el flujo animado, los símbolos y las etiquetas no duplican fuentes ni cargan
// GeoJSON de la red (memoria acotada en redes grandes, D-F11-5).
// ═════════════════════════════════════════════════════════════════════════════

/** Tipografías del mapa (glifos propios en /map/glyphs, ver lib/maplibre/baseStyle.ts). */
export const MAP_SOURCES = {
  text: ["AtkinsonNext-Regular"],
  bold: ["AtkinsonNext-Bold"],
  // DESIGN.md: monoespaciada solo para identificadores de activos
  id: ["AtkinsonMono-Regular"],
} as const;

const linkType: Expr = ["coalesce", ["get", "type"], "pipe"];
const flow: Expr = ["to-number", ["get", "flow_lps"], 0];
const velocity: Expr = ["to-number", ["get", "velocity_ms"], 0];

/** Imagen de la válvula según tipo y consigna, con la variante rellena si está cerrada. */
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
    // TCV con consigna 0 = compuerta abierta: válvula de aislamiento (ver iconoValvula)
    "TCV", ["case", [">", ["to-number", ["get", "setpoint"], 0], 0], "valvula-tcv", "valvula-cierre"],
    "valvula-generica",
  ],
  ["case", ["==", ["get", "initial_status"], "cerrada"], "-cerrada", ""],
];

// ─────────────────────────────────────────────────────────────────────────────
// 7. TUBERÍAS CERRADAS ([STATUS] CLOSED): trazo interrumpido sobre el tubo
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
// 8. FLUJO ANIMADO: raya clara que avanza en el sentido del caudal medio de la
// última simulación. Seis familias sobre la misma fuente (sentido × velocidad),
// cada una con una capa por fase de la raya (`FASES_RAYA`). La animación solo
// alterna `line-opacity` (una constante): en MapLibre 5 cambiar
// `line-dasharray` reprocesa todas las teselas de la fuente en el worker, así
// que la raya nunca se cambia. Las capas de una familia comparten filtro y
// layout, y MapLibre las agrupa en un solo bucket: la geometría no se duplica.
// Con movimiento reducido se ocultan y se muestran flechas fijas.
// ─────────────────────────────────────────────────────────────────────────────
export const VELOCITY_CLASSES = [
  { class: 1, from: 0, to: 0.3, tag: "menos de 0,3 m/s" },
  { class: 2, from: 0.3, to: 1, tag: "0,3 a 1 m/s" },
  { class: 3, from: 1, to: Infinity, tag: "1 m/s o más" },
] as const;

/** Caudal por debajo del cual no se anima (L/s): tubo prácticamente quieto. */
export const COMPUTED_FLOW_MIN = 0.01;

export const FLOW_MIN_ZOOM = 14;

/**
 * Raya de 3 y hueco de 3 (en anchos de línea) desplazada 0..5 unidades en el
 * sentido de dibujo del tubo. Recorrer las fases hacia arriba hace avanzar la
 * raya con el dibujo (caudal positivo); hacia abajo, contra él (negativo).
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
// 9. VÁLVULAS Y BOMBAS sobre su enlace (centro del enlace, alineadas con él)
// ─────────────────────────────────────────────────────────────────────────────
/**
 * Válvula de regulación: PRV, PSV, PBV, FCV, GPV y TCV con consigna > 0. Son
 * pocas y cambian el comportamiento de la red: se ven desde la z15. Las de
 * cierre (TCV con consigna 0) y las que el modelo deja sin tipo son muchas y
 * solo aíslan: desde la z17.
 */
export const isControlValve: Expr = [
  "match", ["upcase", ["coalesce", ["get", "valve_type"], ""]],
  ["PRV", "PSV", "PBV", "FCV", "GPV"], true,
  "TCV", [">", ["to-number", ["get", "setpoint"], 0], 0],
  false,
];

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
    // El triángulo apunta de nodo_inicio a nodo_fin: el sentido en que impulsa
    "icon-image": `${ICON_PREFIX}bomba`,
    "icon-size": activeSize,
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
    "icon-ignore-placement": true,
  },
  paint: { "icon-color": MAP_COLORS.base },
};

// ─────────────────────────────────────────────────────────────────────────────
// 10. ETIQUETAS SEGÚN EL ZOOM: activos desde la z13, válvulas de regulación y
// bombas desde la z16 (las de cierre desde la z17), diámetros desde la z17 e identificadores de uniones desde la z17,5.
// Texto secundario en gris con halo del fondo; nunca por debajo de 12 px.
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
    "text-font": MAP_SOURCES.id as unknown as string[],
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
    // Rótulos de las válvulas de cierre solo cuando se ven sus iconos (z17)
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
    "text-font": MAP_SOURCES.text as unknown as string[],
    "text-size": 12,
    // Válvulas y bombas llevan icono en el centro del enlace: el rótulo se separa más para no taparlo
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
    "text-font": MAP_SOURCES.id as unknown as string[],
    "text-size": 12,
    "text-offset": [0.9, 0],
    "text-anchor": "left",
    "text-optional": true,
  },
  paint: labelPaint,
};

/** Filtro propio de una capa (las de fondo no tienen). */
export const filterOf = (spec: maplibregl.LayerSpecification): maplibregl.ExpressionSpecification | undefined =>
  "filter" in spec ? (spec.filter as maplibregl.ExpressionSpecification) : undefined;
