// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import maplibregl from "maplibre-gl";

import { urlAbsoluta } from "@/lib/config/runtime";
import { DEMO_MODE } from "@/lib/demo";

// ─────────────────────────────────────────────────────────────────────────────
// FUENTES DE DATOS (MVT)
// La base de Martin llega en tiempo de ejecución desde /config.json (F1).
// En modo demo las teselas las genera el navegador (ver lib/demo/tileProtocol.ts).
// ─────────────────────────────────────────────────────────────────────────────

const baseTeselas = (martinUrl: string) => (DEMO_MODE ? "demo:/" : urlAbsoluta(martinUrl));

// Teselas de la red: se piden hasta la z14 y por encima se sobre-amplía la z14
// (con extent 4096, una tesela z14 tiene ~0,6 m de resolución: sobra para una
// red de acueducto). Antes se pedían también la z15 y la z16: cada acercamiento
// o vuelo entre z14 y z16 volvía a pedir toda la pantalla, cada tesela con su
// forward_auth en Caddy. Ahora acercarse por encima de z14 no pide nada.
const LIMITES_TESELAS = { maxzoom: 14 } as const;

/** Red cuyas teselas se piden: su id y la versión de su modelo importado. */
export type RedTeselas = { id: number; version?: string | null };
/** Sin red elegida (F13): todas las redes de la organización del usuario. */
export type OrganizacionTeselas = { organizacionId: number | null; version?: string | null };

/**
 * URL de las teselas de una capa (paso 0A de F27).
 *
 * Con una red elegida se piden SOLO sus teselas (funciones `mvt_red_*` de
 * Martin) con `?red=<id>&v=<versión>`: Martin guarda en su caché cada URL por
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
export function urlTeselas(
  martinUrl: string,
  capa: "nodos" | "tuberias",
  fuente: RedTeselas | OrganizacionTeselas | null,
): string {
  if (DEMO_MODE) return `${baseTeselas(martinUrl)}/mvt_${capa}/{z}/{x}/{y}`;
  const v = encodeURIComponent(fuente?.version || "0");
  if (fuente != null && "id" in fuente) {
    return `${baseTeselas(martinUrl)}/mvt_red_${capa}/{z}/{x}/{y}?red=${fuente.id}&v=${v}`;
  }
  const org = fuente?.organizacionId ?? 0;
  return `${baseTeselas(martinUrl)}/mvt_red_${capa}/{z}/{x}/{y}?org=${org}&v=${v}`;
}

type FuenteTeselas = RedTeselas | OrganizacionTeselas | null;

export const nodosSourceSpec = (martinUrl: string, red: FuenteTeselas = null) => ({
  type: "vector" as const,
  tiles: [urlTeselas(martinUrl, "nodos", red)],
  ...LIMITES_TESELAS,
});

export const tuberiasSourceSpec = (martinUrl: string, red: FuenteTeselas = null) => ({
  type: "vector" as const,
  tiles: [urlTeselas(martinUrl, "tuberias", red)],
  ...LIMITES_TESELAS,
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
// Validación de campo (F6): |medido − simulado| que se marca ▲ y ■. Llegan de
// auditoria_reglas (VALIDACION_DELTA_ADVERTENCIA / _ALARMA) con
// GET /red/umbrales-presion (hook useUmbralesValidacion); antes eran 2 y 5 mca
// fijos aquí. Sin valor de la regla no se marca nada.
export type UmbralesValidacion = { advertencia: number | null; alarma: number | null };

/** Semáforo de una diferencia medido − simulado (en valor absoluto). */
export function semaforoDelta(abs: number | null, u: UmbralesValidacion): "alarma" | "advertencia" | null {
  if (abs == null) return null;
  if (u.alarma != null && abs > u.alarma) return "alarma";
  if (u.advertencia != null && abs > u.advertencia) return "advertencia";
  return null;
}

// Umbrales de presión en nodos (F5): llegan de auditoria_reglas por la API
// (GET /red/umbrales-presion, hook useUmbralesPresion): bajo la mínima del
// Art. 61 es alarma (■), sobre la máxima estática del Art. 62 advertencia (▲).
// Sin regla (null) no se marca nada. Aquí no hay ningún valor de presión fijo.
export type UmbralesPresion = { minima: number | null; maxima: number | null };
export const SIN_UMBRALES: UmbralesPresion = { minima: null, maxima: null };

// Las expresiones de MapLibre se componen como arreglos anidados; se tipan como `any`
// en los fragmentos reutilizables y se validan al asignarlas a cada capa.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Expr = any;

/** Presión del nodo; sin dato es null (no se inventa un valor). */
const presion: Expr = ["coalesce", ["get", "presion_prom"], ["get", "presion_actual"]];
const tienePresion: Expr = ["!=", presion, null];

/** "alarma" | "advertencia" | "normal" según los umbrales de la red. */
export function estadoPresion(u: UmbralesPresion): Expr {
  const casos: Expr[] = ["case"];
  if (u.minima != null) casos.push(["all", tienePresion, ["<", ["to-number", presion], u.minima]], "alarma");
  if (u.maxima != null) casos.push(["all", tienePresion, [">", ["to-number", presion], u.maxima]], "advertencia");
  if (casos.length === 1) return "normal";
  casos.push("normal");
  return casos;
}

/** Estado de presión en la interfaz (mismo criterio que el mapa). */
export function estadoDePresion(valor: number | null | undefined, u: UmbralesPresion): "alarma" | "advertencia" | "normal" {
  if (valor == null || !Number.isFinite(valor)) return "normal";
  if (u.minima != null && valor < u.minima) return "alarma";
  if (u.maxima != null && valor > u.maxima) return "advertencia";
  return "normal";
}

/** Color por estado de presión. */
export const colorPorEstado = (u: UmbralesPresion): Expr =>
  ["match", estadoPresion(u), "alarma", MAP_COLORS.alarm, "advertencia", MAP_COLORS.warning, MAP_COLORS.nodeNormal];

/** Forma por estado de presión: cuadrado (alarma), triángulo (advertencia), punto (normal). */
export const formaPorEstado = (u: UmbralesPresion): Expr =>
  ["match", estadoPresion(u), "alarma", "square-sdf", "advertencia", "triangle-sdf", "dot-sdf"];

/** Los anormales se dibujan encima de los normales. */
export const ordenPorEstado = (u: UmbralesPresion): Expr =>
  ["match", estadoPresion(u), "alarma", 2, "advertencia", 1, 0];

/** Tamaño del símbolo de nodo: los normales son discretos, los anormales destacan. */
export const tamanoNodo = (u: UmbralesPresion): Expr => {
  const normal: Expr = ["==", estadoPresion(u), "normal"];
  return [
    "interpolate", ["linear"], ["zoom"],
    10, ["case", normal, 0.22, 0.5],
    14, ["case", normal, 0.36, 0.78],
    18, ["case", normal, 0.6, 1.15],
  ];
};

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
    // Hasta que llegan los umbrales de la red (useAnomaliesLayer) nada se marca
    "icon-image": formaPorEstado(SIN_UMBRALES),
    "icon-size": tamanoNodo(SIN_UMBRALES),
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
    // Los anormales se dibujan encima de los normales
    "symbol-sort-key": ordenPorEstado(SIN_UMBRALES),
  },
  paint: {
    "icon-color": colorPorEstado(SIN_UMBRALES),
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
