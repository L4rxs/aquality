// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useEffect } from "react";
import { useScenarioStore } from "@/store/scenarioStore";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import type maplibregl from "maplibre-gl";
import { deltaElement, deltaFeatures } from "./deltaFeatures";
import { useNetworkScenario } from "./useNetworkScenario";

// Without any source there is no delta (null): it is drawn as the worst drop, in red and on top
const DELTA: maplibregl.ExpressionSpecification = ["coalesce", ["get", "pressure_delta_mwc"], -1e6];

// GIS controller component that injects the pressure delta layers — Phase 6 (R13, R23)
export default function DeltaLayer() {
  const { activeScenarioResults: openResults, isDeltaActive } = useScenarioStore();
  // The results of a scenario of another network are not drawn
  const { scenario } = useNetworkScenario();
  const activeScenarioResults = scenario ? openResults : null;
  const { activeLayers, selectElement } = useMapStore();
  const { mapInstance } = useMapInstanceStore();

  // Handle adding, updating and removing the layer in MapLibre GL
  useEffect(() => {
    // Define the click handler with a stable reference to comply with the typing of off() (R23)
    const handleDeltaClick = (e: maplibregl.MapLayerMouseEvent) => {
      const id = String(e.features?.[0]?.properties?.id ?? "");
      const result = activeScenarioResults?.find((r) => r.node_id === id);
      if (result) selectElement(deltaElement(result));
    };

    if (!mapInstance || !mapInstance.style || !activeScenarioResults || activeScenarioResults.length === 0) {
      // Clear the layers if it unmounts or the results are deleted
      cleanupLayers();
      return;
    }

    // 1. Pressure results of the scenario, each one at the real location of its node
    const geojson = deltaFeatures(activeScenarioResults);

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
            DELTA,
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
        // The worst drops are drawn on top
        layout: { "circle-sort-key": ["*", -1, DELTA] },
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
            DELTA,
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
