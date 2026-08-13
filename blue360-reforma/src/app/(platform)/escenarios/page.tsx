"use client";

import React from "react";
import dynamic from "next/dynamic";
import DeltaLayer from "@/features/escenarios/DeltaLayer";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos pesados
const ScenarioBuilder = dynamic(() => import("@/features/escenarios/ScenarioBuilder"), {
  ssr: false,
  loading: () => (
    <div className="absolute top-[70px] left-[20px] z-40 w-[360px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl">
      <div className="flex flex-col items-center gap-3">
        <div className="h-6 w-6 border-2 border-[#3B82F6] border-t-transparent rounded-full animate-spin"></div>
        <span className="text-xs text-[#9CA3AF] font-mono">Cargando constructor What-If...</span>
      </div>
    </div>
  ),
});

const ComparisonView = dynamic(() => import("@/features/escenarios/ComparisonView"), {
  ssr: false,
});

// Página del Módulo What-If: Generación de Escenarios y Capas Delta (R13, R23)
// El HydraulicMap, MapToolbar y PropertiesPanel viven en Blue360Shell y nunca se reinician.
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
