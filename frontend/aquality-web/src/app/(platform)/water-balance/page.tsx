// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import BalanceMapOverlay from "@/features/water-balance/BalanceMapOverlay";

// REGLA R8: Carga perezosa (Lazy loading) del BalanceDashboard con ssr: false
const BalanceDashboard = dynamic(() => import("@/features/water-balance/BalanceDashboard"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// Página del Módulo de Balance Hídrico (R13, R15, R23)
// IANC de toda la red y pérdidas por tramo entre macromedidores.
// El HydraulicMap, MapToolbar y PropertiesPanel viven en AqualityShell y nunca se reinician.
export default function BalancePage() {
  return (
    <>
      {/* Tramos entre macromedidores sobre el mapa */}
      <BalanceMapOverlay />

      {/* Dashboard de Balance e IANC (Lazy Loaded - R8) */}
      <BalanceDashboard />
    </>
  );
}
