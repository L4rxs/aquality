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

// Pantalla de calibración (F6): subir la facturación, seguir la tarea,
// comparar el candidato con el modelo activo, aprobarlo con confirmación
// explícita y ver las versiones del modelo. Reemplaza el paso por /docs.
export default function CalibrationPage() {
  const { network, networkId } = useRequiredNetwork();
  const [selection, setSelection] = useState<{ network: number | null; id: number | null }>({ network: null, id: null });
  // Al cambiar de red se descarta la calibración elegida en la anterior
  const id = selection.network === networkId ? selection.id : null;
  const { data: detail } = useCalibrationDetail(id);

  return (
    <>
      <CalibrationPanel
        networkId={networkId}
        networkName={network?.name ?? null}
        selection={id}
        onSelect={(newItem) => setSelection({ network: networkId, id: newItem })}
      />
      <CalibrationMapOverlay detail={detail && detail.network.id === networkId ? detail : null} />
    </>
  );
}
