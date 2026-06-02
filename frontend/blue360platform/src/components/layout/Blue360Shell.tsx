"use client";

import React from "react";
import AppSidebar from "./AppSidebar";
import StatusBar from "./StatusBar";
import UserProfile from "./UserProfile";

type Blue360ShellProps = {
  children: React.ReactNode;
};

// Cascarón principal de la plataforma SCADA/GIS Blue360 (R13, R15)
export default function Blue360Shell({ children }: Blue360ShellProps) {
  return (
    <div className="h-screen w-screen overflow-hidden bg-[#0A0E1A] font-sans text-[#F9FAFB] select-none relative">
      {/* Viewport del mapa y paneles (Ocupa todo el 100% ahora) */}
      <main className="h-full w-full flex flex-col relative overflow-hidden bg-[#0A0E1A]">
        {/* Contenido principal (Páginas y Vistas) */}
        <div className="flex-1 w-full h-full overflow-hidden relative">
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
