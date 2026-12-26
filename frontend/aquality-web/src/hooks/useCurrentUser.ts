// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

export type UsuarioActual = {
  id: number;
  username: string;
  nombre_completo: string | null;
  rol_nombre: "admin" | "gerencia" | "ingeniero" | "operador" | string;
  /** F27b: la contraseña inicial puesta por un admin se cambia antes de usar la plataforma. */
  debe_cambiar_password?: boolean;
  /** F13: organización del usuario (sus redes, teselas y documentos). */
  organizacion_id?: number;
  organizacion_nombre?: string;
};

/**
 * Usuario de la sesión (GET /auth/me). Solo decide qué acciones se ofrecen en
 * la interfaz; quien autoriza es siempre el backend (require_role).
 */
export function useUsuarioActual() {
  return useQuery<UsuarioActual | null>({
    queryKey: ["auth-me"],
    queryFn: async () => (DEMO_MODE ? null : (await apiClient.get<UsuarioActual>("/auth/me")).data),
    staleTime: 5 * 60_000,
  });
}

export function puede(usuario: UsuarioActual | null | undefined, roles: string[]): boolean {
  return !!usuario && roles.includes(usuario.rol_nombre);
}
