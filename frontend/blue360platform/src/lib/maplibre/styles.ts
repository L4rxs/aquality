import maplibregl from "maplibre-gl";

import { urlAbsoluta } from "@/lib/config/runtime";
import { DEMO_MODE } from "@/lib/demo";

// ─────────────────────────────────────────────────────────────────────────────
// FUENTES DE DATOS (MVT)
// La base de Martin llega en tiempo de ejecución desde /config.json (F1).
// En modo demo las teselas las genera el navegador (ver lib/demo/tileProtocol.ts).
// ─────────────────────────────────────────────────────────────────────────────

const baseTeselas = (martinUrl: string) => (DEMO_MODE ? "demo:/" : urlAbsoluta(martinUrl));

export const nodosSourceSpec = (martinUrl: string) => ({
  type: "vector" as const,
  tiles: [`${baseTeselas(martinUrl)}/mvt_nodos/{z}/{x}/{y}`],
});

export const tuberiasSourceSpec = (martinUrl: string) => ({
  type: "vector" as const,
  tiles: [`${baseTeselas(martinUrl)}/mvt_tuberias/{z}/{x}/{y}`],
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
export const CONFIANZA_ESTILO = {
  0: { fill: "rgba(0,0,0,0)", stroke: "#646C75", radio: 4.5, etiqueta: "N0 · Topología" },
  1: { fill: "#7A828B", stroke: "#7A828B", radio: 4, etiqueta: "N1 · Simulado" },
  2: { fill: "#C6CBD1", stroke: "#C6CBD1", radio: 5, etiqueta: "N2 · Calibrado (facturación)" },
  3: { fill: "#E8EAEC", stroke: "#E8EAEC", radio: 6, etiqueta: "N3 · Validado en campo" },
} as const;
export const CONFIANZA_DELTA_ADVERTENCIA_MCA = 2;
export const CONFIANZA_DELTA_ALARMA_MCA = 5;

// Umbrales de presión en nodos (mca): bajo 10 es alarma, de 10 a 20 advertencia.
export const PRESION_ALARMA_MCA = 10;
export const PRESION_ADVERTENCIA_MCA = 20;

/** Presión del nodo. Sin dato se trata como normal para no pintar alarmas falsas. */
// Las expresiones de MapLibre se componen como arreglos anidados; se tipan como `any`
// en los fragmentos reutilizables y se validan al asignarlas a cada capa.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Expr = any;

const presion: Expr = ["coalesce", ["get", "presion_prom"], ["get", "presion_actual"], 25.0];

/** true cuando la presión del nodo está en rango normal. */
const esNormal: Expr = [">=", presion, PRESION_ADVERTENCIA_MCA];

/** Color por estado de presión. */
export const colorPorEstado: Expr = [
  "step", presion,
  MAP_COLORS.alarm,
  PRESION_ALARMA_MCA, MAP_COLORS.warning,
  PRESION_ADVERTENCIA_MCA, MAP_COLORS.nodeNormal,
];

/** Forma por estado de presión: cuadrado (alarma), triángulo (advertencia), punto (normal). */
export const formaPorEstado: Expr = [
  "step", presion,
  "square-sdf",
  PRESION_ALARMA_MCA, "triangle-sdf",
  PRESION_ADVERTENCIA_MCA, "dot-sdf",
];

/** Tamaño del símbolo de nodo: los normales son discretos, los anormales destacan. */
const tamanoNodo: Expr = [
  "interpolate", ["linear"], ["zoom"],
  10, ["case", esNormal, 0.22, 0.5],
  14, ["case", esNormal, 0.36, 0.78],
  18, ["case", esNormal, 0.6, 1.15],
];

const diametro: Expr = ["coalesce", ["to-number", ["get", "diametro_mm"]], 100];

/** Grosor de tubería según diámetro: las matrices se leen antes que la distribución. */
const grosorTuberia = (extra: number): Expr =>
  [
    "interpolate", ["linear"], ["zoom"],
    10, ["+", extra * 0.5, ["case", [">=", diametro, 250], 2.2, [">=", diametro, 150], 1.4, 0.8]],
    16, ["+", extra, ["case", [">=", diametro, 250], 6.5, [">=", diametro, 150], 4.2, 2.6]],
  ];

// ─────────────────────────────────────────────────────────────────────────────
// 1. TUBERÍAS: CONTORNO (zona de clic amplia y resalte de selección)
// ─────────────────────────────────────────────────────────────────────────────
export const tuberiasCasingLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-casing-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_tuberias",
  paint: {
    "line-width": grosorTuberia(6),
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
export const tuberiasCoreLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-core-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_tuberias",
  paint: {
    "line-width": grosorTuberia(0),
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
export const nodosHaloLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-halo-layer",
  type: "circle",
  source: "nodos",
  "source-layer": "mvt_nodos",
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
export const nodosJunctionLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-junction-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodos",
  filter: ["==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": formaPorEstado,
    "icon-size": tamanoNodo,
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
    // Los anormales se dibujan encima de los normales
    "symbol-sort-key": ["step", presion, 2, PRESION_ALARMA_MCA, 1, PRESION_ADVERTENCIA_MCA, 0],
  },
  paint: {
    "icon-color": colorPorEstado,
    "icon-opacity": 1,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 5. ACTIVOS SINGULARES (tanques, bombas, válvulas, captaciones): ficha neutra
// ─────────────────────────────────────────────────────────────────────────────
const tamanoActivo: Expr = [
  "interpolate", ["linear"], ["zoom"],
  10, 0.7,
  14, 1.1,
  18, 1.6,
];

export const nodosSymbolLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-symbol-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodos",
  filter: ["!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": "asset-sdf",
    "icon-size": tamanoActivo,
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
export const nodosIconLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-icon-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodos",
  filter: ["!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": [
      "match",
      ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]],
      "reservoir", "icon-reservoir",
      "tank", "icon-tank",
      "pump", "icon-pump",
      "valve", "icon-valve",
      "icon-junction",
    ],
    "icon-size": tamanoActivo,
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
  },
  paint: {
    "icon-opacity": 1.0,
  },
};
