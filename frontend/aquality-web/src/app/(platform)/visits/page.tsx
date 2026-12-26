// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import VisitsMapOverlay, { type MapPoint } from "@/features/visits/VisitsMapOverlay";
import { VISIT_PANEL_WIDTH } from "@/features/visits/measures";
import { usePlan } from "@/hooks/useVisits";
import { useRequiredNetwork } from "@/hooks/useRequiredNetwork";

const VisitsPanel = dynamic(() => import("@/features/visits/VisitsPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={VISIT_PANEL_WIDTH} />,
});

// Preparación de visitas de campo desde la oficina (F12): sugerencias con su
// porqué, presión esperada a la hora de la visita, hoja imprimible con QR,
// enlace de solo lectura para la cuadrilla y cierre con el cambio de confianza.
export default function VisitsPage() {
  const { network, networkId } = useRequiredNetwork();
  const [selection, setSelection] = useState<{ network: number | null; id: number | null }>({ network: null, id: null });
  // Al cambiar de red se descarta el plan elegido en la anterior
  const id = selection.network === networkId ? selection.id : null;
  const { data: plan } = usePlan(id);
  // Vista previa de un plan nuevo (sugerencias y elegidos), antes de crearlo
  const [previous, setPrevious] = useState<{ network: number | null; points: MapPoint[] } | null>(null);
  const networkPlan = plan && plan.network.id === networkId ? plan : null;

  const { points, key } = useMemo(() => {
    if (previous && previous.network === networkId) return { points: previous.points, key: `previa-${networkId}` };
    if (networkPlan) return { points: networkPlan.points as MapPoint[], key: `plan-${networkPlan.id}` };
    return { points: null, key: null };
  }, [previous, networkPlan, networkId]);

  return (
    <>
      <VisitsPanel
        networkId={networkId}
        networkName={network?.name ?? null}
        selection={id}
        onSelect={(newItem) => setSelection({ network: networkId, id: newItem })}
        onPreview={(p) => setPrevious(p ? { network: networkId, points: p } : null)}
      />
      <VisitsMapOverlay points={points} key={key} />
    </>
  );
}
