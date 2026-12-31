// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// E2b (G-E2-08): tools catalog (admin and engineer) and chained agent ledger (admin only).
const ToolsPanel = dynamic(() => import("@/features/tools/ToolsPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={760} />,
});

export default function ToolsPage() {
  return <ToolsPanel />;
}
