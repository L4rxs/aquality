"use client";

import React, { useEffect, useRef } from "react";
import { motion, AnimatePresence } from "framer-motion";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useAnomalias } from "@/hooks/useAnomalias";
import { useEstadoRed } from "@/hooks/useEstadoRed";
import { useScenarioStore } from "@/store/scenarioStore";
import { useAnomaliesLayer } from "./hooks/useAnomaliesLayer";
import { generateMapIcons } from "@/lib/maplibre/iconGenerator";
import {
  nodosSourceSpec,
  tuberiasSourceSpec,
  tuberiasCasingLayerSpec,
  tuberiasCoreLayerSpec,
  tuberiasInnerLayerSpec,
  nodosHaloLayerSpec,
  nodosJunctionLayerSpec,
  nodosSymbolLayerSpec,
  nodosIconLayerSpec,
} from "@/lib/maplibre/styles";
import MapControls from "./MapControls";

export default function HydraulicMap() {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const hoveredFeatureId = useRef<{ id: string | number; source: string; sourceLayer: string } | null>(null);
  const selectedFeatureId = useRef<{ id: string | number; source: string; sourceLayer: string } | null>(null);

  const { setCursorCoords, setMapZoom } = useUIStore();
  const { mapInstance, setMapInstance } = useMapInstanceStore();
  const { activeLayers, selectElement, selectedElement, baseMap, selectedNetworkId, activeNetworkConfig } = useMapStore();
  
  const [layersLoaded, setLayersLoaded] = React.useState(false);

  // Consultar anomalías hidráulicas activas
  const { data: anomalias } = useAnomalias(selectedNetworkId || 1);

  // Estado de la red en la fecha/hora del calendario (histórico o pronóstico)
  const { simulationDate, simulationHour } = useScenarioStore();
  const { data: estadoRed } = useEstadoRed(selectedNetworkId || 1, simulationDate, simulationHour);

  // Hook especializado para la capa dinámica de anomalías interactiva (SRP)
  useAnomaliesLayer(mapInstance, anomalias, estadoRed);

  useEffect(() => {
    if (!mapContainerRef.current) return;

    const map = new maplibregl.Map({
      container: mapContainerRef.current,
      style: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
      center: activeNetworkConfig?.center || [-75.7924, 8.8842],
      zoom: activeNetworkConfig?.zoom || 15.0,
      maxZoom: 16.0,
      pitch: 60,
      bearing: 0,
      pitchWithRotate: true,
      preserveDrawingBuffer: true,
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    } as any);

    const setupCustomLayers = async () => {
      if (!map.getSource("nodos") && map.isStyleLoaded()) {
        // Generar iconos Lucide -> Canvas en tiempo de ejecución
        await generateMapIcons(map);

        if (map.getSource("nodos")) return; // Evitar condición de carrera post-await

        // Inyectar fuentes vectoriales
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        map.addSource("nodos", { ...nodosSourceSpec, promoteId: "id" } as any);
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        map.addSource("tuberias", { ...tuberiasSourceSpec, promoteId: "id" } as any);

        // Helper para inyectar filtro inicial en el nacimiento de la capa
        const initialNetworkId = useMapStore.getState().selectedNetworkId;
        const initialNetworkFilter = initialNetworkId !== null 
          ? ["==", ["to-number", ["get", "municipio_id"]], initialNetworkId] 
          : null;

        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const addLayerWithFilter = (layerSpec: any, baseFilter?: any[]) => {
          let filterToApply = baseFilter || null;
          if (initialNetworkFilter) {
             filterToApply = filterToApply ? ["all", filterToApply, initialNetworkFilter] : initialNetworkFilter;
          }
          if (filterToApply) {
             map.addLayer({ ...layerSpec, filter: filterToApply });
          } else {
             map.addLayer(layerSpec);
          }
        };

        // Orden estricto de capas con filtros inyectados
        addLayerWithFilter(tuberiasCasingLayerSpec);
        addLayerWithFilter(tuberiasCoreLayerSpec);
        addLayerWithFilter(tuberiasInnerLayerSpec);
        addLayerWithFilter(nodosHaloLayerSpec);
        addLayerWithFilter(nodosJunctionLayerSpec, [
           "==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
        ]);
        addLayerWithFilter(nodosSymbolLayerSpec, [
           "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
        ]);
        addLayerWithFilter(nodosIconLayerSpec, [
           "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
        ]);

        // Restaurar estado de visibilidad actual
        const currentActiveLayers = useMapStore.getState().activeLayers;
        const toggleLayers = (layersList: string[], isVisible: boolean) => {
          layersList.forEach(id => {
            try {
              if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", isVisible ? "visible" : "none");
            // eslint-disable-next-line @typescript-eslint/no-unused-vars
            } catch (e) {}
          });
        };
        toggleLayers(["nodos-halo-layer", "nodos-junction-layer", "nodos-symbol-layer", "nodos-icon-layer"], currentActiveLayers.includes("nodos"));
        toggleLayers(["tuberias-casing-layer", "tuberias-core-layer", "tuberias-inner-layer"], currentActiveLayers.includes("tuberias"));
        
        // Disparar renderizado dependiente de capas
        setLayersLoaded(true);
      }
    };

    map.on("styledata", setupCustomLayers);

    map.on("load", () => {
      setupCustomLayers(); // Asegurar que se carguen en el montaje inicial
      setMapInstance(map);
      setMapZoom(map.getZoom());
    });

    map.on("zoom", () => setMapZoom(map.getZoom()));
    map.on("mousemove", (e) => setCursorCoords({ lat: e.lngLat.lat, lon: e.lngLat.lng }));
    map.on("mouseleave", () => setCursorCoords(null));

    // Capas interactivas
    const interactiveLayers = ["tuberias-casing-layer", "nodos-junction-layer", "nodos-symbol-layer"];

    interactiveLayers.forEach((layer) => {
      // HOVER IN
      map.on("mousemove", layer, (e) => {
        if (e.features && e.features.length > 0) {
          map.getCanvas().style.cursor = "pointer";
          const feature = e.features[0];

          if (hoveredFeatureId.current && hoveredFeatureId.current.id !== feature.id) {
            map.setFeatureState(hoveredFeatureId.current, { hover: false });
          }

          if (feature.id) {
            hoveredFeatureId.current = { id: feature.id, source: feature.source, sourceLayer: feature.sourceLayer || "" };
            map.setFeatureState(hoveredFeatureId.current, { hover: true });
          }
        }
      });

      // HOVER OUT
      map.on("mouseleave", layer, () => {
        map.getCanvas().style.cursor = "";
        if (hoveredFeatureId.current) {
          map.setFeatureState(hoveredFeatureId.current, { hover: false });
          hoveredFeatureId.current = null;
        }
      });
    });

    // CLICK (Selección)
    map.on("click", (e) => {
      const features = map.queryRenderedFeatures(e.point, { layers: interactiveLayers });

      if (features.length > 0) {
        const feature = features[0];
        
        // Limpiar selección previa visualmente
        if (selectedFeatureId.current) {
          map.setFeatureState(selectedFeatureId.current, { selected: false });
        }

        // Marcar nueva selección visualmente
        if (feature.id) {
          selectedFeatureId.current = { id: feature.id, source: feature.source, sourceLayer: feature.sourceLayer || "" };
          map.setFeatureState(selectedFeatureId.current, { selected: true });
        }

        const type = feature.layer.id.includes("nodos") ? "nodo" : "tuberia";
        selectElement({
          id: feature.properties.id?.toString() || feature.id?.toString(),
          type,
          properties: feature.properties,
        });
      } else {
        if (selectedFeatureId.current) {
          map.setFeatureState(selectedFeatureId.current, { selected: false });
          selectedFeatureId.current = null;
        }
        selectElement(null);
      }
    });

    return () => {
      map.remove();
      setMapInstance(null);
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setCursorCoords, setMapZoom, setMapInstance, selectElement]);

  // Si se limpia el selectedElement desde la UI (ej. cerrando el panel), quitamos el FeatureState
  useEffect(() => {
    if (!selectedElement && mapInstance && selectedFeatureId.current) {
      mapInstance.setFeatureState(selectedFeatureId.current, { selected: false });
      selectedFeatureId.current = null;
    }
  }, [selectedElement, mapInstance]);

  // Manejar el toggle manual de capas desde el store
  useEffect(() => {
    if (!mapInstance || !mapInstance.isStyleLoaded()) return;

    const showNodos = activeLayers.includes("nodos");
    const showTuberias = activeLayers.includes("tuberias");

    const toggleLayers = (layersList: string[], isVisible: boolean) => {
      layersList.forEach(id => {
        try {
          if (mapInstance.getLayer(id)) {
            mapInstance.setLayoutProperty(id, "visibility", isVisible ? "visible" : "none");
          }
        // eslint-disable-next-line @typescript-eslint/no-unused-vars
        } catch (e) {
          // Ignorar error si el estilo está transicionando y no hay estilo cargado aún
        }
      });
    };

    toggleLayers(["nodos-halo-layer", "nodos-junction-layer", "nodos-symbol-layer", "nodos-icon-layer"], showNodos);
    toggleLayers(["tuberias-casing-layer", "tuberias-core-layer", "tuberias-inner-layer"], showTuberias);
  }, [activeLayers, mapInstance]);

  // Manejar el filtrado por red (municipio_id)
  useEffect(() => {
    if (!mapInstance || !mapInstance.isStyleLoaded()) return;

    try {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const applyNetworkFilter = (layerId: string, baseFilter?: any[]) => {
        if (!mapInstance.getLayer(layerId)) return;
        
        if (selectedNetworkId === null) {
          // Restaurar filtro base si existe
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          mapInstance.setFilter(layerId, (baseFilter as any) || null);
        } else {
          // Combinar filtro base con el filtro de municipio asegurando casteo a número
          const networkFilter = ["==", ["to-number", ["get", "municipio_id"]], selectedNetworkId];
          if (baseFilter) {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            mapInstance.setFilter(layerId, ["all", baseFilter, networkFilter] as any);
          } else {
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            mapInstance.setFilter(layerId, networkFilter as any);
          }
        }
      };

      // Actualizar filtros dinámicos (Simulación de anomalías/fugas)
      const activeLayer = mapInstance.getLayer("nodos-point");
      if (activeLayer) {
        const networkFilter = selectedNetworkId !== null ? ["==", ["get", "state"], "alert"] : null;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        mapInstance.setFilter("nodos-point", networkFilter as any);
        
        // Aplicar estilo resaltado
        mapInstance.setPaintProperty(
          "nodos-point",
          "circle-color",
          selectedNetworkId !== null 
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            ? (["match", ["get", "state"], "alert", "#EF4444", "#3B82F6"] as any)
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            : (["match", ["get", "type"], "Tank", "#10B981", "Reservoir", "#06B6D4", "Junction", "#3B82F6", "#8B5CF6"] as any)
        );
      }

      // Aplicar a capas
      applyNetworkFilter("tuberias-casing-layer");
      applyNetworkFilter("tuberias-core-layer");
      applyNetworkFilter("tuberias-inner-layer");
      applyNetworkFilter("nodos-halo-layer");
      applyNetworkFilter("nodos-junction-layer", [
        "==", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      applyNetworkFilter("nodos-symbol-layer", [
        "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);
      applyNetworkFilter("nodos-icon-layer", [
        "!=", ["downcase", ["coalesce", ["get", "tipo"], ["get", "type"], "junction"]], "junction"
      ]);

      // Mover la cámara dinámicamente según la configuración de la red actual (Multi-tenancy)
      if (activeNetworkConfig) {
        mapInstance.flyTo({ center: activeNetworkConfig.center, zoom: activeNetworkConfig.zoom, duration: 1500 });
      }

    } catch (err) {
      console.error("[BLUE360] Error aplicando filtro de red:", err);
    }
  }, [selectedNetworkId, activeNetworkConfig, mapInstance, layersLoaded]);

  // Manejar cambio de mapa base
  useEffect(() => {
    if (!mapInstance) return;
    
    const DARK_STYLE = "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json";
    const SATELLITE_STYLE = {
      version: 8,
      sources: {
        "esri-satellite": {
          type: "raster",
          tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
          tileSize: 256,
          attribution: "Tiles &copy; Esri"
        }
      },
      layers: [
        {
          id: "satellite-layer",
          type: "raster",
          source: "esri-satellite",
          minzoom: 0,
          maxzoom: 22
        }
      ]
    };

    mapInstance.setStyle(baseMap === "satellite" ? (SATELLITE_STYLE as maplibregl.StyleSpecification) : DARK_STYLE);
  }, [baseMap, mapInstance]);

  return (
    <div className="w-full h-full relative">
      <div ref={mapContainerRef} className="w-full h-full" />
      <MapControls />

      {/* ── PANTALLA DE CARGA DEL GEMELO DIGITAL ── */}
      <AnimatePresence>
        {!layersLoaded && (
          <motion.div
            initial={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.8, ease: "easeInOut" }}
            className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-[#0A0E1A] backdrop-blur-md"
          >
            <div className="relative flex flex-col items-center">
              <motion.div
                animate={{
                  filter: [
                    "drop-shadow(0 0 10px rgba(6,182,212,0.2))",
                    "drop-shadow(0 0 25px rgba(6,182,212,0.8))",
                    "drop-shadow(0 0 10px rgba(6,182,212,0.2))"
                  ]
                }}
                transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
              >
                <svg viewBox="0 0 32 32" fill="none" className="rotate-90 scale-x-125 w-24 h-24 mb-6">
                  <path d="M 10 2 C 20 12, 20 20, 10 30" stroke="#0284c7" strokeWidth="4" strokeLinecap="round" />
                  <path d="M 22 2 C 12 12, 12 20, 22 30" stroke="#06b6d4" strokeWidth="4" strokeLinecap="round" />
                </svg>
              </motion.div>
              
              <h2 className="text-xl font-bold tracking-[0.15em] text-white mb-6">AQUALITY</h2>
              
              <div className="flex items-center gap-3">
                <svg className="animate-spin h-5 w-5 text-[#06B6D4]" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
                </svg>
                <p className="text-sm text-[#06B6D4] font-medium tracking-wide">Inicializando Gemelo Digital...</p>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
