"use client";

import React from "react";
import dynamic from "next/dynamic";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";

// REGLA R8: Carga perezosa (Lazy loading) del ControlPanel interactivo con ssr: false
const ControlPanel = dynamic(() => import("@/features/telecontrol/ControlPanel"), {
  ssr: false,
  loading: () => (
    <div className="absolute top-[70px] left-[60px] z-40 w-[420px] h-[640px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl">
      <div className="flex flex-col items-center gap-3">
        <div className="h-6 w-6 border-2 border-[#3B82F6] border-t-transparent rounded-full animate-spin"></div>
        <span className="text-xs text-[#9CA3AF] font-mono">Inicializando tele-control virtual...</span>
      </div>
    </div>
  ),
});

// Página del Módulo de Tele-Control Virtual (R13, R15, R23)
// Permite operar válvulas y bombas en el MODELO (no en campo) con simulación previa obligatoria
export default function TelecontrolPage() {
  return (
    <div className="w-full h-full relative overflow-hidden bg-[#0A0E1A]">

      {/* 1. Lienzo del Mapa (Ocupa el 100% de la pantalla) (R15) */}
      <div className="w-full h-full">
        <HydraulicMap />
      </div>

      {/* 2. Barra de herramientas flotante superior */}
      <MapToolbar />

      {/* 3. Panel Flotante de Tele-Control Virtual (Lazy Loaded - R8) */}
      <ControlPanel />

      {/* 4. Panel lateral derecho de atributos del nodo/tubería */}
      <PropertiesPanel />

    </div>
  );
}
