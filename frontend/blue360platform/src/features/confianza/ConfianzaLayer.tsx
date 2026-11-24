"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMunicipioActivoId, useNodosRed } from "@/hooks/useNodosRed";
import { CONFIANZA_ESTILO, MAP_COLORS } from "@/lib/maplibre/styles";
import { useUmbralesValidacion } from "@/hooks/useUmbralesPresion";

const SOURCE = "confianza-nodos";
const LAYER = "confianza-nodos-circle";
// Doble codificación (DESIGN.md): N3 con |Δ| alto se dibuja con forma de semáforo
const LAYER_FORMA = "confianza-nodos-forma";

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
  // F6: umbrales |medido − simulado| de audit_rules (sin valor: no se marca)
  const { validacion } = useUmbralesValidacion(municipioId);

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
      if (map.getLayer(LAYER_FORMA)) map.removeLayer(LAYER_FORMA);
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
    // Solo N3 con |Δ| alto toma semáforo: forma (■ alarma, ▲ advertencia) + color.
    const supera = (umbral: number | null) => (umbral == null ? ["==", 1, 0] : [">", ["get", "delta_abs"], umbral]);
    const esAlarma = ["all", ["==", ["get", "nivel"], 3], supera(validacion.alarma)];
    const esAdvertencia = ["all", ["==", ["get", "nivel"], 3], supera(validacion.advertencia)];
    const conForma = ["any", esAlarma, esAdvertencia];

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
            "circle-color": porNivel("fill") as any,
            // Donde hay forma de semáforo, el círculo se oculta (la forma lo reemplaza)
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "circle-opacity": ["case", conForma, 0, 1] as any,
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "circle-stroke-opacity": ["case", conForma, 0, 1] as any,
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "circle-stroke-color": porNivel("stroke") as any,
            "circle-stroke-width": ["match", ["get", "nivel"], 0, 1.5, 3, 2.5, 0],
          },
        });
      }
      // Los iconos SDF se registran de forma asíncrona: se reintenta en cada styledata
      if (!map.getLayer(LAYER_FORMA) && map.hasImage("square-sdf") && map.hasImage("triangle-sdf")) {
        map.addLayer({
          id: LAYER_FORMA,
          type: "symbol",
          source: SOURCE,
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          filter: conForma as any,
          layout: {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "icon-image": ["case", esAlarma, "square-sdf", "triangle-sdf"] as any,
            "icon-size": 0.42,
            "icon-allow-overlap": true,
            "icon-ignore-placement": true,
          },
          paint: {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            "icon-color": ["case", esAlarma, MAP_COLORS.alarm, MAP_COLORS.warning] as any,
            "icon-halo-color": MAP_COLORS.base,
            "icon-halo-width": 1,
          },
        });
      } else if (map.getLayer(LAYER_FORMA)) {
        // Los umbrales de audit_rules pueden llegar o cambiar con la capa ya creada
        /* eslint-disable @typescript-eslint/no-explicit-any */
        map.setFilter(LAYER_FORMA, conForma as any);
        map.setLayoutProperty(LAYER_FORMA, "icon-image", ["case", esAlarma, "square-sdf", "triangle-sdf"] as any);
        map.setPaintProperty(LAYER_FORMA, "icon-color", ["case", esAlarma, MAP_COLORS.alarm, MAP_COLORS.warning] as any);
        /* eslint-enable @typescript-eslint/no-explicit-any */
      }
      if (map.getLayer(LAYER)) {
        /* eslint-disable @typescript-eslint/no-explicit-any */
        map.setPaintProperty(LAYER, "circle-opacity", ["case", conForma, 0, 1] as any);
        map.setPaintProperty(LAYER, "circle-stroke-opacity", ["case", conForma, 0, 1] as any);
        /* eslint-enable @typescript-eslint/no-explicit-any */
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
    map.on("click", LAYER_FORMA, onClick);
    return () => {
      map.off("styledata", aplicar);
      map.off("click", LAYER, onClick);
      map.off("click", LAYER_FORMA, onClick);
    };
  }, [mapInstance, activa, geojson, selectElement, validacion]);

  // Al desmontar el shell, retirar la capa
  useEffect(() => {
    const map = mapInstance;
    return () => {
      if (!map || !map.style) return;
      if (map.getLayer(LAYER_FORMA)) map.removeLayer(LAYER_FORMA);
      if (map.getLayer(LAYER)) map.removeLayer(LAYER);
      if (map.getSource(SOURCE)) map.removeSource(SOURCE);
    };
  }, [mapInstance]);

  return null;
}
