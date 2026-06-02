"use client";

import React from "react";
import dynamic from "next/dynamic";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";

// REGLA R8: Carga perezosa (Lazy loading) de componentes interactivos pesados
const ForecastPanel = dynamic(() => import("@/features/nhits/ForecastPanel"), {
  ssr: false, // Desactivar SSR para evitar errores de renderizado de Canvas del lado del servidor
  loading: () => (
    <div className="absolute top-[70px] left-[50px] z-40 w-[1020px] h-[580px] bg-[#111827]/85 border border-white/10 rounded-xl flex items-center justify-center backdrop-blur-md shadow-2xl">
      <div className="flex flex-col items-center gap-3">
        <div className="h-6 w-6 border-2 border-[#3B82F6] border-t-transparent rounded-full animate-spin"></div>
        <span className="text-xs text-[#9CA3AF] font-mono">Cargando consola neural N-HiTS...</span>
      </div>
    </div>
  ),
});

// Página del Módulo N-HiTS (Pronóstico de Demandas con Redes Neuronales Profundas - R13, R23)
export default function NhitsPage() {
  return (
    <div className="w-full h-full relative overflow-hidden bg-[#0A0E1A]">
      
      {/* 1. Lienzo del Mapa (Ocupa el 100% de la pantalla) */}
      <div className="w-full h-full">
        <HydraulicMap />
      </div>

      {/* 2. Barra de herramientas flotante superior */}
      <MapToolbar />

      {/* 3. Panel Flotante N-HiTS de Pronóstico de Caudal (Lazy Loaded) */}
      <ForecastPanel />

      {/* 4. Panel lateral derecho de atributos del nodo */}
      <PropertiesPanel />

    </div>
  );
}
