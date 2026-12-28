// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import ShutdownMapOverlay from "@/features/watermain/ShutdownMapOverlay";
import { useShutdownAnalysis } from "@/hooks/useShutdownAnalysis";
import { useRequiredNetwork } from "@/hooks/useRequiredNetwork";

// Interactive panel loaded in the client (it uses window for the printable draft)
const ShutdownPanel = dynamic(() => import("@/features/watermain/ShutdownPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={420} />,
});

// "Analizar un cierre" (F4): the analysis runs in the backend (WNTR, simulation_interactive queue)
// over the whole network; here it is only requested and shown. The map, the toolbar and the
// inspector live in AqualityShell.
export default function WatermainPage() {
  const { network, networkId } = useRequiredNetwork();
  const [selection, setSelection] = useState<{ network: number | null; pipe: string | null }>({ network: null, pipe: null });
  // Changing the network discards the pipe chosen in the previous one
  const selectedPipeId = selection.network === networkId ? selection.pipe : null;
  const setSelectedPipeId = (pipe: string) => setSelection({ network: networkId, pipe });
  const analysis = useShutdownAnalysis(selectedPipeId, networkId);

  return (
    <>
      <ShutdownPanel
        networkName={network?.name ?? null}
        isDemo={network?.is_demo ?? false}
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
