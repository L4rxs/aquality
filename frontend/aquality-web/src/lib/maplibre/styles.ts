// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import maplibregl from "maplibre-gl";

import { urlAbsoluta } from "@/lib/config/runtime";
import { DEMO_MODE } from "@/lib/demo";
import { PREFIJO_ICONO } from "@/lib/maplibre/iconosHidraulicos";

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
export function urlTeselas(
  martinUrl: string,
  capa: "nodos" | "tuberias",
  fuente: RedTeselas | OrganizacionTeselas | null,
): string {
  if (DEMO_MODE) return `${baseTeselas(martinUrl)}/mvt_${MVT_NAMES[capa]}/{z}/{x}/{y}`;
  const v = encodeURIComponent(fuente?.version || "0");
  if (fuente != null && "id" in fuente) {
    return `${baseTeselas(martinUrl)}/mvt_network_${MVT_NAMES[capa]}/{z}/{x}/{y}?network=${fuente.id}&v=${v}`;
  }
  const org = fuente?.organizacionId ?? 0;
  return `${baseTeselas(martinUrl)}/mvt_network_${MVT_NAMES[capa]}/{z}/{x}/{y}?org=${org}&v=${v}`;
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

/** Valor de una propiedad de capa: una expresión de MapLibre o una constante. */
export type MapExpression = maplibregl.ExpressionSpecification | string;
type Expr = maplibregl.ExpressionSpecification;
type PressureState = "alarma" | "advertencia" | "normal";

/** Presión del nodo; sin dato es null (no se inventa un valor). */
const presion: Expr = ["coalesce", ["get", "presion_prom"], ["get", "presion_actual"]];
const tienePresion: Expr = ["!=", presion, null];

/** "alarma" | "advertencia" | "normal" según los umbrales de la red. */
export function estadoPresion(u: UmbralesPresion): Expr | PressureState {
  const casos: unknown[] = ["case"];
  if (u.minima != null) casos.push(["all", tienePresion, ["<", ["to-number", presion], u.minima]], "alarma");
  if (u.maxima != null) casos.push(["all", tienePresion, [">", ["to-number", presion], u.maxima]], "advertencia");
  if (casos.length === 1) return "normal";
  casos.push("normal");
  return casos as Expr;
}

/** Estado de presión en la interfaz (mismo criterio que el mapa). */
export function estadoDePresion(valor: number | null | undefined, u: UmbralesPresion): PressureState {
  if (valor == null || !Number.isFinite(valor)) return "normal";
  if (u.minima != null && valor < u.minima) return "alarma";
  if (u.maxima != null && valor > u.maxima) return "advertencia";
  return "normal";
}

/** Elemento con símbolo propio de la unión (F24a: hidrante, sensor o medidor de `[TAGS]`); "" si no tiene. */
const elemento: Expr = ["coalesce", ["get", "element"], ""];
const esElemento: Expr = ["!=", elemento, ""];

/** Símbolo de una unión en estado normal: punto, o el de su elemento (F24a). */
const simboloNormal: Expr = [
  "match", elemento,
  "hidrante", `${PREFIJO_ICONO}hidrante`,
  "sensor", `${PREFIJO_ICONO}sensor`,
  "medidor", `${PREFIJO_ICONO}medidor`,
  "dot-sdf",
];

/** Color por estado de presión. Los elementos (hidrante, sensor…) van en el gris claro de los activos. */
export const colorPorEstado = (u: UmbralesPresion): Expr =>
  ["match", estadoPresion(u), "alarma", MAP_COLORS.alarm, "advertencia", MAP_COLORS.warning,
    ["case", esElemento, MAP_COLORS.asset, MAP_COLORS.nodeNormal]];

/** Forma por estado de presión: cuadrado (alarma), triángulo (advertencia), punto o símbolo del elemento (normal). */
export const formaPorEstado = (u: UmbralesPresion): Expr =>
  ["match", estadoPresion(u), "alarma", "square-sdf", "advertencia", "triangle-sdf", simboloNormal];

/**
 * Tamaño de un ■/▲ por zoom en cualquier capa de resultados (F24a): la misma
 * curva que los nudos de la red, para que un estado anormal se lea igual en
 * el mapa, la confianza, los hallazgos, la calibración y los cierres.
 */
export const TAMANO_ESTADO: Expr = ["interpolate", ["linear"], ["zoom"], 10, 0.3, 13, 0.42, 15, 0.6, 18, 1.0];

/** Halo del color del fondo para todo símbolo sobre el mapa (se lee sobre tuberías). */
export const HALO_SIMBOLO = { "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1.5 } as const;

/** Los anormales se dibujan encima de los normales. */
export const ordenPorEstado = (u: UmbralesPresion): Expr =>
  ["match", estadoPresion(u), "alarma", 2, "advertencia", 1, 0];

/** Tamaño del símbolo de nodo: los normales son discretos, los anormales destacan. */
export const tamanoNodo = (u: UmbralesPresion): Expr => {
  const normal: Expr = ["==", estadoPresion(u), "normal"];
  // El estado anormal manda sobre el símbolo del elemento (doble codificación ■/▲)
  // F24a: el ■/▲ crece con el zoom más despacio que antes (23 px a tamaño 1).
  // A zoom bajo los barrios con presión baja eran manchas rojas continuas; ahora
  // cada nudo se distingue (7 px en la z10, 10 en la z13) y nunca se oculta.
  return [
    "interpolate", ["linear"], ["zoom"],
    10, ["case", ["all", normal, esElemento], 0.45, normal, 0.22, 0.3],
    13, ["case", ["all", normal, esElemento], 0.6, normal, 0.3, 0.42],
    15, ["case", ["all", normal, esElemento], 0.8, normal, 0.42, 0.6],
    18, ["case", ["all", normal, esElemento], 1.05, normal, 0.6, 1.0],
  ];
};

const diametroDato: Expr = ["to-number", ["get", "diameter_mm"], 0];
const tieneDiametro: Expr = [">", diametroDato, 0];

/** Ancho (px) por diámetro a un zoom: continuo, las matrices se leen antes que la distribución. */
const anchoPorDiametro = (k: number, extra: number): Expr => [
  "case",
  tieneDiametro,
  ["+", extra, ["*", k, ["interpolate", ["linear"], diametroDato, 50, 0.6, 100, 0.9, 200, 1.4, 400, 2.2, 800, 3.2]]],
  // Sin diámetro en el modelo: trazo fino fijo (no se inventa un diámetro)
  ["+", extra, ["*", k, 0.5]],
];

/** Grosor de tubería según diámetro y zoom (F24a: continuo en lugar de tres clases). */
const grosorTuberia = (extra: number): Expr =>
  ["interpolate", ["linear"], ["zoom"], 10, anchoPorDiametro(0.8, extra * 0.5), 16, anchoPorDiametro(2.5, extra)];

/** Ancho de la raya del flujo: una fracción del tubo, nunca menor de 1 px. */
const grosorFlujo: Expr = [
  "interpolate", ["linear"], ["zoom"],
  13, ["max", 1, ["*", 0.45, anchoPorDiametro(1.6, 0)]],
  16, ["max", 1, ["*", 0.45, anchoPorDiametro(2.5, 0)]],
];

// ─────────────────────────────────────────────────────────────────────────────
// 1. TUBERÍAS: CONTORNO (zona de clic amplia y resalte de selección)
// ─────────────────────────────────────────────────────────────────────────────
export const tuberiasCasingLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-casing-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_pipes",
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
  "source-layer": "mvt_pipes",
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
export const nodosJunctionLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-junction-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  filter: ["==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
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
    // Halo del color del fondo: el símbolo se lee encima de la tubería
    "icon-halo-color": MAP_COLORS.base,
    "icon-halo-width": 1,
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
  "source-layer": "mvt_nodes",
  filter: ["!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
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
  "source-layer": "mvt_nodes",
  filter: ["!=", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": [
      "match",
      ["downcase", ["coalesce", ["get", "type"], "junction"]],
      "reservoir", `${PREFIJO_ICONO}embalse`,
      "tank", `${PREFIJO_ICONO}tanque`,
      `${PREFIJO_ICONO}union`,
    ],
    "icon-size": tamanoActivo,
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

/** Tipografías del mapa (glifos propios en /mapa/glifos, ver lib/maplibre/estiloBase.ts). */
export const FUENTES_MAPA = {
  texto: ["AtkinsonNext-Regular"],
  negrita: ["AtkinsonNext-Bold"],
  // DESIGN.md: monoespaciada solo para identificadores de activos
  id: ["AtkinsonMono-Regular"],
} as const;

const tipoEnlace: Expr = ["coalesce", ["get", "type"], "pipe"];
const caudal: Expr = ["to-number", ["get", "flow_lps"], 0];
const velocidad: Expr = ["to-number", ["get", "velocity_ms"], 0];

/** Imagen de la válvula según tipo y consigna, con la variante rellena si está cerrada. */
const imagenValvula: Expr = [
  "concat",
  PREFIJO_ICONO,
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
export const tuberiasCerradasLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-cerradas-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  filter: ["all", ["==", tipoEnlace, "pipe"], ["==", ["get", "initial_status"], "cerrada"]],
  paint: { "line-color": MAP_COLORS.base, "line-width": grosorTuberia(0.5), "line-dasharray": [1.2, 1.2] },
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
export const CLASES_VELOCIDAD = [
  { clase: 1, desde: 0, hasta: 0.3, etiqueta: "menos de 0,3 m/s" },
  { clase: 2, desde: 0.3, hasta: 1, etiqueta: "0,3 a 1 m/s" },
  { clase: 3, desde: 1, hasta: Infinity, etiqueta: "1 m/s o más" },
] as const;

/** Caudal por debajo del cual no se anima (L/s): tubo prácticamente quieto. */
export const CAUDAL_MINIMO_FLUJO = 0.01;

export const ZOOM_MINIMO_FLUJO = 14;

/**
 * Raya de 3 y hueco de 3 (en anchos de línea) desplazada 0..5 unidades en el
 * sentido de dibujo del tubo. Recorrer las fases hacia arriba hace avanzar la
 * raya con el dibujo (caudal positivo); hacia abajo, contra él (negativo).
 */
export const FASES_RAYA: number[][] = [
  [3, 3],
  [0, 1, 3, 2],
  [0, 2, 3, 1],
  [0, 3, 3, 0],
  [1, 3, 2, 0],
  [2, 3, 1, 0],
];

export type SentidoFlujo = "pos" | "neg";

export const OPACIDAD_FLUJO = 0.9;

export function idFlujo(sentido: SentidoFlujo, clase: number, fase: number): string {
  return `flujo-${sentido}-${clase}-f${fase}`;
}

export const capasFlujo: maplibregl.LayerSpecification[] = (["pos", "neg"] as const).flatMap((sentido) =>
  CLASES_VELOCIDAD.flatMap(({ clase, desde, hasta }) =>
    FASES_RAYA.map((raya, fase) => ({
      id: idFlujo(sentido, clase, fase),
      type: "line" as const,
      source: "tuberias",
      "source-layer": "mvt_pipes",
      minzoom: ZOOM_MINIMO_FLUJO,
      filter: [
        "all",
        ["!=", tipoEnlace, "valve"],
        sentido === "pos" ? [">", caudal, CAUDAL_MINIMO_FLUJO] : ["<", caudal, -CAUDAL_MINIMO_FLUJO],
        [">=", velocidad, desde],
        ...(Number.isFinite(hasta) ? [["<", velocidad, hasta] satisfies Expr] : []),
      ] as Expr,
      paint: {
        "line-color": MAP_COLORS.pipeHover,
        "line-width": grosorFlujo,
        "line-opacity": fase === 0 ? OPACIDAD_FLUJO : 0,
        "line-opacity-transition": { duration: 0, delay: 0 },
        "line-dasharray": raya,
      },
      layout: { "line-cap": "butt", "line-join": "round" },
    }))
  )
);

export const flujoFlechasLayerSpec: maplibregl.LayerSpecification = {
  id: "flujo-flechas",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: 15,
  filter: ["all", ["!=", tipoEnlace, "valve"], [">", ["abs", caudal], CAUDAL_MINIMO_FLUJO]],
  layout: {
    visibility: "none",
    "symbol-placement": "line",
    "symbol-spacing": 110,
    "icon-image": `${PREFIJO_ICONO}flecha`,
    "icon-size": ["interpolate", ["linear"], ["zoom"], 15, 0.42, 18, 0.62],
    "icon-rotate": ["case", ["<", caudal, 0], 180, 0],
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
export const esValvulaRegulacion: Expr = [
  "match", ["upcase", ["coalesce", ["get", "valve_type"], ""]],
  ["PRV", "PSV", "PBV", "FCV", "GPV"], true,
  "TCV", [">", ["to-number", ["get", "setpoint"], 0], 0],
  false,
];

export const ZOOM_VALVULAS_REGULACION = 15;
export const ZOOM_VALVULAS_CIERRE = 17;
export const ZOOM_BOMBAS = 15;

const capaValvulas = (id: string, minzoom: number, regulacion: boolean): maplibregl.LayerSpecification => ({
  id,
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom,
  filter: ["all", ["==", tipoEnlace, "valve"], regulacion ? esValvulaRegulacion : ["!", esValvulaRegulacion]],
  layout: {
    "symbol-placement": "line-center",
    "icon-image": imagenValvula,
    "icon-size": ["interpolate", ["linear"], ["zoom"], 15, 0.6, 16, 0.8, 18, 1.1],
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
    "icon-ignore-placement": true,
  },
  paint: { "icon-color": MAP_COLORS.selection, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1.5 },
});

export const valvulasRegulacionLayerSpec = capaValvulas("valvulas-regulacion", ZOOM_VALVULAS_REGULACION, true);
export const valvulasCierreLayerSpec = capaValvulas("valvulas-cierre", ZOOM_VALVULAS_CIERRE, false);
export const capasValvulas = [valvulasRegulacionLayerSpec, valvulasCierreLayerSpec];

export const bombasFichaLayerSpec: maplibregl.LayerSpecification = {
  id: "bombas-ficha-layer",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: ZOOM_BOMBAS,
  filter: ["==", tipoEnlace, "pump"],
  layout: {
    "symbol-placement": "line-center",
    "icon-image": "asset-sdf",
    "icon-size": tamanoActivo,
    "icon-rotation-alignment": "map",
    "icon-allow-overlap": true,
    "icon-ignore-placement": true,
  },
  paint: { "icon-color": MAP_COLORS.asset },
};

export const bombasIconoLayerSpec: maplibregl.LayerSpecification = {
  id: "bombas-icono-layer",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: ZOOM_BOMBAS,
  filter: ["==", tipoEnlace, "pump"],
  layout: {
    "symbol-placement": "line-center",
    // El triángulo apunta de nodo_inicio a nodo_fin: el sentido en que impulsa
    "icon-image": `${PREFIJO_ICONO}bomba`,
    "icon-size": tamanoActivo,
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
const pinturaEtiqueta = {
  "text-color": "#A8AFB7",
  "text-halo-color": MAP_COLORS.base,
  "text-halo-width": 1.5,
};

export const etiquetasActivosLayerSpec: maplibregl.LayerSpecification = {
  id: "etiquetas-activos",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  minzoom: 13,
  filter: ["in", ["downcase", ["coalesce", ["get", "type"], ""]], ["literal", ["tank", "reservoir"]]],
  layout: {
    "text-field": ["get", "id"],
    "text-font": FUENTES_MAPA.id as unknown as string[],
    "text-size": 12,
    "text-offset": [0, 1.6],
    "text-anchor": "top",
    "text-optional": true,
  },
  paint: pinturaEtiqueta,
};

export const etiquetasEnlacesLayerSpec: maplibregl.LayerSpecification = {
  id: "etiquetas-enlaces",
  type: "symbol",
  source: "tuberias",
  "source-layer": "mvt_pipes",
  minzoom: 16,
  filter: [
    "any",
    // Rótulos de las válvulas de cierre solo cuando se ven sus iconos (z17)
    ["all", ["==", tipoEnlace, "valve"], ["any", esValvulaRegulacion, [">=", ["zoom"], ZOOM_VALVULAS_CIERRE]]],
    ["==", tipoEnlace, "pump"],
    ["all", [">=", ["zoom"], 17], [">", diametroDato, 0]],
  ],
  layout: {
    "symbol-placement": "line",
    "symbol-spacing": 260,
    "text-field": [
      "case",
      ["==", tipoEnlace, "valve"], ["concat", ["coalesce", ["get", "valve_type"], "Válvula"], " · ", ["get", "id"]],
      ["==", tipoEnlace, "pump"], ["get", "id"],
      ["concat", "Ø ", ["to-string", ["round", diametroDato]], " mm"],
    ],
    "text-font": FUENTES_MAPA.texto as unknown as string[],
    "text-size": 12,
    // Válvulas y bombas llevan icono en el centro del enlace: el rótulo se separa más para no taparlo
    "text-offset": ["case", ["in", tipoEnlace, ["literal", ["valve", "pump"]]], ["literal", [0, -2]], ["literal", [0, -1.1]]],
    "text-keep-upright": true,
    "text-optional": true,
  },
  paint: pinturaEtiqueta,
};

export const etiquetasUnionesLayerSpec: maplibregl.LayerSpecification = {
  id: "etiquetas-uniones",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodes",
  minzoom: 17.5,
  filter: ["==", ["downcase", ["coalesce", ["get", "type"], "junction"]], "junction"],
  layout: {
    "text-field": ["get", "id"],
    "text-font": FUENTES_MAPA.id as unknown as string[],
    "text-size": 12,
    "text-offset": [0.9, 0],
    "text-anchor": "left",
    "text-optional": true,
  },
  paint: pinturaEtiqueta,
};

/** Filtro propio de una capa (las de fondo no tienen). */
export const filtroDe = (spec: maplibregl.LayerSpecification): maplibregl.ExpressionSpecification | undefined =>
  "filter" in spec ? (spec.filter as maplibregl.ExpressionSpecification) : undefined;
