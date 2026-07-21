// Definición de estilos para capas MVT de MapLibre (R14)
// Colores alineados con la paleta SCADA del proyecto (R10)
// Martin MVT sirve tiles desde VITE_MARTIN_URL (R8)

import type { LayerSpecification, SourceSpecification } from 'maplibre-gl';

const MARTIN_URL = import.meta.env.VITE_MARTIN_URL || '/tiles';

// ── Fuentes MVT de Martin ───────────────────────────────────────────────

export const NODOS_SOURCE: SourceSpecification = {
  type: 'vector',
  tiles: [`${MARTIN_URL}/nodos/{z}/{x}/{y}.pbf`],
  maxzoom: 16,
};

export const TUBERIAS_SOURCE: SourceSpecification = {
  type: 'vector',
  tiles: [`${MARTIN_URL}/tuberias/{z}/{x}/{y}.pbf`],
  maxzoom: 16,
};

// ── Capa de tuberías (renderiza debajo de los nodos) ────────────────────

export const TUBERIAS_LAYER: LayerSpecification = {
  id: 'tuberias-layer',
  type: 'line',
  source: 'tuberias',
  'source-layer': 'tuberias',
  paint: {
    // Ancho variable por diámetro de la tubería (data-driven)
    'line-width': [
      'interpolate',
      ['linear'],
      ['coalesce', ['get', 'diametro_mm'], 100],
      50, 1.5,
      150, 2.5,
      300, 4,
      500, 6,
    ],
    // Color azul claro SCADA para tuberías
    'line-color': '#4fc3f7',
    'line-opacity': 0.7,
  },
  layout: {
    'line-cap': 'round',
    'line-join': 'round',
  },
};

// Capa de highlight para tuberías en hover
export const TUBERIAS_HIGHLIGHT_LAYER: LayerSpecification = {
  id: 'tuberias-highlight',
  type: 'line',
  source: 'tuberias',
  'source-layer': 'tuberias',
  filter: ['==', ['get', 'id'], ''],
  paint: {
    'line-width': 5,
    'line-color': '#ffffff',
    'line-opacity': 0.9,
  },
};

// ── Capa de nodos ───────────────────────────────────────────────────────

export const NODOS_LAYER: LayerSpecification = {
  id: 'nodos-layer',
  type: 'circle',
  source: 'nodos',
  'source-layer': 'nodos',
  paint: {
    // Radio variable por zoom para mejor visibilidad a diferentes escalas
    'circle-radius': [
      'interpolate',
      ['linear'],
      ['zoom'],
      8, 3,
      12, 5,
      16, 8,
    ],
    // Color según tipo de nodo (data-driven styling)
    'circle-color': [
      'match',
      ['get', 'tipo'],
      'junction', '#2196f3',   // Azul — uniones
      'reservoir', '#00bcd4',  // Cian — reservorios
      'tank', '#4caf50',       // Verde — tanques
      '#9e9e9e',               // Gris — tipo desconocido
    ],
    'circle-stroke-width': 1.5,
    'circle-stroke-color': '#0a1628',
    'circle-opacity': 0.9,
  },
};

// Capa de highlight para el nodo seleccionado (anillo blanco)
export const NODOS_HIGHLIGHT_LAYER: LayerSpecification = {
  id: 'nodos-highlight',
  type: 'circle',
  source: 'nodos',
  'source-layer': 'nodos',
  filter: ['==', ['get', 'id'], ''],
  paint: {
    'circle-radius': [
      'interpolate',
      ['linear'],
      ['zoom'],
      8, 6,
      12, 9,
      16, 14,
    ],
    'circle-color': 'transparent',
    'circle-stroke-width': 3,
    'circle-stroke-color': '#ffffff',
  },
};

// ── Constantes de referencia para IDs ───────────────────────────────────

export const SOURCE_IDS = {
  nodos: 'nodos',
  tuberias: 'tuberias',
} as const;

export const LAYER_IDS = {
  tuberias: 'tuberias-layer',
  tuberiasHighlight: 'tuberias-highlight',
  nodos: 'nodos-layer',
  nodosHighlight: 'nodos-highlight',
} as const;
