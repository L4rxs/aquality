// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// REGLA R8: Carga perezosa (Lazy loading) del ControlPanel interactivo con ssr: false
const ControlPanel = dynamic(() => import("@/features/remote-control/ControlPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={420} />,
});

// Página del Módulo de Tele-Control Virtual (R13, R15, R23)
// Permite operar válvulas y bombas en el MODELO (no en campo) con simulación previa obligatoria.
// El HydraulicMap, MapToolbar y PropertiesPanel viven en AqualityShell y nunca se reinician.
export default function RemoteControlPage() {
  return (
    <>
      {/* Panel Flotante de Tele-Control Virtual (Lazy Loaded - R8) */}
      <ControlPanel />
    </>
  );
}
