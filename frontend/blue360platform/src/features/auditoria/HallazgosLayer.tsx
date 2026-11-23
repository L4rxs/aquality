"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { MAP_COLORS } from "@/lib/maplibre/styles";
import { useAuditoriaMapa, type Hallazgo, type Severidad } from "./store";

const SRC = "auditoria-red";
const L_TUBOS = "auditoria-tubos";
const L_NODOS = "auditoria-nodos";
const L_FORMAS = "auditoria-formas";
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

  const datos = useMemo(() => {
    if (!red) return null;
    const peor = new Map<string, Hallazgo>();
    for (const h of hallazgos) {
      if (!visibles.includes(h.severidad)) continue;
      const prev = peor.get(h.elemento_id);
      if (!prev || PESO[h.severidad] > PESO[prev.severidad]) peor.set(h.elemento_id, h);
    }
    return {
      type: "FeatureCollection" as const,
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

  useEffect(() => {
    const map = mapInstance;
    if (!map) return;
    const limpiar = () => {
      if (!map.style) return;
      for (const l of [L_FORMAS, L_NODOS, L_TUBOS]) if (map.getLayer(l)) map.removeLayer(l);
      if (map.getSource(SRC)) map.removeSource(SRC);
    };
    if (!datos) {
      limpiar();
      return;
    }
    const color = [
      "match", ["get", "estado"],
      "incumple", MAP_COLORS.alarm,
      "advertencia", MAP_COLORS.warning,
      MAP_COLORS.pipeHover,
    ];
    const aplicar = () => {
      if (!map.isStyleLoaded()) return;
      const src = map.getSource(SRC) as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData(datos);
      } else {
        map.addSource(SRC, { type: "geojson", data: datos });
        map.addLayer({
          id: L_TUBOS, type: "line", source: SRC, filter: ["==", ["geometry-type"], "LineString"],
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          paint: { "line-color": color as any, "line-width": ["case", ["==", ["get", "estado"], "cumple"], 2.5, 4] },
          layout: { "line-cap": "round", "line-join": "round" },
        });
        map.addLayer({
          id: L_NODOS, type: "circle", source: SRC,
          filter: ["all", ["==", ["geometry-type"], "Point"], ["==", ["get", "estado"], "cumple"]],
          paint: { "circle-radius": 4, "circle-color": MAP_COLORS.pipeHover, "circle-stroke-color": MAP_COLORS.base, "circle-stroke-width": 1 },
        });
      }
      if (!map.getLayer(L_FORMAS) && map.hasImage("square-sdf") && map.hasImage("triangle-sdf")) {
        map.addLayer({
          id: L_FORMAS, type: "symbol", source: SRC,
          filter: ["all", ["==", ["geometry-type"], "Point"], ["!=", ["get", "estado"], "cumple"]],
          layout: {
            "icon-image": ["case", ["==", ["get", "estado"], "incumple"], "square-sdf", "triangle-sdf"],
            "icon-size": 0.45, "icon-allow-overlap": true, "icon-ignore-placement": true,
          },
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          paint: { "icon-color": color as any, "icon-halo-color": MAP_COLORS.base, "icon-halo-width": 1 },
        });
      }
    };
    aplicar();
    map.on("styledata", aplicar);
    return () => {
      map.off("styledata", aplicar);
    };
  }, [mapInstance, datos]);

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

  // Retirar capas al salir de /auditoria
  useEffect(() => {
    const map = mapInstance;
    return () => {
      if (!map || !map.style) return;
      for (const l of [L_FORMAS, L_NODOS, L_TUBOS]) if (map.getLayer(l)) map.removeLayer(l);
      if (map.getSource(SRC)) map.removeSource(SRC);
    };
  }, [mapInstance]);

  return null;
}
