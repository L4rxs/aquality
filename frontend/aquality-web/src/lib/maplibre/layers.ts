// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Orden y ciclo de vida de las capas del mapa (paso 0 de F9).
 *
 * Problema que resuelve (verificación de F6 + F12 en el PC del usuario): las
 * capas aparecían de forma intermitente, la red tapaba los nodos ajustados de
 * `/calibracion` y se acumulaban peticiones fallidas. Las causas eran:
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

export type GrupoCapa = "red" | "resultados" | "simbolos" | "herramientas";

/** Techo de cada grupo: las capas del grupo se insertan justo debajo. */
export const RANURAS: Record<GrupoCapa, string> = {
  red: "aq-ranura-red",
  resultados: "aq-ranura-resultados",
  simbolos: "aq-ranura-simbolos",
  herramientas: "aq-ranura-herramientas",
};

/** De abajo hacia arriba. */
const ORDEN_RANURAS: GrupoCapa[] = ["red", "resultados", "simbolos", "herramientas"];

/** Se dispara cuando las ranuras y las formas ■/▲ existen en el estilo actual. */
export const EVENTO_CAPAS_LISTAS = "aq:capas-listas";
/** Se dispara cuando las capas de la red (tuberías y nodos) se agregaron. */
export const EVENTO_RED_LISTA = "aq:red-lista";

const TAM_ICONO = 64;

type Dibujo = (ctx: CanvasRenderingContext2D) => void;

// Formas base, en blanco para colorearlas desde el estilo (SDF). El estado se
// codifica con forma además de color: punto = normal, triángulo = advertencia,
// cuadrado = alarma, ficha = activo singular.
const FORMAS: Record<string, Dibujo> = {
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
export function registrarFormas(map: maplibregl.Map): void {
  for (const [id, dibujar] of Object.entries(FORMAS)) {
    if (map.hasImage(id)) continue;
    const lienzo = document.createElement("canvas");
    lienzo.width = TAM_ICONO;
    lienzo.height = TAM_ICONO;
    const ctx = lienzo.getContext("2d");
    if (!ctx) continue;
    ctx.fillStyle = "#FFFFFF";
    dibujar(ctx);
    const datos = ctx.getImageData(0, 0, TAM_ICONO, TAM_ICONO);
    map.addImage(id, { width: TAM_ICONO, height: TAM_ICONO, data: new Uint8Array(datos.data.buffer) }, {
      pixelRatio: 2,
      sdf: true,
    });
  }
}

/** Trama diagonal de alarma para rellenar zonas (F24a): deja ver la red debajo. */
export function registrarTramas(map: maplibregl.Map): void {
  if (map.hasImage("aq-trama-alarma")) return;
  const t = 16;
  const lienzo = document.createElement("canvas");
  lienzo.width = t;
  lienzo.height = t;
  const ctx = lienzo.getContext("2d");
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
  const datos = ctx.getImageData(0, 0, t, t);
  map.addImage("aq-trama-alarma", { width: t, height: t, data: new Uint8Array(datos.data.buffer) }, { pixelRatio: 2 });
}

/** Prefijo de los íconos numerados (`aq-num-7`): el número del punto del plan. */
export const PREFIJO_NUMERO = "aq-num-";
const TAM_NUMERO = 52;

function dibujarNumero(n: number): { width: number; height: number; data: Uint8Array } | null {
  const lienzo = document.createElement("canvas");
  lienzo.width = TAM_NUMERO;
  lienzo.height = TAM_NUMERO;
  const ctx = lienzo.getContext("2d");
  if (!ctx) return null;
  const r = TAM_NUMERO / 2;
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
  const datos = ctx.getImageData(0, 0, TAM_NUMERO, TAM_NUMERO);
  return { width: TAM_NUMERO, height: TAM_NUMERO, data: new Uint8Array(datos.data.buffer) };
}

/**
 * Íconos numerados bajo demanda: una capa que pide `aq-num-N` recibe su ficha
 * en el mismo instante (`styleimagemissing` admite `addImage` síncrono). No
 * dependen de las fuentes tipográficas del mapa base (el satélite no tiene, y
 * una instalación sin Internet tampoco). Se registra una vez por mapa.
 */
export function registrarNumerosBajoDemanda(map: maplibregl.Map): void {
  map.on("styleimagemissing", (e: { id: string }) => {
    if (!e.id.startsWith(PREFIJO_NUMERO) || map.hasImage(e.id)) return;
    const n = Number(e.id.slice(PREFIJO_NUMERO.length));
    if (!Number.isInteger(n) || n < 1 || n > 999) return;
    const img = dibujarNumero(n);
    if (img) map.addImage(e.id, img, { pixelRatio: 2 });
  });
}

/** ¿El estilo actual ya tiene sus ranuras? (Es la condición para agregar capas.) */
export function capasListas(map: maplibregl.Map): boolean {
  try {
    return Boolean(map.style) && Boolean(map.getLayer(RANURAS.herramientas));
  } catch {
    // El estilo se está reemplazando: todavía no.
    return false;
  }
}

/**
 * Prepara un estilo recién cargado (inicial o tras cambiar el mapa base):
 * formas ■/▲ y ranuras, y avisa a las capas de cada pantalla.
 */
export function prepararEstilo(map: maplibregl.Map): void {
  registrarFormas(map);
  registrarTramas(map);
  for (const grupo of ORDEN_RANURAS) {
    const id = RANURAS[grupo];
    if (!map.getLayer(id)) {
      map.addLayer({ id, type: "background", layout: { visibility: "none" }, paint: {} });
    }
  }
  map.fire(EVENTO_CAPAS_LISTAS);
}

/** Agrega una capa en su grupo (debajo de la ranura del grupo). No la duplica. */
export function agregarCapa(map: maplibregl.Map, spec: maplibregl.LayerSpecification, grupo: GrupoCapa): void {
  if (map.getLayer(spec.id)) return;
  map.addLayer(spec, RANURAS[grupo]);
}

export type CapaEnGrupo = { spec: maplibregl.LayerSpecification; grupo: GrupoCapa };

type OpcionesCapa = {
  /** Id de la fuente GeoJSON propia de la pantalla. */
  fuente: string;
  /** Datos; `null` retira la fuente y sus capas. */
  datos: GeoJSON.FeatureCollection | null;
  /**
   * Capas sobre la fuente. Deben venir memorizadas (`useMemo`): si cambian, se
   * recrean; si solo cambian los datos, se actualiza la fuente.
   */
  capas: CapaEnGrupo[];
};

function retirar(map: maplibregl.Map, fuente: string, ids: string[]): void {
  if (!map.style) return;
  try {
    for (const id of ids) if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(fuente)) map.removeSource(fuente);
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
export function useCapaGeoJSON(map: maplibregl.Map | null, { fuente, datos, capas }: OpcionesCapa): void {
  const capasCreadas = useRef<CapaEnGrupo[] | null>(null);

  useEffect(() => {
    if (!map) return;
    const ids = capas.map((c) => c.spec.id);
    if (!datos) {
      retirar(map, fuente, ids);
      capasCreadas.current = null;
      return;
    }
    const aplicar = () => {
      if (!capasListas(map)) return;
      const src = map.getSource(fuente) as maplibregl.GeoJSONSource | undefined;
      if (src) src.setData(datos);
      else map.addSource(fuente, { type: "geojson", data: datos });
      if (capasCreadas.current !== capas) {
        // Especificación nueva (p. ej. llegaron los umbrales): se recrean.
        for (const c of capasCreadas.current ?? []) if (map.getLayer(c.spec.id)) map.removeLayer(c.spec.id);
        capasCreadas.current = capas;
      }
      for (const c of capas) agregarCapa(map, c.spec, c.grupo);
    };
    const trasNuevoEstilo = () => {
      // El estilo nuevo no trae la fuente ni las capas: se crean de nuevo.
      capasCreadas.current = null;
      aplicar();
    };
    aplicar();
    map.on(EVENTO_CAPAS_LISTAS, trasNuevoEstilo);
    return () => {
      map.off(EVENTO_CAPAS_LISTAS, trasNuevoEstilo);
    };
  }, [map, fuente, datos, capas]);

  // Al salir de la pantalla (o al cambiar de fuente) se retiran sus capas.
  useEffect(() => {
    if (!map) return;
    return () => {
      retirar(map, fuente, (capasCreadas.current ?? []).map((c) => c.spec.id));
      capasCreadas.current = null;
    };
  }, [map, fuente]);
}

type OpcionesCapaTeselas = {
  /** Id de la fuente vectorial propia de la pantalla. */
  fuente: string;
  /** Plantilla de URL de las teselas; `null` retira la fuente y sus capas. */
  url: string | null;
  /** Capas sobre la fuente (memorizadas, como en `useCapaGeoJSON`). */
  capas: CapaEnGrupo[];
};

/**
 * Fuente de teselas vectoriales propia de una pantalla, con sus capas (F24b).
 * Mismo ciclo que `useCapaGeoJSON`: se agrega cuando el estilo tiene ranuras,
 * vuelve tras cambiar el mapa base, cambiar la URL solo llama a `setTiles` y se
 * retira al salir de la pantalla. El navegador guarda solo las teselas que se ven.
 */
export function useCapaTeselas(map: maplibregl.Map | null, { fuente, url, capas }: OpcionesCapaTeselas): void {
  const capasCreadas = useRef<CapaEnGrupo[] | null>(null);

  useEffect(() => {
    if (!map) return;
    const ids = capas.map((c) => c.spec.id);
    if (!url) {
      retirar(map, fuente, ids);
      capasCreadas.current = null;
      return;
    }
    const aplicar = () => {
      if (!capasListas(map)) return;
      const src = map.getSource(fuente) as maplibregl.VectorTileSource | undefined;
      if (src) {
        if (src.tiles?.[0] !== url) src.setTiles([url]);
      } else map.addSource(fuente, { type: "vector", tiles: [url], minzoom: 0, maxzoom: 14 });
      if (capasCreadas.current !== capas) {
        for (const c of capasCreadas.current ?? []) if (map.getLayer(c.spec.id)) map.removeLayer(c.spec.id);
        capasCreadas.current = capas;
      }
      for (const c of capas) agregarCapa(map, c.spec, c.grupo);
    };
    const trasNuevoEstilo = () => {
      capasCreadas.current = null;
      aplicar();
    };
    aplicar();
    map.on(EVENTO_CAPAS_LISTAS, trasNuevoEstilo);
    return () => {
      map.off(EVENTO_CAPAS_LISTAS, trasNuevoEstilo);
    };
  }, [map, fuente, url, capas]);

  useEffect(() => {
    if (!map) return;
    return () => {
      retirar(map, fuente, (capasCreadas.current ?? []).map((c) => c.spec.id));
      capasCreadas.current = null;
    };
  }, [map, fuente]);
}

/**
 * Encuadra el mapa a un conjunto de puntos [lon, lat]. Con un solo punto se
 * centra en él. No hace nada sin puntos.
 */
export function encuadrar(
  map: maplibregl.Map,
  puntos: Array<[number, number]>,
  opciones: { padding?: maplibregl.PaddingOptions | number; maxZoom?: number; duration?: number } = {}
): void {
  if (puntos.length === 0) return;
  let [minx, miny, maxx, maxy] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of puntos) {
    minx = Math.min(minx, x);
    miny = Math.min(miny, y);
    maxx = Math.max(maxx, x);
    maxy = Math.max(maxy, y);
  }
  const { padding = 80, maxZoom = 16, duration = 800 } = opciones;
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
export const ESPERA_MARGENES_MS = 350;

/** `encuadrar` cuando los paneles ya cedieron su ancho; devuelve la cancelación. */
export function encuadrarTrasMargenes(
  map: maplibregl.Map,
  puntos: Array<[number, number]>,
  opciones: Parameters<typeof encuadrar>[2] = {}
): () => void {
  const t = setTimeout(() => encuadrar(map, puntos, opciones), ESPERA_MARGENES_MS);
  return () => clearTimeout(t);
}

/** Todos los vértices [lon, lat] de una geometría GeoJSON. */
export function verticesDe(geom: GeoJSON.Geometry | null | undefined): Array<[number, number]> {
  if (!geom) return [];
  if (geom.type === "GeometryCollection") return geom.geometries.flatMap(verticesDe);
  const out: Array<[number, number]> = [];
  const recorrer = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === "number") out.push([c[0] as number, c[1] as number]);
    else if (Array.isArray(c)) c.forEach(recorrer);
  };
  recorrer(geom.coordinates);
  return out;
}
