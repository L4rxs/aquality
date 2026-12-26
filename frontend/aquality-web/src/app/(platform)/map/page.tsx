// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import MapTimeline from "@/features/map/MapTimeline";
import MapAlarmPanel from "@/features/map/MapAlarmPanel";
import SectorMapLayer from "@/features/map/SectorMapLayer";

// Map view. The map, its controls and the inspector live in AqualityShell and are not restarted
// when the module changes. This page adds its own panels: alarms and timeline.
export default function MapPage() {
  return (
    <>
      <MapAlarmPanel />
      <MapTimeline />
      <SectorMapLayer />
    </>
  );
}
