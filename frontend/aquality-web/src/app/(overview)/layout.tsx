// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import AuthGuard from "@/components/auth/AuthGuard";

export default function OverviewLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthGuard>
      <div className="h-screen w-screen overflow-hidden bg-surface-base">{children}</div>
    </AuthGuard>
  );
}
