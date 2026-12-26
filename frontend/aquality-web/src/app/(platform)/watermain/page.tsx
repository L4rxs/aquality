// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import ShutdownMapOverlay from "@/features/watermain/ShutdownMapOverlay";
import { useShutdownAnalysis } from "@/hooks/useShutdownAnalysis";
import { useRedObligatoria } from "@/hooks/useRequiredNetwork";

// Panel interactivo cargado en el cliente (usa window para el borrador imprimible)
const ShutdownPanel = dynamic(() => import("@/features/watermain/ShutdownPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={420} />,
});

// "Analizar un cierre" (F4): el análisis corre en el backend (WNTR, cola
// simulacion_interactiva) sobre la red completa; aquí solo se pide y se muestra.
// El mapa, la barra de herramientas y el inspector viven en AqualityShell.
export default function WatermainPage() {
  const { red, redId } = useRedObligatoria();
  const [seleccion, setSeleccion] = useState<{ red: number | null; tubo: string | null }>({ red: null, tubo: null });
  // Al cambiar de red se descarta la tubería elegida en la anterior
  const selectedPipeId = seleccion.red === redId ? seleccion.tubo : null;
  const setSelectedPipeId = (tubo: string) => setSeleccion({ red: redId, tubo });
  const analisis = useShutdownAnalysis(selectedPipeId, redId);

  return (
    <>
      <ShutdownPanel
        redNombre={red?.nombre ?? null}
        selectedPipeId={selectedPipeId}
        onPipeChange={setSelectedPipeId}
        fase={analisis.fase}
        progreso={analisis.progreso}
        error={analisis.error}
        onReintentar={analisis.reintentar}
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
        redId={redId}
      />
    </>
  );
}
