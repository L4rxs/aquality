// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import AuthGuard from "@/components/auth/AuthGuard";

// Field view: without the map shell, so it works well on a phone.
export default function FieldLayout({ children }: { children: React.ReactNode }) {
  return <AuthGuard>{children}</AuthGuard>;
}
