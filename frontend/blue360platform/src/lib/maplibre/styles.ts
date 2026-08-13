import maplibregl from "maplibre-gl";

const MARTIN_URL = process.env.NEXT_PUBLIC_MARTIN_URL || "http://localhost:3001";

// ─────────────────────────────────────────────────────────────────────────────
// FUENTES DE DATOS (MVT)
// ─────────────────────────────────────────────────────────────────────────────

export const nodosSourceSpec = {
  type: "vector" as const,
  tiles: [`${MARTIN_URL}/mvt_nodos/{z}/{x}/{y}`],
};

export const tuberiasSourceSpec = {
  type: "vector" as const,
  tiles: [`${MARTIN_URL}/mvt_tuberias/{z}/{x}/{y}`],
};

// ─────────────────────────────────────────────────────────────────────────────
// COLORES FUNCIONALES (SEMÁFORO) Y HALOS
// ─────────────────────────────────────────────────────────────────────────────

// Color dinámico basado en estado de presión (Aplicable a los NODOS)
const colorPorEstado = [
  "step",
  ["coalesce", ["get", "presion_prom"], ["get", "presion_actual"], 25.0],
  "#EF4444", // Rojo (alarma) < 10
  10, "#F59E0B", // Ámbar (advertencia) 10-20
  20, "#10B981"  // Verde (normal) > 20
] as maplibregl.DataDrivenPropertyValueSpecification<string>;

// Color estático para tuberías (Azul brillante que contrasta con el negro)
// eslint-disable-next-line @typescript-eslint/no-unused-vars
const colorTuberia = "#06B6D4";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
const isJunction = ["==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"];

// ─────────────────────────────────────────────────────────────────────────────
// 1. TUBERÍAS CASING (Borde Exterior / Highlight)
// ─────────────────────────────────────────────────────────────────────────────
export const tuberiasCasingLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-casing-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_tuberias",
  paint: {
    "line-width": [
      "interpolate", ["linear"], ["zoom"],
      10, 6,
      16, 14
    ],
    "line-color": [
      "case",
      ["boolean", ["feature-state", "selected"], false], "#06B6D4",
      ["boolean", ["feature-state", "hover"], false], "#9CA3AF",
      "#E5E7EB" // Gris muy claro / Blanco
    ],
    "line-opacity": 1.0,
  },
  layout: {
    "line-join": "round",
    "line-cap": "round",
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 2. TUBERÍAS CORE (Color Principal)
// ─────────────────────────────────────────────────────────────────────────────
export const tuberiasCoreLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-core-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_tuberias",
  paint: {
    "line-width": [
      "interpolate", ["linear"], ["zoom"],
      10, 4,
      16, 10
    ],
    "line-color": "#2563EB", // Azul vibrante
    "line-opacity": 1.0,
  },
  layout: {
    "line-join": "round",
    "line-cap": "round",
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 2.5 TUBERÍAS INNER (Brillo interior claro)
// ─────────────────────────────────────────────────────────────────────────────
export const tuberiasInnerLayerSpec: maplibregl.LayerSpecification = {
  id: "tuberias-inner-layer",
  type: "line",
  source: "tuberias",
  "source-layer": "mvt_tuberias",
  paint: {
    "line-width": [
      "interpolate", ["linear"], ["zoom"],
      10, 1.5,
      16, 4
    ],
    "line-color": "#93C5FD", // Azul claro / resplandor
    "line-opacity": 0.9,
  },
  layout: {
    "line-join": "round",
    "line-cap": "round",
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 3. NODOS HALO (Resplandor interactivo de selección/hover)
// ─────────────────────────────────────────────────────────────────────────────
export const nodosHaloLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-halo-layer",
  type: "circle",
  source: "nodos",
  "source-layer": "mvt_nodos",
  paint: {
    "circle-radius": [
      "interpolate", ["linear"], ["zoom"],
      10, 16,
      14, 24,
      18, 36
    ],
    "circle-color": [
      "case",
      ["boolean", ["feature-state", "selected"], false], "#06B6D4",
      ["boolean", ["feature-state", "hover"], false], "#9CA3AF",
      "transparent"
    ],
    "circle-opacity": [
      "case",
      ["boolean", ["feature-state", "selected"], false], 0.4,
      ["boolean", ["feature-state", "hover"], false], 0.2,
      0
    ],
    "circle-blur": 1,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 4. NODOS JUNCTION (Rombos Pequeños)
// ─────────────────────────────────────────────────────────────────────────────
export const nodosJunctionLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-junction-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodos",
  filter: ["==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": "hexagon-sdf",
    "icon-size": [
      "interpolate", ["linear"], ["zoom"],
      10, 0.6,
      14, 1.0,
      18, 1.6
    ],
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
  },
  paint: {
    "icon-color": colorPorEstado,
    "icon-opacity": 0.9,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 4.5 NODOS SYMBOL (Rombos Grandes: Tanques, Bombas, etc)
// ─────────────────────────────────────────────────────────────────────────────
export const nodosSymbolLayerSpec: maplibregl.LayerSpecification = {
  id: "nodos-symbol-layer",
  type: "symbol",
  source: "nodos",
  "source-layer": "mvt_nodos",
  filter: ["!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"],
  layout: {
    "icon-image": "hexagon-sdf",
    "icon-size": [
      "interpolate", ["linear"], ["zoom"],
      10, 1.0,
      14, 1.6,
      18, 2.5
    ],
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
  },
  paint: {
    "icon-color": colorPorEstado,
    "icon-opacity": 0.9,
  },
};

// ─────────────────────────────────────────────────────────────────────────────
// 5. NODOS ICON (Ícono interior blanco sobre el hexágono)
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
      "icon-junction"
    ],
    "icon-size": [
      "interpolate", ["linear"], ["zoom"],
      10, 1.0,
      14, 1.6,
      18, 2.5
    ],
    "icon-allow-overlap": true,
    "icon-ignore-placement": false,
  },
  paint: {
    "icon-opacity": 1.0,
  },
};
