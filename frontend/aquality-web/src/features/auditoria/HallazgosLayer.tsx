// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { useCapaGeoJSON, type CapaEnGrupo } from "@/lib/maplibre/capas";
import { useAuditoriaMapa, type Hallazgo, type Severidad } from "./store";

const SRC = "auditoria-red";
const COLOR_ESTADO = [
  "match", ["get", "estado"],
  "incumple", MAP_COLORS.alarm,
  "advertencia", MAP_COLORS.warning,
  MAP_COLORS.pipeHover,
];

// Tramos y nodos que cumplen en "resultados"; ■/▲ en "símbolos", siempre
// encima (ver lib/maplibre/capas.ts).
/* eslint-disable @typescript-eslint/no-explicit-any */
const CAPAS: CapaEnGrupo[] = [
  {
    grupo: "resultados",
    spec: {
      id: "auditoria-tubos", type: "line", source: SRC, filter: ["==", ["geometry-type"], "LineString"],
      paint: { "line-color": COLOR_ESTADO as any, "line-width": ["case", ["==", ["get", "estado"], "cumple"], 2.5, 4] },
      layout: { "line-cap": "round", "line-join": "round" },
    },
  },
  {
    grupo: "resultados",
    spec: {
      id: "auditoria-nodos", type: "circle", source: SRC,
      filter: ["all", ["==", ["geometry-type"], "Point"], ["==", ["get", "estado"], "cumple"]],
      paint: { "circle-radius": 4, "circle-color": MAP_COLORS.pipeHover, "circle-stroke-color": MAP_COLORS.base, "circle-stroke-width": 1 },
    },
  },
  {
    grupo: "simbolos",
    spec: {
      id: "auditoria-formas", type: "symbol", source: SRC,
      filter: ["all", ["==", ["geometry-type"], "Point"], ["!=", ["get", "estado"], "cumple"]],
      layout: {
        "icon-image": ["case", ["==", ["get", "estado"], "incumple"], "square-sdf", "triangle-sdf"],
        "icon-size": 0.45, "icon-allow-overlap": true, "icon-ignore-placement": true,
      },
      paint: { "icon-color": COLOR_ESTADO as any, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1 },
    },
  },
];
/* eslint-enable @typescript-eslint/no-explicit-any */
const PESO: Record<Severidad, number> = { incumple: 3, advertencia: 2, informativo: 1 };

/**
 * Mapa de hallazgos (semáforo normativo) de la red auditada. Cumple = gris
 * neutro; advertencia = ▲ ámbar; incumple = ■ rojo (doble codificación de
 * DESIGN.md). Los tramos toman el color de su peor hallazgo.
 */
export default function HallazgosLayer() {
  const { mapInstance } = useMapInstanceStore();
  const red = useAuditoriaMapa((s) => s.red);
  const hallazgos = useAuditoriaMapa((s) => s.hallazgos);
  const visibles = useAuditoriaMapa((s) => s.severidadesVisibles);
  const activo = useAuditoriaMapa((s) => s.hallazgoActivo);

  const datos = useMemo<GeoJSON.FeatureCollection | null>(() => {
    if (!red) return null;
    const peor = new Map<string, Hallazgo>();
    for (const h of hallazgos) {
      if (!visibles.includes(h.severidad)) continue;
      const prev = peor.get(h.elemento_id);
      if (!prev || PESO[h.severidad] > PESO[prev.severidad]) peor.set(h.elemento_id, h);
    }
    return {
      type: "FeatureCollection",
      features: red.features.map((f) => {
        const h = peor.get(f.properties.id);
        return {
          ...f,
          properties: {
            ...f.properties,
            estado: h ? h.severidad : "cumple",
            mensaje: h?.mensaje ?? "",
          },
        };
      }),
    };
  }, [red, hallazgos, visibles]);

  useCapaGeoJSON(mapInstance, { fuente: SRC, datos, capas: CAPAS });

  // Encuadrar la red auditada al cargarla
  useEffect(() => {
    if (!mapInstance || !red || red.features.length === 0) return;
    let [minx, miny, maxx, maxy] = [Infinity, Infinity, -Infinity, -Infinity];
    for (const f of red.features) {
      const cs = f.geometry.type === "Point" ? [f.geometry.coordinates] : f.geometry.coordinates;
      for (const [x, y] of cs) {
        minx = Math.min(minx, x); miny = Math.min(miny, y); maxx = Math.max(maxx, x); maxy = Math.max(maxy, y);
      }
    }
    if (Number.isFinite(minx)) {
      mapInstance.fitBounds([[minx, miny], [maxx, maxy]], { padding: 80, duration: 800, maxZoom: 17 });
    }
  }, [mapInstance, red]);

  // Ir al hallazgo seleccionado en el panel
  useEffect(() => {
    if (mapInstance && activo?.lon != null && activo.lat != null) {
      mapInstance.flyTo({ center: [activo.lon, activo.lat], zoom: 17, duration: 900 });
    }
  }, [mapInstance, activo]);

  return null;
}
