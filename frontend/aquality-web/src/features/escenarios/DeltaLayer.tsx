// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useEffect } from "react";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import maplibregl from "maplibre-gl";

// Coordenadas aproximadas de los 9 nodos clave de Cereté
const NODO_COORDENADAS: Record<string, { lat: number; lon: number }> = {
  "N-101": { lat: 8.8852, lon: -75.7924 },
  "N-120": { lat: 8.8890, lon: -75.7890 },
  "N-145": { lat: 8.8820, lon: -75.7960 },
  "N-180": { lat: 8.8805, lon: -75.7885 },
  "N-210": { lat: 8.8920, lon: -75.7950 },
  "N-250": { lat: 8.8860, lon: -75.7990 },
  "N-300": { lat: 8.8950, lon: -75.7860 },
  "N-340": { lat: 8.8780, lon: -75.7915 },
  "N-400": { lat: 8.8905, lon: -75.7985 },
};

// Componente Controlador GIS para inyectar Capas Delta de Presión — Fase 6 (R13, R23)
export default function DeltaLayer() {
  const { activeScenarioResults, isDeltaActive } = useScenarioStore();
  const { activeLayers, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Controlar adición, actualización y eliminación de la capa en MapLibre GL
  useEffect(() => {
    // Definir handler de click con referencia estable para cumplir con el tipado de off() (R23)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const handleDeltaClick = (e: any) => {
      if (!e.features || e.features.length === 0) return;
      const clickedFeature = e.features[0];
      const props = clickedFeature.properties;

      console.log(`[AQUALITY] Nodo Delta clickado: ${props.id}`, props);
      
      selectElement({
        id: props.id,
        type: "nodo",
        properties: {
          id: props.id,
          tipo: "Junta (Delta Simulación)",
          elevacion: 12.4 + (props.id.charCodeAt(2) % 5) * 0.3,
          demanda_base: 1.85,
          presion_actual: props.presion_mca, // Mostrar presión simulada
        },
      });
    };

    if (!mapInstance || !mapInstance.style || !activeScenarioResults || activeScenarioResults.length === 0) {
      // Limpiar capas si se desmonta o borran resultados
      cleanupLayers();
      return;
    }

    console.log("[AQUALITY] Sincronizando Capa Delta de resultados de simulación en mapa...");

    // 1. Generar Colección GeoJSON con los resultados de presión del escenario
    const features = activeScenarioResults.map((r) => {
      const coords = NODO_COORDENADAS[r.nodo_id] || { lat: 8.8842, lon: -75.7924 };
      return {
        type: "Feature" as const,
        geometry: {
          type: "Point" as const,
          coordinates: [coords.lon, coords.lat],
        },
        properties: {
          id: r.nodo_id,
          presion_delta_mca: r.presion_delta_mca,
          presion_mca: r.presion_mca,
        },
      };
    });

    const geojson = {
      type: "FeatureCollection" as const,
      features,
    };

    // 2. Inyectar / Actualizar Fuente GeoJSON
    if (!mapInstance.getSource("delta-nodos")) {
      mapInstance.addSource("delta-nodos", {
        type: "geojson",
        data: geojson,
      });
    } else {
      const source = mapInstance.getSource("delta-nodos") as maplibregl.GeoJSONSource;
      if (source) source.setData(geojson);
    }

    // 3. Inyectar Capa de Resplandor Aura de Neón (Glow Layer)
    if (!mapInstance.getLayer("delta-nodos-glow")) {
      mapInstance.addLayer({
        id: "delta-nodos-glow",
        type: "circle",
        source: "delta-nodos",
        paint: {
          // El radio del resplandor se expande con el zoom
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["zoom"],
            10, 14,
            16, 28
          ],
          // Mapeo semáforo de 5 colores para los deltas (R13)
          "circle-color": [
            "step",
            ["get", "presion_delta_mca"],
            "#D50000",     // < -5 mca (Degradación Crítica - Rojo)
            -5, "#FF6D00", // -5 a -1 mca (Degradación Leve - Naranja)
            -1, "#9E9E9E", // -1 a +1 mca (Neutral - Gris)
            1, "#B7D3EC",  // +1 a +5 mca (Mejora Leve - Verde Claro)
            5, "#8FB8DE"   // > +5 mca (Mejora Significativa - Verde Oscuro)
          ],
          "circle-opacity": 0.28,
          "circle-blur": 0.85, // Desenfoque alto para dar efecto aura de neón
        },
      });
    }

    // 4. Inyectar Capa de Nodos Delta (Solid Point Circle)
    if (!mapInstance.getLayer("delta-nodos-circle")) {
      mapInstance.addLayer({
        id: "delta-nodos-circle",
        type: "circle",
        source: "delta-nodos",
        paint: {
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["zoom"],
            10, 6,
            16, 12
          ],
          "circle-color": [
            "step",
            ["get", "presion_delta_mca"],
            "#D50000",
            -5, "#FF6D00",
            -1, "#9E9E9E",
            1, "#B7D3EC",
            5, "#8FB8DE"
          ],
          "circle-stroke-width": 2.5,
          "circle-stroke-color": "#FFFFFF",
          "circle-opacity": 0.95,
        },
      });

      // Configurar eventos click sobre los nodos delta para abrir sus propiedades
      mapInstance.on("click", "delta-nodos-circle", handleDeltaClick);

      // Cambiar cursor a mano en hover
      mapInstance.on("mouseenter", "delta-nodos-circle", () => {
        mapInstance.getCanvas().style.cursor = "pointer";
      });
      mapInstance.on("mouseleave", "delta-nodos-circle", () => {
        mapInstance.getCanvas().style.cursor = "";
      });
    }

    // Sincronizar visibilidad inicial
    // eslint-disable-next-line react-hooks/immutability
    updateVisibility();

    // Limpieza
    return () => {
      cleanupLayers();
    };

    // Funciones helpers internas
    function cleanupLayers() {
      try {
        if (!mapInstance || !mapInstance.style) return;
        if (mapInstance.getLayer("delta-nodos-circle")) {
          // Pasar la referencia estable de handleDeltaClick al método off()
          mapInstance.off("click", "delta-nodos-circle", handleDeltaClick);
          mapInstance.removeLayer("delta-nodos-circle");
        }
        if (mapInstance.getLayer("delta-nodos-glow")) mapInstance.removeLayer("delta-nodos-glow");
        if (mapInstance.getSource("delta-nodos")) mapInstance.removeSource("delta-nodos");
      } catch (err) {
        console.warn("[AQUALITY] Ignorando error en limpieza de capa delta (mapa desmontándose o estilo no cargado):", err);
      }
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mapInstance, activeScenarioResults]);

  // Sincronizar dinámicamente visibilidad del Delta en base al Estado de Escenarios y activeLayers
  const updateVisibility = () => {
    try {
      if (!mapInstance || !mapInstance.style) return;

      const visible = isDeltaActive && activeLayers.includes("delta");
      const value = visible ? "visible" : "none";

      console.log(`[AQUALITY] Actualizando visibilidad Capa Delta: ${value}`);

      if (mapInstance.getLayer("delta-nodos-circle")) {
        mapInstance.setLayoutProperty("delta-nodos-circle", "visibility", value);
      }
      if (mapInstance.getLayer("delta-nodos-glow")) {
        mapInstance.setLayoutProperty("delta-nodos-glow", "visibility", value);
      }
    } catch (err) {
      console.warn("[AQUALITY] Ignorando error menor en visibilidad de capa delta:", err);
    }
  };

  // Re-evaluar visibilidad cuando cambien los estados de activación
  useEffect(() => {
    updateVisibility();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDeltaActive, activeLayers, mapInstance]);

  return null; // Componente lógico, sin representación DOM
}
