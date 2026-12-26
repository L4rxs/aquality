// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React from "react";
import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";
import FindingsLayer from "@/features/audits/FindingsLayer";

const AuditPanel = dynamic(() => import("@/features/audits/AuditPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={480} />,
});

// Audit and supervision of new projects and extensions (Week 3). The audited network is drawn on
// the shell's persistent map.
export default function AuditPage() {
  return (
    <>
      <FindingsLayer />
      <AuditPanel />
    </>
  );
}
