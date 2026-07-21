"use client";

import React from "react";
import AnomalyDashboard from "@/features/stumpy/AnomalyDashboard";

// Página del Módulo STUMPY (Detección de Anomalías Transitorias - R13, R23)
// El HydraulicMap, MapToolbar y PropertiesPanel viven en Blue360Shell y nunca se reinician.
// Esta página solo aporta el panel específico de anomalías STUMPY.
export default function StumpyPage() {
  return (
    <>
      {/* Dashboard Flotante STUMPY de Anomalías (Virtualización + ECharts Canvas) */}
      <AnomalyDashboard />
    </>
  );
}
