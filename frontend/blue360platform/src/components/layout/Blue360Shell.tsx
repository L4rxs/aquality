"use client";

import React from "react";
import AppSidebar from "./AppSidebar";
import StatusBar from "./StatusBar";
import UserProfile from "./UserProfile";
import HydraulicMap from "@/features/mapa/HydraulicMap";
import MapToolbar from "@/features/mapa/MapToolbar";
import PropertiesPanel from "@/features/mapa/PropertiesPanel";
import { RedesMapSync } from "@/hooks/useRedes";

type Blue360ShellProps = {
  children: React.ReactNode;
};

// Cascarón principal de la plataforma SCADA/GIS Blue360 (R13, R15)
// El HydraulicMap, MapToolbar y PropertiesPanel viven aquí permanentemente
// para evitar que el mapa se destruya y reinicie al cambiar entre herramientas.
export default function Blue360Shell({ children }: Blue360ShellProps) {
  return (
    <div className="h-screen w-screen overflow-hidden bg-[#0A0E1A] font-sans text-[#F9FAFB] select-none relative">
      <main className="h-full w-full relative overflow-hidden bg-[#0A0E1A]">

        {/* ── CAPA BASE: Mapa persistente (nunca se desmonta) ── */}
        <div className="absolute inset-0 z-0">
          <HydraulicMap />
        </div>

        {/* Sincroniza redes del backend al store del mapa (centros reales) */}
        <RedesMapSync />

        {/* ── BARRA DE HERRAMIENTAS DEL MAPA (siempre visible) ── */}
        <MapToolbar />

        {/* ── PANEL DE PROPIEDADES (siempre montado, aparece al seleccionar) ── */}
        <PropertiesPanel />

        {/* ── CAPA DE HERRAMIENTA ACTIVA: Solo los paneles específicos de cada ruta ──
            pointer-events-none en el contenedor para que el mapa reciba drag/zoom.
            [&>*]:pointer-events-auto restaura eventos solo en los paneles hijos directos. ── */}
        <div className="absolute inset-0 z-10 pointer-events-none [&>*]:pointer-events-auto">
          {children}
        </div>

        {/* Barra de estado flotante */}
        <StatusBar />
      </main>

      {/* Menú Flotante Lateral */}
      <AppSidebar />

      {/* Menú de Perfil Flotante (Esquina Superior Derecha) */}
      <UserProfile />
    </div>
  );
}
