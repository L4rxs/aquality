"use client";

import React from "react";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";
import MapTimeline from "@/features/mapa/MapTimeline";

// Página principal del Mapa Hidráulico (Cockpit GIS centralizado - R13)
export default function MapaPage() {
  return (
    <div className="w-full h-full relative overflow-hidden bg-[#0A0E1A]">
      
      {/* 1. Lienzo del Mapa (Ocupa el 100% de la pantalla) */}
      <div className="w-full h-full">
        <HydraulicMap />
      </div>

      {/* 2. Barra de herramientas flotante en la cabecera */}
      <MapToolbar />

      {/* 3. Panel lateral derecho de atributos interactivo */}
      <PropertiesPanel />

      {/* 4. Línea de Tiempo de Simulación Inferior */}
      <MapTimeline />

    </div>
  );
}
