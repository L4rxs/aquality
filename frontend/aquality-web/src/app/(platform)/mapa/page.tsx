// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import MapTimeline from "@/features/mapa/MapTimeline";
import MapAlarmPanel from "@/features/mapa/MapAlarmPanel";
import CapaSectoresMapa from "@/features/mapa/CapaSectoresMapa";

// Vista de mapa.
// El mapa, sus controles y el inspector viven en AqualityShell y no se reinician al
// cambiar de módulo. Esta página aporta sus paneles propios: alarmas y línea de tiempo.
export default function MapaPage() {
  return (
    <>
      <MapAlarmPanel />
      <MapTimeline />
      <CapaSectoresMapa />
    </>
  );
}
