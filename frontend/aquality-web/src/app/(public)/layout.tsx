// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

// Páginas públicas de solo lectura (F12: plan de visita por enlace). Sin
// AuthGuard ni shell: no dan acceso a otras pantallas ni a otros datos.
export default function PublicoLayout({ children }: { children: React.ReactNode }) {
  return <div className="h-screen overflow-y-auto bg-surface-base text-fg">{children}</div>;
}
