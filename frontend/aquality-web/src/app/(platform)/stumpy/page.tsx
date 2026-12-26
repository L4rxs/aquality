// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import AnomalyDashboard from "@/features/stumpy/AnomalyDashboard";

// STUMPY module page (detection of transient anomalies - R13, R23). HydraulicMap, MapToolbar and
// PropertiesPanel live in AqualityShell and are never restarted. This page only adds the panel
// specific to STUMPY anomalies.
export default function StumpyPage() {
  return (
    <>
      {/* Floating STUMPY anomaly dashboard (virtualisation + ECharts Canvas) */}
      <AnomalyDashboard />
    </>
  );
}
