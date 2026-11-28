// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos pesados
const ForecastPanel = dynamic(() => import("@/features/nhits/ForecastPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={1020} />,
});

// Página del Módulo N-HiTS (Pronóstico de Demandas con Redes Neuronales Profundas - R13, R23)
// El HydraulicMap, MapToolbar y PropertiesPanel viven en AqualityShell y nunca se reinician.
export default function NhitsPage() {
  return (
    <>
      {/* Panel Flotante N-HiTS de Pronóstico de Caudal (Lazy Loaded) */}
      <ForecastPanel />
    </>
  );
}
