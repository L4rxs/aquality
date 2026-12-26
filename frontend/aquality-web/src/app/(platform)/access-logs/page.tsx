// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// Bloqueos de login (F6): solo admin. El backend lo exige igual (require_role).
const AccessLogsPanel = dynamic(() => import("@/features/access-logs/AccessLogsPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={460} />,
});

export default function AccessLogsPage() {
  return <AccessLogsPanel />;
}
