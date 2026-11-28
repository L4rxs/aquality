// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import DeltaLayer from "@/features/escenarios/DeltaLayer";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos pesados
const ScenarioBuilder = dynamic(() => import("@/features/escenarios/ScenarioBuilder"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={360} />,
});

const ComparisonView = dynamic(() => import("@/features/escenarios/ComparisonView"), {
  ssr: false,
});

// Página del Módulo What-If: Generación de Escenarios y Capas Delta (R13, R23)
// El HydraulicMap, MapToolbar y PropertiesPanel viven en AqualityShell y nunca se reinician.
export default function EscenariosPage() {
  return (
    <>
      {/* Controlador GIS de Capa Delta (inyecta círculos y auras neón dinámicamente) */}
      <DeltaLayer />

      {/* Panel Flotante What-If: Constructor de Escenarios y Modificaciones */}
      <ScenarioBuilder />

      {/* Panel Flotante de Resultados: Comparativa y activación Delta (Aparece al completar) */}
      <ComparisonView />
    </>
  );
}
