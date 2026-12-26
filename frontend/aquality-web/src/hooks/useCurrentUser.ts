// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

export type CurrentUser = {
  id: number;
  username: string;
  full_name: string | null;
  role_name: "admin" | "gerencia" | "ingeniero" | "operador" | string;
  /** F27b: la contraseña inicial puesta por un admin se cambia antes de usar la plataforma. */
  must_change_password?: boolean;
  /** F13: organización del usuario (sus redes, teselas y documentos). */
  organization_id?: number;
  organization_name?: string;
};

/**
 * Usuario de la sesión (GET /auth/me). Solo decide qué acciones se ofrecen en
 * la interfaz; quien autoriza es siempre el backend (require_role).
 */
export function useCurrentUser() {
  return useQuery<CurrentUser | null>({
    queryKey: ["auth-me"],
    queryFn: async () => (DEMO_MODE ? null : (await apiClient.get<CurrentUser>("/auth/me")).data),
    staleTime: 5 * 60_000,
  });
}

export function can(user: CurrentUser | null | undefined, roles: string[]): boolean {
  return !!user && roles.includes(user.role_name);
}
