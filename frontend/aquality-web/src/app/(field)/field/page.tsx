// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { Suspense } from "react";
import FieldPage from "@/features/field/FieldPage";

export default function Page() {
  return (
    <Suspense fallback={null}>
      <FieldPage />
    </Suspense>
  );
}
