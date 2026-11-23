"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import ShutdownMapOverlay from "@/features/watermain/ShutdownMapOverlay";
import { useShutdownAnalysis } from "@/hooks/useShutdownAnalysis";

// Panel interactivo cargado en el cliente (usa window para el borrador imprimible)
const ShutdownPanel = dynamic(() => import("@/features/watermain/ShutdownPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={420} />,
});

// "Analizar un cierre" (F4): el análisis corre en el backend (WNTR, cola
// simulacion_interactiva) sobre la red completa; aquí solo se pide y se muestra.
// El mapa, la barra de herramientas y el inspector viven en Blue360Shell.
export default function WatermainPage() {
  const [selectedPipeId, setSelectedPipeId] = useState<string | null>(null);
  const analisis = useShutdownAnalysis(selectedPipeId);

  return (
    <>
      <ShutdownPanel
        selectedPipeId={selectedPipeId}
        onPipeChange={setSelectedPipeId}
        fase={analisis.fase}
        error={analisis.error}
        resultado={analisis.resultado}
        tuberias={analisis.tuberias}
        tuberiasGeoJSON={analisis.tuberiasGeoJSON}
        isLoading={analisis.isLoading}
        loadError={analisis.loadError}
      />
      <ShutdownMapOverlay
        selectedPipeId={selectedPipeId}
        resultado={analisis.resultado}
        tuberiasGeoJSON={analisis.tuberiasGeoJSON}
      />
    </>
  );
}
