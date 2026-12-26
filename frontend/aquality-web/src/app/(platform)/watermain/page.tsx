// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import ShutdownMapOverlay from "@/features/watermain/ShutdownMapOverlay";
import { useShutdownAnalysis } from "@/hooks/useShutdownAnalysis";
import { useRequiredNetwork } from "@/hooks/useRequiredNetwork";

// Panel interactivo cargado en el cliente (usa window para el borrador imprimible)
const ShutdownPanel = dynamic(() => import("@/features/watermain/ShutdownPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={420} />,
});

// "Analizar un cierre" (F4): el análisis corre en el backend (WNTR, cola
// simulacion_interactiva) sobre la red completa; aquí solo se pide y se muestra.
// El mapa, la barra de herramientas y el inspector viven en AqualityShell.
export default function WatermainPage() {
  const { network, networkId } = useRequiredNetwork();
  const [selection, setSelection] = useState<{ network: number | null; pipe: string | null }>({ network: null, pipe: null });
  // Al cambiar de red se descarta la tubería elegida en la anterior
  const selectedPipeId = selection.network === networkId ? selection.pipe : null;
  const setSelectedPipeId = (pipe: string) => setSelection({ network: networkId, pipe });
  const analysis = useShutdownAnalysis(selectedPipeId, networkId);

  return (
    <>
      <ShutdownPanel
        networkName={network?.name ?? null}
        selectedPipeId={selectedPipeId}
        onPipeChange={setSelectedPipeId}
        phase={analysis.phase}
        progress={analysis.progress}
        error={analysis.error}
        onRetry={analysis.retry}
        result={analysis.result}
        pipes={analysis.pipes}
        pipesGeoJSON={analysis.pipesGeoJSON}
        isLoading={analysis.isLoading}
        loadError={analysis.loadError}
      />
      <ShutdownMapOverlay
        selectedPipeId={selectedPipeId}
        result={analysis.result}
        pipesGeoJSON={analysis.pipesGeoJSON}
        networkId={networkId}
      />
    </>
  );
}
