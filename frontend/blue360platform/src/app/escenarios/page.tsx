"use client";

import React from "react";
import dynamic from "next/dynamic";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";
import DeltaLayer from "@/features/escenarios/DeltaLayer";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos pesados
const ScenarioBuilder = dynamic(() => import("@/features/escenarios/ScenarioBuilder"), {
  ssr: false, // Evitar errores de renderizado en servidor de Framer Motion / Zustand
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
export default function EscenariosPage() {
  return (
    <div className="w-full h-full relative overflow-hidden bg-[#0A0E1A]">
      
      {/* 1. Lienzo del Mapa (Ocupa el 100% de la pantalla) */}
      <div className="w-full h-full">
        <HydraulicMap />
      </div>

      {/* 2. Barra de herramientas flotante superior */}
      <MapToolbar />

      {/* 3. Controlador GIS de Capa Delta (inyecta círculos y auras neón dinámicamente) */}
      <DeltaLayer />

      {/* 4. Panel Flotante What-If: Constructor de Escenarios y Modificaciones */}
      <ScenarioBuilder />

      {/* 5. Panel Flotante de Resultados: Comparativa y activación Delta (Aparece al completar) */}
      <ComparisonView />

      {/* 6. Panel lateral derecho de atributos de nodo / tubería */}
      <PropertiesPanel />

    </div>
  );
}
