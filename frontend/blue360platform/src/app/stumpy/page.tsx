"use client";

import React from "react";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";
import AnomalyDashboard from "@/features/stumpy/AnomalyDashboard";

// Página del Módulo STUMPY (Detección de Anomalías Transitorias y GIS Integrado - R13, R23)
export default function StumpyPage() {
  return (
    <div className="w-full h-full relative overflow-hidden bg-[#0A0E1A]">
      
      {/* 1. Lienzo del Mapa (Ocupa el 100% de la pantalla) */}
      <div className="w-full h-full">
        <HydraulicMap />
      </div>

      {/* 2. Barra de herramientas flotante superior */}
      <MapToolbar />

      {/* 3. Dashboard Flotante STUMPY de Anomalías (Virtualización + ECharts Canvas) */}
      <AnomalyDashboard />

      {/* 4. Panel lateral derecho de atributos de nodo / tubería */}
      <PropertiesPanel />

    </div>
  );
}
