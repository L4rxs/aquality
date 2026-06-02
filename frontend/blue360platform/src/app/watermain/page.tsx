"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";
import ShutdownMapOverlay from "@/features/watermain/ShutdownMapOverlay";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos con ssr: false para evitar errores WASM
const ShutdownPanel = dynamic(() => import("@/features/watermain/ShutdownPanel"), {
  ssr: false,
  loading: () => (
    <div className="absolute top-[70px] left-[60px] z-40 w-[400px] h-[520px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl">
      <div className="flex flex-col items-center gap-3">
        <div className="h-6 w-6 border-2 border-[#EF4444] border-t-transparent rounded-full animate-spin"></div>
        <span className="text-xs text-[#9CA3AF] font-mono">Inicializando simulación local...</span>
      </div>
    </div>
  ),
});

export default function WatermainPage() {
  const [selectedPipeId, setSelectedPipeId] = useState<string | null>(null);
  
  // Guardar los resultados calculados por el panel localmente para sincronizarlos con la capa GIS (R7, R23)
  const [analysisData, setAnalysisData] = useState<{
    valves: any[];
    affectedNodes: any[];
    GeoJSON: any;
  }>({
    valves: [],
    affectedNodes: [],
    GeoJSON: null,
  });

  const handleAnalysisUpdate = React.useCallback(
    (data: { valves: any[]; affectedNodes: any[]; GeoJSON: any }) => {
      setAnalysisData(data);
    },
    []
  );

  return (
    <div className="w-full h-full relative overflow-hidden bg-[#0A0E1A]">
      {/* 1. Lienzo del Mapa (Ocupa el 100% de la pantalla) (R15) */}
      <div className="w-full h-full">
        <HydraulicMap />
      </div>

      {/* 2. Barra de herramientas flotante superior */}
      <MapToolbar />

      {/* 3. Panel Flotante SCADA de Control Analítico (Lazy Loaded - R8) */}
      <ShutdownPanel
        selectedPipeId={selectedPipeId}
        onPipeChange={setSelectedPipeId}
        onAnalysisUpdate={handleAnalysisUpdate}
      />

      {/* 4. Controlador de Capas GIS Reactivas (Impacto de Corte) */}
      <ShutdownMapOverlay
        selectedPipeId={selectedPipeId}
        valves={analysisData.valves}
        affectedNodes={analysisData.affectedNodes}
        tuberiasGeoJSON={analysisData.GeoJSON}
      />

      {/* 5. Panel lateral derecho de atributos del nodo/tubería */}
      <PropertiesPanel />
    </div>
  );
}
