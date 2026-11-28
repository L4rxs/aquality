// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

export default function AuthLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="h-screen w-screen overflow-hidden bg-surface-base">
      {children}
    </div>
  );
}
