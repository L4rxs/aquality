// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { useEffect, useMemo } from "react";
import type maplibregl from "maplibre-gl";
import type { ExpressionSpecification } from "maplibre-gl";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNodosRed } from "@/hooks/useNetworkNodes";
import { CONFIANZA_ESTILO, HALO_SIMBOLO, MAP_COLORS, TAMANO_ESTADO } from "@/lib/maplibre/styles";
import { useCapaGeoJSON, type CapaEnGrupo } from "@/lib/maplibre/layers";
import { useUmbralesValidacion } from "@/hooks/usePressureThresholds";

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
  const redId = useActiveNetworkId();
  const { data: nodos } = useNodosRed(redId);
  // F6: umbrales |medido − simulado| de auditoria_reglas (sin valor: no se marca)
  const { validacion } = useUmbralesValidacion(redId);

  const geojson = useMemo<GeoJSON.FeatureCollection>(
    () => ({
      type: "FeatureCollection",
      features: (nodos ?? [])
        .filter((n) => n.lon != null && n.lat != null && niveles.includes(n.nivel))
        .map((n) => ({
          type: "Feature",
          geometry: { type: "Point", coordinates: [n.lon as number, n.lat as number] },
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

  // Solo N3 con |Δ| alto toma semáforo: forma (■ alarma, ▲ advertencia) + color.
  // Las capas van en sus grupos (ver lib/maplibre/layers.ts): el círculo de nivel
  // en "resultados" y la forma en "símbolos", siempre sobre la red.
  const capas = useMemo<CapaEnGrupo[]>(() => {
    const porNivel = (prop: "fill" | "stroke" | "radio"): ExpressionSpecification => [
      "match", ["get", "nivel"],
      0, CONFIANZA_ESTILO[0][prop],
      1, CONFIANZA_ESTILO[1][prop],
      2, CONFIANZA_ESTILO[2][prop],
      CONFIANZA_ESTILO[3][prop],
    ];
    const supera = (umbral: number | null): ExpressionSpecification => (umbral == null ? ["==", 1, 0] : [">", ["get", "delta_abs"], umbral]);
    const esAlarma: ExpressionSpecification = ["all", ["==", ["get", "nivel"], 3], supera(validacion.alarma)];
    const esAdvertencia: ExpressionSpecification = ["all", ["==", ["get", "nivel"], 3], supera(validacion.advertencia)];
    const conForma: ExpressionSpecification = ["any", esAlarma, esAdvertencia];
    return [
      {
        grupo: "resultados",
        spec: {
          id: LAYER,
          type: "circle",
          source: SOURCE,
          paint: {
            "circle-radius": porNivel("radio"),
            "circle-color": porNivel("fill"),
            // Donde hay forma de semáforo, el círculo se oculta (la forma lo reemplaza)
            "circle-opacity": ["case", conForma, 0, 1],
            "circle-stroke-opacity": ["case", conForma, 0, 1],
            "circle-stroke-color": porNivel("stroke"),
            "circle-stroke-width": ["match", ["get", "nivel"], 0, 1.5, 3, 2.5, 0],
          },
        },
      },
      {
        grupo: "simbolos",
        spec: {
          id: LAYER_FORMA,
          type: "symbol",
          source: SOURCE,
          filter: conForma,
          layout: {
            "icon-image": ["case", esAlarma, "square-sdf", "triangle-sdf"],
            "icon-size": TAMANO_ESTADO,
            "icon-allow-overlap": true,
            "icon-ignore-placement": true,
          },
          paint: {
            "icon-color": ["case", esAlarma, MAP_COLORS.alarm, MAP_COLORS.warning],
            ...HALO_SIMBOLO,
          },
        },
      },
    ];
  }, [validacion]);

  useCapaGeoJSON(mapInstance, { fuente: SOURCE, datos: activa ? geojson : null, capas });

  // Clic en un nodo de la capa: se abre en el inspector
  useEffect(() => {
    const map = mapInstance;
    if (!map || !activa) return;
    const onClick = (e: maplibregl.MapLayerMouseEvent) => {
      const f = e.features?.[0];
      if (!f) return;
      selectElement({ id: String(f.properties?.id), type: "nodo", properties: { ...f.properties } });
    };
    map.on("click", LAYER, onClick);
    map.on("click", LAYER_FORMA, onClick);
    return () => {
      map.off("click", LAYER, onClick);
      map.off("click", LAYER_FORMA, onClick);
    };
  }, [mapInstance, activa, selectElement]);

  return null;
}
