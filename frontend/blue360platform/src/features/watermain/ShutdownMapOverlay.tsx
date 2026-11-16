"use client";

// eslint-disable-next-line @typescript-eslint/no-unused-vars
import React, { useEffect } from "react";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { VirtualValve, AffectedNode } from "@/lib/watermain/shutdownAnalysis";
import maplibregl from "maplibre-gl";

type ShutdownMapOverlayProps = {
  selectedPipeId: string | null;
  valves: VirtualValve[];
  affectedNodes: AffectedNode[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  tuberiasGeoJSON: any;
};

export default function ShutdownMapOverlay({
  selectedPipeId,
  valves,
  affectedNodes,
  tuberiasGeoJSON,
}: ShutdownMapOverlayProps) {
  const { mapInstance } = useMapInstanceStore();
  const { selectElement } = useMapStore();

  useEffect(() => {
    // Definir click handler estable
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const handleValveClick = (e: any) => {
      if (!e.features || e.features.length === 0) return;
      const props = e.features[0].properties;

      console.log(`[BLUE360] Válvula virtual clickada: ${props.id}`, props);

      // Abrir PropertiesPanel
      selectElement({
        id: props.id,
        type: "nodo",
        properties: {
          id: props.id,
          tipo: `Válvula de Aislamiento Virtual (Burst ${selectedPipeId})`,
          elevacion: 14.5,
          demanda_base: 0.0,
          presion_actual: props.confirmado ? "Cerrada (Maniobra planificada)" : "Abierta (Espera cierre)",
        },
      });
    };

    if (!mapInstance || !mapInstance.style || !selectedPipeId || valves.length === 0) {
      cleanupLayers();
      return;
    }

    console.log("[BLUE360] Sincronizando Capas de Impacto de Cierre en mapa MVT...");

    // 1. Empaquetar todo el dataset en un GeoJSON dinámico único (R23)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const features: any[] = [];

    // 1.1 Tubería aislada (burst)
    if (tuberiasGeoJSON) {
      const pipeFeature = tuberiasGeoJSON.features?.find(
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (f: any) => f.properties?.id === selectedPipeId
      );
      if (pipeFeature) {
        features.push({
          type: "Feature",
          geometry: pipeFeature.geometry,
          properties: {
            id: selectedPipeId,
            role: "isolated-pipe",
          },
        });
      }
    }

    // 1.2 Válvulas de aislamiento
    valves.forEach((v) => {
      features.push({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [v.lon, v.lat],
        },
        properties: {
          id: v.id,
          role: "valve",
          confirmado: v.confirmado ? 1 : 0,
          nodoId: v.nodoId,
        },
      });
    });

    // 1.3 Nodos afectados y críticos
    affectedNodes.forEach((n) => {
      // Filtrar estables para no sobrecargar el mapa GIS
      if (n.tipo === "estable") return;

      features.push({
        type: "Feature",
        geometry: {
          type: "Point",
          coordinates: [n.lon, n.lat],
        },
        properties: {
          id: n.id,
          role: "node",
          nodeType: n.tipo, // "afectado" | "critico"
          presionBase: n.presionBase,
          presionShutdown: n.presionShutdown,
          delta: n.delta,
        },
      });
    });

    const geojson = {
      type: "FeatureCollection" as const,
      features,
    };

    try {
      // 2. Inyectar/Actualizar la fuente GeoJSON en MapLibre
      if (!mapInstance.getSource("shutdown-source")) {
        mapInstance.addSource("shutdown-source", {
          type: "geojson",
          data: geojson,
        });
      } else {
        const source = mapInstance.getSource("shutdown-source") as maplibregl.GeoJSONSource;
        if (source) source.setData(geojson);
      }

      // 3. Crear Capa: Tubería Aislada (Roja brillante - 8px)
      if (!mapInstance.getLayer("shutdown-pipe-layer")) {
        mapInstance.addLayer({
          id: "shutdown-pipe-layer",
          type: "line",
          source: "shutdown-source",
          filter: ["==", ["get", "role"], "isolated-pipe"],
          paint: {
            "line-color": "#FF4D4D",
            "line-width": 8.0,
            "line-opacity": 0.85,
          },
        });
      }

      // 4. Crear Capa: Resplandor Aura Neón de Válvulas
      if (!mapInstance.getLayer("shutdown-valves-glow-layer")) {
        mapInstance.addLayer({
          id: "shutdown-valves-glow-layer",
          type: "circle",
          source: "shutdown-source",
          filter: ["==", ["get", "role"], "valve"],
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              10, 12,
              16, 24
            ],
            "circle-color": [
              "case",
              ["==", ["get", "confirmado"], 1],
              "#A8AFB7", // Verde (Cerrado/Confirmado)
              "#F2B233"  // Ámbar (Pendiente)
            ],
            "circle-opacity": 0.35,
            "circle-blur": 0.8,
          },
        });
      }

      // 5. Crear Capa: Válvulas Virtuales de Aislamiento
      if (!mapInstance.getLayer("shutdown-valves-layer")) {
        mapInstance.addLayer({
          id: "shutdown-valves-layer",
          type: "circle",
          source: "shutdown-source",
          filter: ["==", ["get", "role"], "valve"],
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              10, 6,
              16, 11
            ],
            "circle-color": [
              "case",
              ["==", ["get", "confirmado"], 1],
              "#A8AFB7",
              "#F2B233"
            ],
            "circle-stroke-width": 2.5,
            "circle-stroke-color": "#FFFFFF",
            "circle-opacity": 0.95,
          },
        });

        // Configurar eventos interactivos
        mapInstance.on("click", "shutdown-valves-layer", handleValveClick);
        mapInstance.on("mouseenter", "shutdown-valves-layer", () => {
          mapInstance.getCanvas().style.cursor = "pointer";
        });
        mapInstance.on("mouseleave", "shutdown-valves-layer", () => {
          mapInstance.getCanvas().style.cursor = "";
        });
      }

      // 6. Crear Capa: Resplandor Neon Nodos Críticos (Rojo oscuro pulse)
      if (!mapInstance.getLayer("shutdown-nodes-pulse-layer")) {
        mapInstance.addLayer({
          id: "shutdown-nodes-pulse-layer",
          type: "circle",
          source: "shutdown-source",
          filter: [
            "all",
            ["==", ["get", "role"], "node"],
            ["==", ["get", "nodeType"], "critico"]
          ],
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              10, 10,
              16, 20
            ],
            "circle-color": "#FF4D4D",
            "circle-opacity": 0.28,
            "circle-blur": 0.8,
          },
        });
      }

      // 7. Crear Capa: Nodos sin servicio / afectados
      if (!mapInstance.getLayer("shutdown-nodes-layer")) {
        mapInstance.addLayer({
          id: "shutdown-nodes-layer",
          type: "circle",
          source: "shutdown-source",
          filter: [
            "all",
            ["==", ["get", "role"], "node"],
            ["==", ["get", "nodeType"], "afectado"]
          ],
          paint: {
            "circle-radius": [
              "interpolate",
              ["linear"],
              ["zoom"],
              10, 5,
              16, 9
            ],
            "circle-color": "#FF4D4D",
            "circle-stroke-width": 1.5,
            "circle-stroke-color": "#FFFFFF",
            "circle-opacity": 0.95,
          },
        });
      }

    } catch (err) {
      console.warn("[BLUE360] Error inyectando capas GIS en MapLibre:", err);
    }

    return () => {
      cleanupLayers();
    };

    // FUNCIÓN DE LIMPIEZA DE CAPAS DEFENSIVA (TRY-CATCH - R13, R23)
    function cleanupLayers() {
      try {
        if (!mapInstance || !mapInstance.style) return;

        if (mapInstance.getLayer("shutdown-valves-layer")) {
          mapInstance.off("click", "shutdown-valves-layer", handleValveClick);
          mapInstance.removeLayer("shutdown-valves-layer");
        }
        if (mapInstance.getLayer("shutdown-valves-glow-layer")) mapInstance.removeLayer("shutdown-valves-glow-layer");
        if (mapInstance.getLayer("shutdown-pipe-layer")) mapInstance.removeLayer("shutdown-pipe-layer");
        if (mapInstance.getLayer("shutdown-nodes-pulse-layer")) mapInstance.removeLayer("shutdown-nodes-pulse-layer");
        if (mapInstance.getLayer("shutdown-nodes-layer")) mapInstance.removeLayer("shutdown-nodes-layer");

        if (mapInstance.getSource("shutdown-source")) {
          mapInstance.removeSource("shutdown-source");
        }
        console.log("[BLUE360] Capas GIS de Watermain Shutdown removidas limpiamente.");
      } catch (err) {
        console.warn("[BLUE360] Ignorando error menor en remoción de capas (mapa desmontándose):", err);
      }
    }
  }, [mapInstance, selectedPipeId, valves, affectedNodes, tuberiasGeoJSON, selectElement]);

  return null; // Componente lógico, sin representación DOM
}
