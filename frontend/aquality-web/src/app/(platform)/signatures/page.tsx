// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// F27: perfil profesional, firma electrónica de documentos y aval de reglas (admin e ingeniero).
const SignaturePanel = dynamic(() => import("@/features/signatures/SignaturePanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={520} />,
});

export default function SignaturePage() {
  return <SignaturePanel />;
}
