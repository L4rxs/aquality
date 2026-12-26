// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import AuthGuard from "@/components/auth/AuthGuard";

// Vista de campo: sin el shell del mapa para que funcione bien en un celular.
export default function FieldLayout({ children }: { children: React.ReactNode }) {
  return <AuthGuard>{children}</AuthGuard>;
}
