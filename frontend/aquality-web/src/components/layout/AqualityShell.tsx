// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import TopBar from "./TopBar";
import MapAttribution from "./MapAttribution";
import MapReadout from "./MapReadout";
import HydraulicMap from "@/features/map/HydraulicMap";
import PropertiesPanel from "@/features/map/PropertiesPanel";
import { NetworksMapSync } from "@/hooks/useNetworks";
import ConfidenceMapLayer from "@/features/confidence/ConfidenceMapLayer";
import ConfidenceLegend from "@/features/confidence/ConfidenceLegend";

type AqualityShellProps = {
  children: React.ReactNode;
};

// Cascarón principal de la plataforma (R13, R15)
// El HydraulicMap (con sus controles) y el inspector viven aquí permanentemente
// para evitar que el mapa se destruya y reinicie al cambiar entre herramientas.
export default function AqualityShell({ children }: AqualityShellProps) {
  return (
    <div className="relative h-screen w-screen overflow-hidden bg-surface-base font-sans text-fg select-none">
      <main className="relative h-full w-full overflow-hidden bg-surface-base">

        {/* ── CAPA BASE: Mapa persistente (nunca se desmonta) ── */}
        <div className="absolute inset-0 z-0">
          <HydraulicMap />
        </div>

        {/* Sincroniza redes del backend al store del mapa (centros reales) */}
        <NetworksMapSync />

        {/* Semana 2: capa y leyenda de confianza del modelo (N0–N3) */}
        <ConfidenceMapLayer />
        <ConfidenceLegend />

        {/* ── INSPECTOR (siempre montado; aparece acoplado a la derecha al seleccionar) ── */}
        <PropertiesPanel />

        {/* ── CAPA DE HERRAMIENTA ACTIVA: Solo los paneles específicos de cada ruta ──
            pointer-events-none en el contenedor para que el mapa reciba drag/zoom.
            [&>*]:pointer-events-auto restaura eventos solo en los paneles hijos directos. ── */}
        <div className="absolute inset-0 z-10 pointer-events-none [&>*]:pointer-events-auto">
          {children}
        </div>

        {/* Posición del cursor y zoom, en la esquina del mapa */}
        <MapReadout />

        {/* F27b: atribución del mapa base, siempre visible (licencias de OSM, CARTO y Esri) */}
        <MapAttribution />
      </main>

      {/* Barra superior: marca, red, módulos, alarmas y hora */}
      <TopBar />
    </div>
  );
}
