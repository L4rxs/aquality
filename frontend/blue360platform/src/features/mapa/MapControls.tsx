"use client";

import React, { useState, useEffect } from "react";
import { useMapInstanceStore } from "@/store/mapInstanceStore";
import { useMapStore } from "@/store/mapStore";
import { Compass, Maximize, Box, Globe, Plus, Minus, List } from "lucide-react";
import { toast } from "sonner";
import MapLegend from "./MapLegend";

export default function MapControls() {
  const { mapInstance } = useMapInstanceStore();
  const { activeNetworkConfig, baseMap, setBaseMap } = useMapStore();
  const [is3D, setIs3D] = useState(false);
  const [isLegendVisible, setIsLegendVisible] = useState(false);


  // Monitor pitch changes from the map to update the 3D toggle state
  useEffect(() => {
    if (!mapInstance) return;
    
    const handlePitchChange = () => {
      setIs3D(mapInstance.getPitch() > 10);
    };

    mapInstance.on("pitch", handlePitchChange);
    return () => {
      mapInstance.off("pitch", handlePitchChange);
    };
  }, [mapInstance]);

  const handleResetNorth = () => {
    if (!mapInstance) return;
    mapInstance.easeTo({ pitch: 0, bearing: 0, duration: 1000 });
    toast.success("Vista restablecida (Norte)");
  };

  const handleFitBounds = () => {
    if (!mapInstance) return;
    if (activeNetworkConfig) {
      mapInstance.flyTo({ 
        center: activeNetworkConfig.center, 
        zoom: activeNetworkConfig.zoom, 
        pitch: 0, 
        bearing: 0, 
        duration: 1500 
      });
    } else {
      // Centro geográfico aproximado por defecto (Cereté)
      mapInstance.flyTo({ 
        center: [-75.7924, 8.8842], 
        zoom: 13.0, 
        pitch: 0, 
        bearing: 0, 
        duration: 1500 
      });
    }
  };

  const handleToggle3D = () => {
    if (!mapInstance) return;
    const currentPitch = mapInstance.getPitch();
    if (currentPitch > 10) {
      mapInstance.easeTo({ pitch: 0, duration: 1000 });
    } else {
      mapInstance.easeTo({ pitch: 60, duration: 1000 });
    }
  };

  const handleToggleBasemap = () => {
    setBaseMap(baseMap === "dark" ? "satellite" : "dark");
    toast.success(
      `Capa base cambiada a: ${baseMap === "dark" ? "Satélite (Esri)" : "Dark Matter"}`
    );
  };

  const handleZoomIn = () => mapInstance?.zoomIn({ duration: 500 });
  const handleZoomOut = () => mapInstance?.zoomOut({ duration: 500 });

  const baseBtnClass = "p-1.5 rounded-md bg-[#111827]/90 border border-white/10 shadow-lg backdrop-blur-md transition-colors";
  const idleBtnClass = `${baseBtnClass} text-[#9CA3AF] hover:text-[#F9FAFB] hover:bg-white/10`;
  const activeBtnClass = `${baseBtnClass} bg-[#06B6D4]/20 border-[#06B6D4]/50 text-[#06B6D4]`;
  const iconClass = "h-4 w-4"; // Más pequeños

  console.log("[BLUE360] Renderizando MapControls", { is3D, baseMap });

  return (
    <>
      <div 
        className="absolute flex flex-col items-center gap-2 select-none"
        style={{ bottom: '140px', right: '24px', zIndex: 50 }}
      >
      
      {/* Restablecer Norte / Brújula */}
      <button
        type="button"
        onClick={handleResetNorth}
        className={idleBtnClass}
        title="Restablecer vista al Norte"
      >
        <Compass className={iconClass} />
      </button>

      {/* Encuadrar Red (Fit Bounds) */}
      <button
        type="button"
        onClick={handleFitBounds}
        className={idleBtnClass}
        title="Encuadrar toda la red hidráulica"
      >
        <Maximize className={iconClass} />
      </button>

      {/* Toggle 3D (Cubo) */}
      <button
        type="button"
        onClick={handleToggle3D}
        className={is3D ? activeBtnClass : idleBtnClass}
        title={is3D ? "Desactivar vista 3D" : "Activar vista 3D"}
      >
        <Box className={iconClass} />
      </button>

      {/* Capas Base (Satélite / Oscuro) */}
      <button
        type="button"
        onClick={handleToggleBasemap}
        className={baseMap === "satellite" ? activeBtnClass.replace("06B6D4", "10B981") : idleBtnClass}
        title={`Cambiar a mapa ${baseMap === "dark" ? "Satélite" : "Oscuro"}`}
      >
        <Globe className={iconClass} />
      </button>

      {/* Zoom In */}
      <button
        type="button"
        onClick={handleZoomIn}
        className={idleBtnClass}
        title="Acercar"
      >
        <Plus className={iconClass} />
      </button>

      {/* Zoom Out */}
      <button
        type="button"
        onClick={handleZoomOut}
        className={idleBtnClass}
        title="Alejar"
      >
        <Minus className={iconClass} />
      </button>

      {/* Toggle Simbología */}
      <button
        type="button"
        onClick={() => setIsLegendVisible(!isLegendVisible)}
        className={isLegendVisible ? activeBtnClass : idleBtnClass}
        title={isLegendVisible ? "Ocultar Simbología" : "Mostrar Simbología"}
      >
        <List className={iconClass} />
      </button>

      </div>

      {/* Leyenda del Mapa (Flotante) - Se monta como hermano para no heredar la posición absoluta del contenedor */}
      <MapLegend 
        isVisible={isLegendVisible} 
        onClose={() => setIsLegendVisible(false)} 
      />
    </>
  );
}
