// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

const ReportsPanel = dynamic(() => import("@/features/reports/ReportsPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={480} />,
});

// Regulatory reports (Week 4): the "Reportes" link of the top bar pointed to a route that did not
// exist. Protected by the AuthGuard of the (platform) group.
export default function ReportsPage() {
  return <ReportsPanel />;
}
