// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import dynamic from "next/dynamic";
import { ModulePanelSkeleton } from "@/components/layout/ModulePanel";

// F27: professional profile, electronic signature of documents and endorsement of rules (admin and
// engineer).
const SignaturePanel = dynamic(() => import("@/features/signatures/SignaturePanel"), {
  ssr: false,
  loading: () => <ModulePanelSkeleton width={520} />,
});

export default function SignaturePage() {
  return <SignaturePanel />;
}
