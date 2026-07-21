"use client";

import React from "react";
import dynamic from "next/dynamic";
import CalidadMapOverlay from "@/features/calidad/CalidadMapOverlay";

// REGLA R8: Carga perezosa (Lazy loading) del CalidadDashboard con ssr: false
const CalidadDashboard = dynamic(() => import("@/features/calidad/CalidadDashboard"), {
  ssr: false,
  loading: () => (
    <div className="absolute top-[70px] left-[60px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl select-none">
      <div className="flex flex-col items-center gap-3">
        <div className="h-6 w-6 border-2 border-[#06B6D4] border-t-transparent rounded-full animate-spin"></div>
        <span className="text-xs text-[#9CA3AF] font-mono">Inicializando perfiles hidroquímicos...</span>
      </div>
    </div>
  ),
});

// Página del Módulo de Monitoreo de Calidad del Agua (R13, R15, R23)
// Visualiza cloro residual y edad de agua con auras de neón sobre los nodos de distribución.
// El HydraulicMap, MapToolbar y PropertiesPanel viven en Blue360Shell y nunca se reinician.
export default function CalidadPage() {
  return (
    <>
      {/* Controlador Lógico GIS: Inyección de Círculos Pulsantes de Calidad */}
      <CalidadMapOverlay />

      {/* Dashboard de Calidad del Agua (Lazy Loaded - R8) */}
      <CalidadDashboard />
    </>
  );
}
