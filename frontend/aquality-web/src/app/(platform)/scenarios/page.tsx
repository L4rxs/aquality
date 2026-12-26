// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import DeltaLayer from "@/features/scenarios/DeltaLayer";

// RULE R8: lazy loading of heavy interactive components
const ScenarioBuilder = dynamic(() => import("@/features/scenarios/ScenarioBuilder"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={360} />,
});

const ComparisonView = dynamic(() => import("@/features/scenarios/ComparisonView"), {
  ssr: false,
});

// What-If module page: scenario building and delta layers (R13, R23). HydraulicMap, MapToolbar and
// PropertiesPanel live in AqualityShell and are never restarted.
export default function ScenariosPage() {
  return (
    <>
      {/* GIS controller of the delta layer (injects circles and neon halos dynamically) */}
      <DeltaLayer />

      {/* Floating What-If panel: builder of scenarios and modifications */}
      <ScenarioBuilder />

      {/* Floating results panel: comparison and delta activation (appears on completion) */}
      <ComparisonView />
    </>
  );
}
