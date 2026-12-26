// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import QualityMapOverlay from "@/features/quality/QualityMapOverlay";

// RULE R8: lazy loading of QualityDashboard with ssr: false
const QualityDashboard = dynamic(() => import("@/features/quality/QualityDashboard"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// Water quality monitoring module page (R13, R15, R23). Shows residual chlorine and water age with
// neon halos over the distribution nodes. HydraulicMap, MapToolbar and PropertiesPanel live in
// AqualityShell and are never restarted.
export default function QualityPage() {
  return (
    <>
      {/* GIS logic controller: injects the pulsing quality circles */}
      <QualityMapOverlay />

      {/* Water quality dashboard (lazy loaded - R8) */}
      <QualityDashboard />
    </>
  );
}
