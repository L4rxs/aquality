"use client";

import React from "react";
import MapTimeline from "@/features/mapa/MapTimeline";

// Página principal del Mapa Hidráulico.
// El HydraulicMap, MapToolbar y PropertiesPanel viven en Blue360Shell y no se reinician
// al navegar entre herramientas. Esta página solo aporta sus paneles exclusivos.
export default function MapaPage() {
  return (
    // Fragmento transparente — solo paneles propios de esta vista
    <>
      {/* Línea de Tiempo de Simulación Inferior */}
      <MapTimeline />
    </>
  );
}
