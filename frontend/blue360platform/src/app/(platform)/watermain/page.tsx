"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import ShutdownMapOverlay from "@/features/watermain/ShutdownMapOverlay";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos con ssr: false para evitar errores WASM
const ShutdownPanel = dynamic(() => import("@/features/watermain/ShutdownPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={400} />,
});

// Página del Módulo Watermain Shutdown (R13, R23)
// El HydraulicMap, MapToolbar y PropertiesPanel viven en Blue360Shell y nunca se reinician.
export default function WatermainPage() {
  const [selectedPipeId, setSelectedPipeId] = useState<string | null>(null);

  // Guardar los resultados calculados por el panel localmente para sincronizarlos con la capa GIS (R7, R23)
  const [analysisData, setAnalysisData] = useState<{
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    valves: any[];
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    affectedNodes: any[];
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    GeoJSON: any;
  }>({
    valves: [],
    affectedNodes: [],
    GeoJSON: null,
  });

  const handleAnalysisUpdate = React.useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (data: { valves: any[]; affectedNodes: any[]; GeoJSON: any }) => {
      setAnalysisData(data);
    },
    []
  );

  return (
    <>
      {/* Panel Flotante SCADA de Control Analítico (Lazy Loaded - R8) */}
      <ShutdownPanel
        selectedPipeId={selectedPipeId}
        onPipeChange={setSelectedPipeId}
        onAnalysisUpdate={handleAnalysisUpdate}
      />

      {/* Controlador de Capas GIS Reactivas (Impacto de Corte) */}
      <ShutdownMapOverlay
        selectedPipeId={selectedPipeId}
        valves={analysisData.valves}
        affectedNodes={analysisData.affectedNodes}
        tuberiasGeoJSON={analysisData.GeoJSON}
      />
    </>
  );
}
