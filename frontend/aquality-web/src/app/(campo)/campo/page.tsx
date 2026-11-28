// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { Suspense } from "react";
import CampoPage from "@/features/campo/CampoPage";

export default function Page() {
  return (
    <Suspense fallback={null}>
      <CampoPage />
    </Suspense>
  );
}
