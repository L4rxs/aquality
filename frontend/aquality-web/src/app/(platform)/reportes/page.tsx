// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

const ReportesPanel = dynamic(() => import("@/features/reportes/ReportesPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={480} />,
});

// Reportes regulatorios (Semana 4): el enlace "Reportes" de la barra superior
// apuntaba a una ruta inexistente. Protegida por el AuthGuard del grupo (platform).
export default function ReportesPage() {
  return <ReportesPanel />;
}
