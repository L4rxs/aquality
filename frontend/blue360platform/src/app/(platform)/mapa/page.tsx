"use client";

import React from "react";
import MapTimeline from "@/features/mapa/MapTimeline";
import MapAlarmPanel from "@/features/mapa/MapAlarmPanel";

// Vista de mapa.
// El mapa, sus controles y el inspector viven en Blue360Shell y no se reinician al
// cambiar de módulo. Esta página aporta sus paneles propios: alarmas y línea de tiempo.
export default function MapaPage() {
  return (
    <>
      <MapAlarmPanel />
      <MapTimeline />
    </>
  );
}
