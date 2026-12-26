// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// RULE R8: lazy loading of heavy interactive components
const ForecastPanel = dynamic(() => import("@/features/nhits/ForecastPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// N-HiTS module page (demand forecasting with deep neural networks - R13, R23). HydraulicMap,
// MapToolbar and PropertiesPanel live in AqualityShell and are never restarted.
export default function NhitsPage() {
  return (
    <>
      {/* Floating N-HiTS flow forecast panel (lazy loaded) */}
      <ForecastPanel />
    </>
  );
}
