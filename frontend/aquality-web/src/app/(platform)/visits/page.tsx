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

// Preparation of field visits from the office (F12): suggestions with their reason, expected
// pressure at the visit time, printable sheet with QR, read-only link for the crew and closing with
// the change in confidence.
export default function VisitsPage() {
  const { network, networkId } = useRequiredNetwork();
  const [selection, setSelection] = useState<{ network: number | null; id: number | null }>({ network: null, id: null });
  // Changing the network discards the plan chosen in the previous one
  const id = selection.network === networkId ? selection.id : null;
  const { data: plan } = usePlan(id);
  // Preview of a new plan (suggestions and chosen points), before creating it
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
        onSelect={(id) => setSelection({ network: networkId, id })}
        onPreview={(p) => setPrevious(p ? { network: networkId, points: p } : null)}
      />
      <VisitsMapOverlay points={points} viewKey={key} />
    </>
  );
}
