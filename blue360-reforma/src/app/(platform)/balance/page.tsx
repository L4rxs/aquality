"use client";

import React from "react";
import dynamic from "next/dynamic";
import BalanceMapOverlay from "@/features/balance/BalanceMapOverlay";

// REGLA R8: Carga perezosa (Lazy loading) del BalanceDashboard con ssr: false
const BalanceDashboard = dynamic(() => import("@/features/balance/BalanceDashboard"), {
  ssr: false,
  loading: () => (
    <div className="absolute top-[70px] left-[60px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl select-none">
      <div className="flex flex-col items-center gap-3">
        <div className="h-6 w-6 border-2 border-[#10B981] border-t-transparent rounded-full animate-spin"></div>
        <span className="text-xs text-[#9CA3AF] font-mono">Inicializando balance sectorial...</span>
      </div>
    </div>
  ),
});

// Página del Módulo de Balance Hídrico (R13, R15, R23)
// Visualiza el IANC de Cereté distribuido en 4 polígonos de sectores con análisis estadístico.
// El HydraulicMap, MapToolbar y PropertiesPanel viven en Blue360Shell y nunca se reinician.
export default function BalancePage() {
  return (
    <>
      {/* Controlador Lógico GIS: Inyección de Polígonos de Sectores */}
      <BalanceMapOverlay />

      {/* Dashboard de Balance e IANC (Lazy Loaded - R8) */}
      <BalanceDashboard />
    </>
  );
}
