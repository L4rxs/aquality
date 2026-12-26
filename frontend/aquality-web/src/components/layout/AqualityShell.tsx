// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import TopBar from "./TopBar";
import MapAttribution from "./MapAttribution";
import MapReadout from "./MapReadout";
import HydraulicMap from "@/features/map/HydraulicMap";
import PropertiesPanel from "@/features/map/PropertiesPanel";
import { NetworksMapSync } from "@/hooks/useNetworks";
import ConfidenceMapLayer from "@/features/confidence/ConfidenceMapLayer";
import ConfidenceLegend from "@/features/confidence/ConfidenceLegend";

type AqualityShellProps = {
  children: React.ReactNode;
};

// Main shell of the platform (R13, R15). HydraulicMap (with its controls) and the inspector live
// here permanently so the map is not destroyed and restarted when switching tools.
export default function AqualityShell({ children }: AqualityShellProps) {
  return (
    <div className="relative h-screen w-screen overflow-hidden bg-surface-base font-sans text-fg select-none">
      <main className="relative h-full w-full overflow-hidden bg-surface-base">

        {/* ── BASE LAYER: persistent map (never unmounted) ── */}
        <div className="absolute inset-0 z-0">
          <HydraulicMap />
        </div>

        {/* Syncs the networks of the backend to the map store (real centres) */}
        <NetworksMapSync />

        {/* Week 2: model confidence layer and legend (N0–N3) */}
        <ConfidenceMapLayer />
        <ConfidenceLegend />

        {/* ── INSPECTOR (always mounted; appears docked on the right on selection) ── */}
        <PropertiesPanel />

        {/* ── ACTIVE TOOL LAYER: only the panels specific to each route ── pointer-events-none on the container so the map receives drag/zoom. [&>*]:pointer-events-auto restores the events only on the direct child panels. ── */}
        <div className="absolute inset-0 z-10 pointer-events-none [&>*]:pointer-events-auto">
          {children}
        </div>

        {/* Cursor position and zoom, in the corner of the map */}
        <MapReadout />

        {/* F27b: attribution of the base map, always visible (licences of OSM, CARTO and Esri) */}
        <MapAttribution />
      </main>

      {/* Top bar: brand, network, modules, alarms and time */}
      <TopBar />
    </div>
  );
}
