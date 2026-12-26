// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import CalibracionMapOverlay from "@/features/calibrations/CalibrationMapOverlay";
import { useDetalleCalibracion } from "@/hooks/useCalibrations";
import { useRedObligatoria } from "@/hooks/useRequiredNetwork";

const CalibracionPanel = dynamic(() => import("@/features/calibrations/CalibrationPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={460} />,
});

// Pantalla de calibración (F6): subir la facturación, seguir la tarea,
// comparar el candidato con el modelo activo, aprobarlo con confirmación
// explícita y ver las versiones del modelo. Reemplaza el paso por /docs.
export default function CalibracionPage() {
  const { red, redId } = useRedObligatoria();
  const [seleccion, setSeleccion] = useState<{ red: number | null; id: number | null }>({ red: null, id: null });
  // Al cambiar de red se descarta la calibración elegida en la anterior
  const id = seleccion.red === redId ? seleccion.id : null;
  const { data: detalle } = useDetalleCalibracion(id);

  return (
    <>
      <CalibracionPanel
        redId={redId}
        redNombre={red?.nombre ?? null}
        seleccion={id}
        onSeleccion={(nuevo) => setSeleccion({ red: redId, id: nuevo })}
      />
      <CalibracionMapOverlay detalle={detalle && detalle.red.id === redId ? detalle : null} />
    </>
  );
}
