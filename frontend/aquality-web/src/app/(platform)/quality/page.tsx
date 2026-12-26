// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import QualityMapOverlay from "@/features/quality/QualityMapOverlay";

// REGLA R8: Carga perezosa (Lazy loading) del CalidadDashboard con ssr: false
const QualityDashboard = dynamic(() => import("@/features/quality/QualityDashboard"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// Página del Módulo de Monitoreo de Calidad del Agua (R13, R15, R23)
// Visualiza cloro residual y edad de agua con auras de neón sobre los nodos de distribución.
// El HydraulicMap, MapToolbar y PropertiesPanel viven en AqualityShell y nunca se reinician.
export default function QualityPage() {
  return (
    <>
      {/* Controlador Lógico GIS: Inyección de Círculos Pulsantes de Calidad */}
      <QualityMapOverlay />

      {/* Dashboard de Calidad del Agua (Lazy Loaded - R8) */}
      <QualityDashboard />
    </>
  );
}
