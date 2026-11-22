"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMunicipioActivoId, useNodosRed } from "@/hooks/useNodosRed";
import {
  CONFIANZA_DELTA_ADVERTENCIA_MCA,
  CONFIANZA_DELTA_ALARMA_MCA,
  CONFIANZA_ESTILO,
  MAP_COLORS,
} from "@/lib/maplibre/styles";

const SOURCE = "confianza-nodos";
const LAYER = "confianza-nodos-circle";

/**
 * Capa "Confianza del modelo" (Semana 2): cada nodo con su nivel N0–N3 según
 * la evidencia real que lo respalda. Datos de GET /red/nodos (no depende de
 * los tiles de Martin). Se activa en Capas → "Confianza del modelo".
 */
export default function ConfianzaLayer() {
  const activa = useMapStore((s) => s.activeLayers.includes("confianza"));
  const niveles = useMapStore((s) => s.confianzaNiveles);
  const selectElement = useMapStore((s) => s.selectElement);
  const { mapInstance } = useMapInstanceStore();
  const municipioId = useMunicipioActivoId();
  const { data: nodos } = useNodosRed(municipioId);

  const geojson = useMemo(
    () => ({
      type: "FeatureCollection" as const,
      features: (nodos ?? [])
        .filter((n) => n.lon != null && n.lat != null && niveles.includes(n.nivel))
        .map((n) => ({
          type: "Feature" as const,
          geometry: { type: "Point" as const, coordinates: [n.lon as number, n.lat as number] },
          properties: {
            id: n.id,
            tipo: n.tipo,
            nivel: n.nivel,
            delta_abs: n.delta_mca != null ? Math.abs(n.delta_mca) : -1,
          },
        })),
    }),
    [nodos, niveles]
  );

  useEffect(() => {
    const map = mapInstance;
    if (!map) return;

    const limpiar = () => {
      if (!map.style) return;
      if (map.getLayer(LAYER)) map.removeLayer(LAYER);
      if (map.getSource(SOURCE)) map.removeSource(SOURCE);
    };

    if (!activa) {
      limpiar();
      return;
    }

    const porNivel = (prop: "fill" | "stroke" | "radio") => [
      "match", ["get", "nivel"],
      0, CONFIANZA_ESTILO[0][prop],
      1, CONFIANZA_ESTILO[1][prop],
      2, CONFIANZA_ESTILO[2][prop],
      CONFIANZA_ESTILO[3][prop],
    ];
    // Solo N3 con |Δ| alto toma color de semáforo
    const relleno = [
      "case",
      ["all", ["==", ["get", "nivel"], 3], [">", ["get", "delta_abs"], CONFIANZA_DELTA_ALARMA_MCA]], MAP_COLORS.alarm,
      ["all", ["==", ["get", "nivel"], 3], [">", ["get", "delta_abs"], CONFIANZA_DELTA_ADVERTENCIA_MCA]], MAP_COLORS.warning,
      porNivel("fill"),
    ];

    const aplicar = () => {
      if (!map.isStyleLoaded()) return;
      const src = map.getSource(SOURCE) as maplibregl.GeoJSONSource | undefined;
      if (src) {
        src.setData(geojson);
      } else {
        map.addSource(SOURCE, { type: "geojson", data: geojson });
        map.addLayer({
          id: LAYER,
          type: "circle",
          source: SOURCE,
          paint: {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "circle-radius": porNivel("radio") as any,
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "circle-color": relleno as any,
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "circle-stroke-color": porNivel("stroke") as any,
            "circle-stroke-width": ["match", ["get", "nivel"], 0, 1.5, 3, 2.5, 0],
            "circle-stroke-opacity": 1,
          },
        });
      }
    };

    const onClick = (e: maplibregl.MapLayerMouseEvent) => {
      const f = e.features?.[0];
      if (!f) return;
      selectElement({ id: String(f.properties?.id), type: "nodo", properties: { ...f.properties } });
    };

    aplicar();
    map.on("styledata", aplicar);
    map.on("click", LAYER, onClick);
    return () => {
      map.off("styledata", aplicar);
      map.off("click", LAYER, onClick);
    };
  }, [mapInstance, activa, geojson, selectElement]);

  // Al desmontar el shell, retirar la capa
  useEffect(() => {
    const map = mapInstance;
    return () => {
      if (!map || !map.style) return;
      if (map.getLayer(LAYER)) map.removeLayer(LAYER);
      if (map.getSource(SOURCE)) map.removeSource(SOURCE);
    };
  }, [mapInstance]);

  return null;
}
