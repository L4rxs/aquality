// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import CalibrationMapOverlay from "@/features/calibrations/CalibrationMapOverlay";
import { useCalibrationDetail } from "@/hooks/useCalibrations";
import { useRequiredNetwork } from "@/hooks/useRequiredNetwork";

const CalibrationPanel = dynamic(() => import("@/features/calibrations/CalibrationPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={460} />,
});

// Calibration screen (F6): upload the billing data, follow the task, compare the candidate with the
// active model, approve it with explicit confirmation and see the model versions. It replaces the
// step through /docs.
export default function CalibrationPage() {
  const { network, networkId } = useRequiredNetwork();
  const [selection, setSelection] = useState<{ network: number | null; id: number | null }>({ network: null, id: null });
  // Changing the network discards the calibration chosen in the previous one
  const id = selection.network === networkId ? selection.id : null;
  const { data: detail } = useCalibrationDetail(id);

  return (
    <>
      <CalibrationPanel
        networkId={networkId}
        networkName={network?.name ?? null}
        selection={id}
        onSelect={(id) => setSelection({ network: networkId, id })}
      />
      <CalibrationMapOverlay detail={detail && detail.network.id === networkId ? detail : null} />
    </>
  );
}
