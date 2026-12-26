// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// RULE R8: lazy loading of the interactive ControlPanel with ssr: false
const ControlPanel = dynamic(() => import("@/features/remote-control/ControlPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={420} />,
});

// Virtual remote control module page (R13, R15, R23). Operates valves and pumps in the MODEL (not
// in the field) with a mandatory prior simulation. HydraulicMap, MapToolbar and PropertiesPanel
// live in AqualityShell and are never restarted.
export default function RemoteControlPage() {
  return (
    <>
      {/* Floating virtual remote control panel (lazy loaded - R8) */}
      <ControlPanel />
    </>
  );
}
