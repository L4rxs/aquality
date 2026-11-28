// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import AqualityShell from "@/components/layout/AqualityShell";
import AuthGuard from "@/components/auth/AuthGuard";

export default function PlatformLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthGuard>
      <AqualityShell>{children}</AqualityShell>
    </AuthGuard>
  );
}
