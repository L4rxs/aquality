// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import BalanceMapOverlay from "@/features/water-balance/BalanceMapOverlay";

// RULE R8: lazy loading of BalanceDashboard with ssr: false
const BalanceDashboard = dynamic(() => import("@/features/water-balance/BalanceDashboard"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// Water balance module page (R13, R15, R23). Non-revenue water of the whole network and losses per
// stretch between bulk meters. HydraulicMap, MapToolbar and PropertiesPanel live in AqualityShell
// and are never restarted.
export default function BalancePage() {
  return (
    <>
      {/* Stretches between bulk meters on the map */}
      <BalanceMapOverlay />

      {/* Balance and non-revenue water dashboard (lazy loaded - R8) */}
      <BalanceDashboard />
    </>
  );
}
