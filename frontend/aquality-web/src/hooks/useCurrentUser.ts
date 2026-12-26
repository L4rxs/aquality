// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { DEMO_MODE } from "@/lib/demo";

export type CurrentUser = {
  id: number;
  username: string;
  full_name: string | null;
  role_name: "admin" | "gerencia" | "ingeniero" | "operador" | string;
  /** F27b: the initial password set by an admin is changed before using the platform. */
  must_change_password?: boolean;
  /** F13: organization of the user (their networks, tiles and documents). */
  organization_id?: number;
  organization_name?: string;
};

/**
 * User of the session (GET /auth/me). It only decides which actions the interface offers; the
 * backend (require_role) is always what authorises.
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
