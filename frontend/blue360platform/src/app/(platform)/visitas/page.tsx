"use client";

import React, { useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import VisitasMapOverlay from "@/features/visitas/VisitasMapOverlay";
import { usePlan } from "@/hooks/useVisitas";
import { useRedObligatoria } from "@/hooks/useRedObligatoria";

const VisitasPanel = dynamic(() => import("@/features/visitas/VisitasPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// Preparación de visitas de campo desde la oficina (F12): sugerencias con su
// porqué, presión esperada a la hora de la visita, hoja imprimible con QR,
// enlace de solo lectura para la cuadrilla y cierre con el cambio de confianza.
export default function VisitasPage() {
  const { red, redId } = useRedObligatoria();
  const [seleccion, setSeleccion] = useState<{ red: number | null; id: number | null }>({ red: null, id: null });
  // Al cambiar de red se descarta el plan elegido en la anterior
  const id = seleccion.red === redId ? seleccion.id : null;
  const { data: plan } = usePlan(id);

  return (
    <>
      <VisitasPanel
        redId={redId}
        redNombre={red?.nombre ?? null}
        seleccion={id}
        onSeleccion={(nuevo) => setSeleccion({ red: redId, id: nuevo })}
      />
      <VisitasMapOverlay plan={plan && plan.red.id === redId ? plan : null} />
    </>
  );
}
