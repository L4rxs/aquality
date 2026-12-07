// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo, useState } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { cargarConfigEjecucion } from "@/lib/config/runtime";
import { FUENTES_MAPA, HALO_SIMBOLO, MAP_COLORS, TAMANO_ESTADO, urlTeselas } from "@/lib/maplibre/styles";
import { encuadrarTrasMargenes, useCapaGeoJSON, useCapaTeselas, verticesDe, type CapaEnGrupo } from "@/lib/maplibre/capas";
import { PREFIJO_ICONO } from "@/lib/maplibre/iconosHidraulicos";
import { useCapaSectores } from "@/features/mapa/hooks/useCapaSectores";
import type { ResultadoCierre } from "@/hooks/useShutdownAnalysis";

const SRC = "cierre-fuente";

// Tubería, elementos y caídas en "resultados" (encima de la red); ■/▲ en
// "símbolos", siempre encima de todo lo anterior (ver lib/maplibre/capas.ts).
const CAPAS: CapaEnGrupo[] = [
  // Zona de cierre (paso 0A de F27; lenguaje de F24a). Doble codificación de DESIGN.md:
  // con nodos sin servicio, trama diagonal roja con contorno continuo y el rótulo
  // "■ Zona de cierre · N sin servicio"; si no, contorno ámbar discontinuo (▲) sin relleno.
  // La trama deja ver la red debajo (un relleno liso la tapaba).
  {
    grupo: "resultados",
    spec: {
      id: "cierre-zona-relleno", type: "fill", source: SRC,
      filter: ["all", ["==", ["get", "rol"], "zona"], ["==", ["get", "nivel"], "alarma"]],
      paint: { "fill-pattern": "aq-trama-alarma", "fill-opacity": 0.85 },
    },
  },
  {
    grupo: "resultados",
    spec: {
      id: "cierre-zona-alarma", type: "line", source: SRC,
      filter: ["all", ["==", ["get", "rol"], "zona"], ["==", ["get", "nivel"], "alarma"]],
      paint: { "line-color": MAP_COLORS.alarm, "line-width": 2.5 },
    },
  },
  {
    grupo: "resultados",
    spec: {
      id: "cierre-zona-advertencia", type: "line", source: SRC,
      filter: ["all", ["==", ["get", "rol"], "zona"], ["==", ["get", "nivel"], "advertencia"]],
      paint: { "line-color": MAP_COLORS.warning, "line-width": 2.5, "line-dasharray": [2, 1.5] },
    },
  },
  {
    grupo: "simbolos",
    spec: {
      id: "cierre-zona-rotulo", type: "symbol", source: SRC,
      filter: ["==", ["get", "rol"], "zona"],
      layout: {
        "symbol-placement": "point",
        "text-field": ["get", "rotulo"],
        "text-font": FUENTES_MAPA.negrita as unknown as string[],
        "text-size": 14,
        "text-anchor": "left",
        "text-offset": [0.9, 0],
        "icon-image": ["case", ["==", ["get", "nivel"], "alarma"], "square-sdf", "triangle-sdf"],
        "icon-size": 0.42,
        "icon-anchor": "right",
        "icon-allow-overlap": true,
        "text-allow-overlap": true,
      },
      paint: {
        "text-color": ["case", ["==", ["get", "nivel"], "alarma"], MAP_COLORS.alarm, MAP_COLORS.warning],
        "text-halo-color": MAP_COLORS.base,
        "text-halo-width": 2,
        "icon-color": ["case", ["==", ["get", "nivel"], "alarma"], MAP_COLORS.alarm, MAP_COLORS.warning],
      },
    },
  },
  {
    grupo: "resultados",
    spec: {
      id: "cierre-tubo", type: "line", source: SRC, filter: ["==", ["get", "rol"], "tubo"],
      paint: { "line-color": MAP_COLORS.selection, "line-width": 6, "line-dasharray": [1.5, 1] },
      layout: { "line-cap": "round" },
    },
  },
  {
    grupo: "resultados",
    spec: {
      // F24a: la válvula que se cierra se dibuja con el corbatín relleno (cerrada); la bomba, con su ficha
      id: "cierre-elementos", type: "symbol", source: SRC, filter: ["==", ["get", "rol"], "elemento"],
      layout: {
        "icon-image": ["case", ["==", ["get", "tipo"], "bomba"], `${PREFIJO_ICONO}bomba`, `${PREFIJO_ICONO}valvula-cierre-cerrada`],
        "icon-size": ["interpolate", ["linear"], ["zoom"], 12, 0.6, 15, 0.8, 18, 1.1], "icon-allow-overlap": true, "icon-ignore-placement": true,
      },
      paint: { "icon-color": MAP_COLORS.selection, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 2 },
    },
  },
  {
    grupo: "resultados",
    spec: {
      id: "cierre-nodos-caida", type: "circle", source: SRC,
      filter: ["all", ["==", ["get", "rol"], "nodo"], ["==", ["get", "estado"], "con_caida"]],
      paint: {
        "circle-radius": 4, "circle-color": MAP_COLORS.pipeHover,
        "circle-stroke-color": MAP_COLORS.base, "circle-stroke-width": 1,
      },
    },
  },
  {
    grupo: "simbolos",
    spec: {
      id: "cierre-nodos-formas", type: "symbol", source: SRC,
      filter: ["all", ["==", ["get", "rol"], "nodo"], ["!=", ["get", "estado"], "con_caida"]],
      layout: {
        "icon-image": ["case", ["==", ["get", "estado"], "sin_servicio"], "square-sdf", "triangle-sdf"],
        "icon-size": TAMANO_ESTADO, "icon-allow-overlap": true, "icon-ignore-placement": true,
      },
      paint: {
        "icon-color": ["case", ["==", ["get", "estado"], "sin_servicio"], MAP_COLORS.alarm, MAP_COLORS.warning],
        ...HALO_SIMBOLO,
      },
    },
  },
];

// F27b: por debajo de la z13 las teselas solo traen troncales (≥ 150 mm desde z11,
// ≥ 300 mm más lejos) y una red extensa abre en z11,5: en /watermain, donde hay que
// elegir una tubería, parecía que la red no tenía tuberías. F24b: hasta la z13 se
// dibujan todas con la misma tesela pedida con `todas=1` (antes, con el GeoJSON de
// toda la red, que el navegador guardaba entero); desde la z13 las dibuja el mapa base.
const SRC_RED = "cierre-red-completa";
const CAPAS_RED: CapaEnGrupo[] = [
  {
    grupo: "red",
    spec: {
      id: "cierre-red-completa", type: "line", source: SRC_RED, "source-layer": "mvt_tuberias", maxzoom: 13,
      filter: ["!=", ["get", "tipo"], "pump"],
      paint: { "line-color": MAP_COLORS.pipe, "line-width": 1.2, "line-opacity": 0.9 },
    },
  },
];

/** URL de las teselas con todas las tuberías de la red (misma versión que el mapa). */
function useUrlTodasLasTuberias(redId: number | null | undefined): string | null {
  const version = useMapStore((s) => (redId != null ? s.networkConfigs[redId]?.teselasVersion ?? null : null));
  const [martinUrl, setMartinUrl] = useState<string | null>(null);
  useEffect(() => {
    let vivo = true;
    void cargarConfigEjecucion().then((c) => vivo && setMartinUrl(c.martinUrl));
    return () => {
      vivo = false;
    };
  }, []);
  if (redId == null || martinUrl == null) return null;
  return `${urlTeselas(martinUrl, "tuberias", { id: redId, version })}&todas=1`;
}

type Props = {
  selectedPipeId: string | null;
  resultado: ResultadoCierre | null;
  /** Geometría solo de la tubería elegida y de las que cierra el análisis (F24b). */
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  tuberiasGeoJSON: { features: Array<{ geometry: any; properties: { id: string } }> } | null;
  /** Red del análisis, para dibujar sus sectores (F24a). */
  redId?: number | null;
};

/**
 * Impacto del cierre en el mapa (DESIGN.md): la zona de cierre (envolvente del
 * segmento aislado: ■ relleno rojo si deja nodos sin servicio, ▲ contorno ámbar
 * discontinuo si no), la tubería y los elementos que se
 * cierran en gris claro de selección; nodos sin servicio con ■ rojo, bajo el
 * mínimo con ▲ ámbar y con caída como punto neutro. Lo que no cambia no se
 * dibuja encima del mapa base de la red.
 */
export default function ShutdownMapOverlay({ selectedPipeId, resultado, tuberiasGeoJSON, redId }: Props) {
  const { mapInstance } = useMapInstanceStore();
  // F24a: sectores de [TAGS] como contexto del cierre
  useCapaSectores(mapInstance, redId ?? null);

  const datos = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!selectedPipeId || !tuberiasGeoJSON) return null;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const features: any[] = [];
    const geomTubo = new Map(tuberiasGeoJSON.features.map((f) => [f.properties.id, f.geometry]));
    const g = geomTubo.get(selectedPipeId);
    if (g) features.push({ type: "Feature", geometry: g, properties: { rol: "tubo", id: selectedPipeId } });
    if (resultado) {
      const zona = resultado.zona_cierre?.geometria;
      if (zona) {
        const sinServicio = resultado.resumen.por_estado.sin_servicio;
        const nivel = sinServicio > 0 ? "alarma" : "advertencia";
        const rotulo = sinServicio > 0
          ? `Zona de cierre · ${new Intl.NumberFormat("es-CO").format(sinServicio)} sin servicio`
          : "Zona de cierre · sin nodos sin servicio";
        features.push({ type: "Feature", geometry: zona, properties: { rol: "zona", nivel, rotulo } });
      }
      const pos = new Map(resultado.nodos.map((n) => [n.id, n]));
      for (const e of resultado.aislamiento.elementos_cerrados) {
        if (e.tipo === "tuberia") {
          const ge = geomTubo.get(e.id);
          if (ge && e.id !== selectedPipeId) features.push({ type: "Feature", geometry: ge, properties: { rol: "tubo", id: e.id } });
          continue;
        }
        // Válvula o bomba del modelo: se marca en el punto medio de sus nodos
        const a = pos.get(e.nodo_inicio);
        const b = pos.get(e.nodo_fin);
        if (a?.lon != null && a.lat != null && b?.lon != null && b.lat != null) {
          features.push({
            type: "Feature",
            geometry: { type: "Point", coordinates: [(a.lon + b.lon) / 2, (a.lat + b.lat) / 2] },
            properties: { rol: "elemento", id: e.id, tipo: e.tipo },
          });
        }
      }
      for (const n of resultado.nodos) {
        if (n.lon == null || n.lat == null) continue;
        // ■ sin servicio · ▲ bajo el mínimo o ya bajo él y empeora · punto gris con caída
        if (!["sin_servicio", "bajo_minimo", "empeora_bajo_minimo", "con_caida"].includes(n.estado)) continue;
        features.push({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon, n.lat] },
          properties: { rol: "nodo", id: n.id, estado: n.estado },
        });
      }
    }
    return { type: "FeatureCollection", features };
  }, [selectedPipeId, resultado, tuberiasGeoJSON]);

  useCapaGeoJSON(mapInstance, { fuente: SRC, datos, capas: CAPAS });

  // F24a: con el resultado, la zona de cierre queda centrada en el área visible
  // (el padding del mapa ya descuenta el panel del módulo y el inspector)
  const zonaCierre = resultado?.zona_cierre?.geometria ?? null;
  useEffect(() => {
    if (!mapInstance || !zonaCierre) return;
    return encuadrarTrasMargenes(mapInstance, verticesDe(zonaCierre as GeoJSON.Geometry), {
      padding: 60,
      maxZoom: 16,
      duration: 900,
    });
  }, [mapInstance, zonaCierre]);

  useCapaTeselas(mapInstance, { fuente: SRC_RED, url: useUrlTodasLasTuberias(redId), capas: CAPAS_RED });

  return null;
}
