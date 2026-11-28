// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import VisitasMapOverlay, { type PuntoMapa } from "@/features/visitas/VisitasMapOverlay";
import { ANCHO_PANEL_VISITAS } from "@/features/visitas/medidas";
import { usePlan } from "@/hooks/useVisitas";
import { useRedObligatoria } from "@/hooks/useRedObligatoria";

const VisitasPanel = dynamic(() => import("@/features/visitas/VisitasPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={ANCHO_PANEL_VISITAS} />,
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
  // Vista previa de un plan nuevo (sugerencias y elegidos), antes de crearlo
  const [previa, setPrevia] = useState<{ red: number | null; puntos: PuntoMapa[] } | null>(null);
  const planDeLaRed = plan && plan.red.id === redId ? plan : null;

  const { puntos, clave } = useMemo(() => {
    if (previa && previa.red === redId) return { puntos: previa.puntos, clave: `previa-${redId}` };
    if (planDeLaRed) return { puntos: planDeLaRed.puntos as PuntoMapa[], clave: `plan-${planDeLaRed.id}` };
    return { puntos: null, clave: null };
  }, [previa, planDeLaRed, redId]);

  return (
    <>
      <VisitasPanel
        redId={redId}
        redNombre={red?.nombre ?? null}
        seleccion={id}
        onSeleccion={(nuevo) => setSeleccion({ red: redId, id: nuevo })}
        onVistaPrevia={(p) => setPrevia(p ? { red: redId, puntos: p } : null)}
      />
      <VisitasMapOverlay puntos={puntos} clave={clave} />
    </>
  );
}
