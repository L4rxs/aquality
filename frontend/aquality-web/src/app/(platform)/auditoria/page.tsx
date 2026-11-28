// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import HallazgosLayer from "@/features/auditoria/HallazgosLayer";

const AuditoriaPanel = dynamic(() => import("@/features/auditoria/AuditoriaPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={480} />,
});

// Auditoría e interventoría de proyectos nuevos y ampliaciones (Semana 3).
// La red auditada se dibuja sobre el mapa persistente del shell.
export default function AuditoriaPage() {
  return (
    <>
      <HallazgosLayer />
      <AuditoriaPanel />
    </>
  );
}
