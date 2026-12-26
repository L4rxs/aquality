// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// User management (F27b): admin only. The backend enforces it too (require_role).
const UsersPanel = dynamic(() => import("@/features/users/UsersPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={480} />,
});

export default function UsersPage() {
  return <UsersPanel />;
}
