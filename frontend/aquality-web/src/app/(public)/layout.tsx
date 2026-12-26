// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

// Public read-only pages (F12: visit plan by link). Without AuthGuard or shell: they give no access
// to other screens or other data.
export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return <div className="h-screen overflow-y-auto bg-surface-base text-fg">{children}</div>;
}
