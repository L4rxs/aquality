// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// Gestión de usuarios (F27b): solo admin. El backend lo exige igual (require_role).
const UsuariosPanel = dynamic(() => import("@/features/usuarios/UsuariosPanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={480} />,
});

export default function UsuariosPage() {
  return <UsuariosPanel />;
}
