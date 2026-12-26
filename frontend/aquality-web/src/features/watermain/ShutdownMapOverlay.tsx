// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useState } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { loadExecutionConfig } from "@/lib/config/runtime";
import { MAP_SOURCES, SYMBOL_HALO, MAP_COLORS, STATUS_SIZE, tilesUrl } from "@/lib/maplibre/styles";
import { frameWhenMarginsSettle, useGeoJSONLayer, useTilesLayer, verticesOf, type GroupedLayer } from "@/lib/maplibre/layers";
import { ICON_PREFIX } from "@/lib/maplibre/hydraulicIcons";
import { useSectorsLayer } from "@/features/map/hooks/useSectorsLayer";
import type { PipeCollection, ShutdownResult } from "@/hooks/useShutdownAnalysis";

const SRC = "cierre-fuente";

// Tubería, elementos y caídas en "resultados" (encima de la red); ■/▲ en
// "símbolos", siempre encima de todo lo anterior (ver lib/maplibre/layers.ts).
const LAYERS: GroupedLayer[] = [
  // Zona de cierre (paso 0A de F27; lenguaje de F24a). Doble codificación de DESIGN.md:
  // con nodos sin servicio, trama diagonal roja con contorno continuo y el rótulo
  // "■ Zona de cierre · N sin servicio"; si no, contorno ámbar discontinuo (▲) sin relleno.
  // La trama deja ver la red debajo (un relleno liso la tapaba).
  {
    group: "resultados",
    spec: {
      id: "cierre-zona-relleno", type: "fill", source: SRC,
      filter: ["all", ["==", ["get", "role"], "zona"], ["==", ["get", "level"], "alarma"]],
      paint: { "fill-pattern": "aq-trama-alarma", "fill-opacity": 0.85 },
    },
  },
  {
    group: "resultados",
    spec: {
      id: "cierre-zona-alarma", type: "line", source: SRC,
      filter: ["all", ["==", ["get", "role"], "zona"], ["==", ["get", "level"], "alarma"]],
      paint: { "line-color": MAP_COLORS.alarm, "line-width": 2.5 },
    },
  },
  {
    group: "resultados",
    spec: {
      id: "cierre-zona-advertencia", type: "line", source: SRC,
      filter: ["all", ["==", ["get", "role"], "zona"], ["==", ["get", "level"], "advertencia"]],
      paint: { "line-color": MAP_COLORS.warning, "line-width": 2.5, "line-dasharray": [2, 1.5] },
    },
  },
  {
    group: "simbolos",
    spec: {
      id: "cierre-zona-rotulo", type: "symbol", source: SRC,
      filter: ["==", ["get", "role"], "zona"],
      layout: {
        "symbol-placement": "point",
        "text-field": ["get", "label"],
        "text-font": MAP_SOURCES.bold as unknown as string[],
        "text-size": 14,
        "text-anchor": "left",
        "text-offset": [0.9, 0],
        "icon-image": ["case", ["==", ["get", "level"], "alarma"], "square-sdf", "triangle-sdf"],
        "icon-size": 0.42,
        "icon-anchor": "right",
        "icon-allow-overlap": true,
        "text-allow-overlap": true,
      },
      paint: {
        "text-color": ["case", ["==", ["get", "level"], "alarma"], MAP_COLORS.alarm, MAP_COLORS.warning],
        "text-halo-color": MAP_COLORS.base,
        "text-halo-width": 2,
        "icon-color": ["case", ["==", ["get", "level"], "alarma"], MAP_COLORS.alarm, MAP_COLORS.warning],
      },
    },
  },
  {
    group: "resultados",
    spec: {
      id: "cierre-tubo", type: "line", source: SRC, filter: ["==", ["get", "role"], "tubo"],
      paint: { "line-color": MAP_COLORS.selection, "line-width": 6, "line-dasharray": [1.5, 1] },
      layout: { "line-cap": "round" },
    },
  },
  {
    group: "resultados",
    spec: {
      // F24a: la válvula que se cierra se dibuja con el corbatín relleno (cerrada); la bomba, con su ficha
      id: "cierre-elementos", type: "symbol", source: SRC, filter: ["==", ["get", "role"], "elemento"],
      layout: {
        "icon-image": ["case", ["==", ["get", "type"], "bomba"], `${ICON_PREFIX}bomba`, `${ICON_PREFIX}valvula-cierre-cerrada`],
        "icon-size": ["interpolate", ["linear"], ["zoom"], 12, 0.6, 15, 0.8, 18, 1.1], "icon-allow-overlap": true, "icon-ignore-placement": true,
      },
      paint: { "icon-color": MAP_COLORS.selection, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 2 },
    },
  },
  {
    group: "resultados",
    spec: {
      id: "cierre-nodos-caida", type: "circle", source: SRC,
      filter: ["all", ["==", ["get", "role"], "nodo"], ["==", ["get", "status"], "con_caida"]],
      paint: {
        "circle-radius": 4, "circle-color": MAP_COLORS.pipeHover,
        "circle-stroke-color": MAP_COLORS.base, "circle-stroke-width": 1,
      },
    },
  },
  {
    group: "simbolos",
    spec: {
      id: "cierre-nodos-formas", type: "symbol", source: SRC,
      filter: ["all", ["==", ["get", "role"], "nodo"], ["!=", ["get", "status"], "con_caida"]],
      layout: {
        "icon-image": ["case", ["==", ["get", "status"], "sin_servicio"], "square-sdf", "triangle-sdf"],
        "icon-size": STATUS_SIZE, "icon-allow-overlap": true, "icon-ignore-placement": true,
      },
      paint: {
        "icon-color": ["case", ["==", ["get", "status"], "sin_servicio"], MAP_COLORS.alarm, MAP_COLORS.warning],
        ...SYMBOL_HALO,
      },
    },
  },
];

// F27b: por debajo de la z13 las teselas solo traen troncales (≥ 150 mm desde z11,
// ≥ 300 mm más lejos) y una red extensa abre en z11,5: en /watermain, donde hay que
// elegir una tubería, parecía que la red no tenía tuberías. F24b: hasta la z13 se
// dibujan todas con la misma tesela pedida con `todas=1` (antes, con el GeoJSON de
// toda la red, que el navegador guardaba entero); desde la z13 las dibuja el mapa base.
const NETWORK_SRC = "cierre-red-completa";
const NETWORK_LAYERS: GroupedLayer[] = [
  {
    group: "red",
    spec: {
      id: "cierre-red-completa", type: "line", source: NETWORK_SRC, "source-layer": "mvt_pipes", maxzoom: 13,
      filter: ["!=", ["get", "type"], "pump"],
      paint: { "line-color": MAP_COLORS.pipe, "line-width": 1.2, "line-opacity": 0.9 },
    },
  },
];

/** URL de las teselas con todas las tuberías de la red (misma versión que el mapa). */
function useAllPipesUrl(networkId: number | null | undefined): string | null {
  const version = useMapStore((s) => (networkId != null ? s.networkConfigs[networkId]?.tilesVersion ?? null : null));
  const [martinUrl, setMartinUrl] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    void loadExecutionConfig().then((c) => live && setMartinUrl(c.martinUrl));
    return () => {
      live = false;
    };
  }, []);
  if (networkId == null || martinUrl == null) return null;
  return `${tilesUrl(martinUrl, "tuberias", { id: networkId, version })}&all=1`;
}

type Props = {
  selectedPipeId: string | null;
  result: ShutdownResult | null;
  /** Geometría solo de la tubería elegida y de las que cierra el análisis (F24b). */
  pipesGeoJSON: PipeCollection | null;
  /** Red del análisis, para dibujar sus sectores (F24a). */
  networkId?: number | null;
};

/**
 * Impacto del cierre en el mapa (DESIGN.md): la zona de cierre (envolvente del
 * segmento aislado: ■ relleno rojo si deja nodos sin servicio, ▲ contorno ámbar
 * discontinuo si no), la tubería y los elementos que se
 * cierran en gris claro de selección; nodos sin servicio con ■ rojo, bajo el
 * mínimo con ▲ ámbar y con caída como punto neutro. Lo que no cambia no se
 * dibuja encima del mapa base de la red.
 */
export default function ShutdownMapOverlay({ selectedPipeId, result, pipesGeoJSON, networkId }: Props) {
  const { mapInstance } = useMapInstanceStore();
  // F24a: sectores de [TAGS] como contexto del cierre
  useSectorsLayer(mapInstance, networkId ?? null);

  const data = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!selectedPipeId || !pipesGeoJSON) return null;
    const features: GeoJSON.Feature[] = [];
    const pipeGeom = new Map(pipesGeoJSON.features.map((f) => [f.properties.id, f.geometry]));
    const g = pipeGeom.get(selectedPipeId);
    if (g) features.push({ type: "Feature", geometry: g, properties: { role: "tubo", id: selectedPipeId } });
    if (result) {
      const zone = result.shutdown_zone?.geometry;
      if (zone) {
        const noService = result.summary.by_status.sin_servicio;
        const level = noService > 0 ? "alarma" : "advertencia";
        const label = noService > 0
          ? `Zona de cierre · ${new Intl.NumberFormat("es-CO").format(noService)} sin servicio`
          : "Zona de cierre · sin nodos sin servicio";
        features.push({ type: "Feature", geometry: zone, properties: { role: "zona", level, label } });
      }
      const pos = new Map(result.nodes.map((n) => [n.id, n]));
      for (const e of result.isolation.closed_elements) {
        if (e.type === "tuberia") {
          const ge = pipeGeom.get(e.id);
          if (ge && e.id !== selectedPipeId) features.push({ type: "Feature", geometry: ge, properties: { role: "tubo", id: e.id } });
          continue;
        }
        // Válvula o bomba del modelo: se marca en el punto medio de sus nodos
        const a = pos.get(e.start_node);
        const b = pos.get(e.end_node);
        if (a?.lon != null && a.lat != null && b?.lon != null && b.lat != null) {
          features.push({
            type: "Feature",
            geometry: { type: "Point", coordinates: [(a.lon + b.lon) / 2, (a.lat + b.lat) / 2] },
            properties: { role: "elemento", id: e.id, type: e.type },
          });
        }
      }
      for (const n of result.nodes) {
        if (n.lon == null || n.lat == null) continue;
        // ■ sin servicio · ▲ bajo el mínimo o ya bajo él y empeora · punto gris con caída
        if (!["sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida"].includes(n.status)) continue;
        features.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon, n.lat] },
          properties: { role: "nodo", id: n.id, status: n.status },
        });
      }
    }
    return { type: "FeatureCollection", features };
  }, [selectedPipeId, result, pipesGeoJSON]);

  useGeoJSONLayer(mapInstance, { source: SRC, data, layers: LAYERS });

  // F24a: con el resultado, la zona de cierre queda centrada en el área visible
  // (el padding del mapa ya descuenta el panel del módulo y el inspector)
  const shutdownZone = result?.shutdown_zone?.geometry ?? null;
  useEffect(() => {
    if (!mapInstance || !shutdownZone) return;
    return frameWhenMarginsSettle(mapInstance, verticesOf(shutdownZone as GeoJSON.Geometry), {
      padding: 60,
      maxZoom: 16,
      duration: 900,
    });
  }, [mapInstance, shutdownZone]);

  useTilesLayer(mapInstance, { source: NETWORK_SRC, url: useAllPipesUrl(networkId), layers: NETWORK_LAYERS });

  return null;
}
