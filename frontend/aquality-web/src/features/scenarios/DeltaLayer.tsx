// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useEffect } from "react";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import maplibregl from "maplibre-gl";

// Approximate coordinates of the 9 key nodes of Cereté
const NODE_COORDINATES: Record<string, { lat: number; lon: number }> = {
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

// GIS controller component that injects the pressure delta layers — Phase 6 (R13, R23)
export default function DeltaLayer() {
  const { activeScenarioResults, isDeltaActive } = useScenarioStore();
  const { activeLayers, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Handle adding, updating and removing the layer in MapLibre GL
  useEffect(() => {
    // Define the click handler with a stable reference to comply with the typing of off() (R23)
    const handleDeltaClick = (e: maplibregl.MapLayerMouseEvent) => {
      if (!e.features || e.features.length === 0) return;
      const clickedFeature = e.features[0];
      const props = clickedFeature.properties;

      console.log(`[AQUALITY] Nodo Delta clickado: ${props.id}`, props);
      
      selectElement({
        id: props.id,
        type: "nodo",
        properties: {
          id: props.id,
          type: "Junta (Delta Simulación)",
          elevation: 12.4 + (props.id.charCodeAt(2) % 5) * 0.3,
          base_demand: 1.85,
          current_pressure: props.pressure_mwc, // Show the simulated pressure
        },
      });
    };

    if (!mapInstance || !mapInstance.style || !activeScenarioResults || activeScenarioResults.length === 0) {
      // Clear the layers if it unmounts or the results are deleted
      cleanupLayers();
      return;
    }

    console.log("[AQUALITY] Sincronizando Capa Delta de resultados de simulación en mapa...");

    // 1. Build the GeoJSON collection with the pressure results of the scenario
    const features = activeScenarioResults.map((r) => {
      const coords = NODE_COORDINATES[r.node_id] || { lat: 8.8842, lon: -75.7924 };
      return {
        type: "Feature" as const,
        geometry: {
          type: "Point" as const,
          coordinates: [coords.lon, coords.lat],
        },
        properties: {
          id: r.node_id,
          pressure_delta_mwc: r.pressure_delta_mwc,
          pressure_mwc: r.pressure_mwc,
        },
      };
    });

    const geojson = {
      type: "FeatureCollection" as const,
      features,
    };

    // 2. Inject / update the GeoJSON source
    if (!mapInstance.getSource("delta-nodos")) {
      mapInstance.addSource("delta-nodos", {
        type: "geojson",
        data: geojson,
      });
    } else {
      const source = mapInstance.getSource("delta-nodos") as maplibregl.GeoJSONSource;
      if (source) source.setData(geojson);
    }

    // 3. Inject the neon halo glow layer
    if (!mapInstance.getLayer("delta-nodos-glow")) {
      mapInstance.addLayer({
        id: "delta-nodos-glow",
        type: "circle",
        source: "delta-nodos",
        paint: {
          // The radius of the glow grows with the zoom
          "circle-radius": [
            "interpolate",
            ["linear"],
            ["zoom"],
            10, 14,
            16, 28
          ],
          // 5-colour traffic light mapping for the deltas (R13)
          "circle-color": [
            "step",
            ["get", "pressure_delta_mwc"],
            "#D50000",     // < -5 mca (critical degradation - red)
            -5, "#FF6D00", // -5 to -1 mca (mild degradation - orange)
            -1, "#9E9E9E", // -1 to +1 mca (neutral - grey)
            1, "#B7D3EC",  // +1 to +5 mca (mild improvement - light green)
            5, "#8FB8DE"   // > +5 mca (significant improvement - dark green)
          ],
          "circle-opacity": 0.28,
          "circle-blur": 0.85, // High blur for a neon halo effect
        },
      });
    }

    // 4. Inject the delta node layer (solid point circle)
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
            ["get", "pressure_delta_mwc"],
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

      // Set click events on the delta nodes to open their properties
      mapInstance.on("click", "delta-nodos-circle", handleDeltaClick);

      // Change the cursor to a pointer on hover
      mapInstance.on("mouseenter", "delta-nodos-circle", () => {
        mapInstance.getCanvas().style.cursor = "pointer";
      });
      mapInstance.on("mouseleave", "delta-nodos-circle", () => {
        mapInstance.getCanvas().style.cursor = "";
      });
    }

    // Sync the initial visibility
    // eslint-disable-next-line react-hooks/immutability
    updateVisibility();

    // Cleanup
    return () => {
      cleanupLayers();
    };

    // Internal helper functions
    function cleanupLayers() {
      try {
        if (!mapInstance || !mapInstance.style) return;
        if (mapInstance.getLayer("delta-nodos-circle")) {
          // Pass the stable reference of handleDeltaClick to off()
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

  // Keep the delta visibility in sync with the scenario state and activeLayers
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

  // Re-evaluate the visibility when the activation states change
  useEffect(() => {
    updateVisibility();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDeltaActive, activeLayers, mapInstance]);

  return null; // Logic component, without a DOM representation
}
