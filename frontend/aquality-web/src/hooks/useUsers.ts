// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// F27b · gestión de usuarios (solo admin; el backend lo exige con require_role).
//   GET  /users                     usuarios, roles y largo mínimo de la contraseña
//   POST /users                     crea con rol y contraseña inicial (se cambia al entrar)
//   POST /users/{id}/activation     desactiva o reactiva (nada se borra)
//   POST /users/{id}/password       contraseña temporal
// ──────────────────────────────────────────────────────────────────────

export type Role = "admin" | "gerencia" | "ingeniero" | "operador";

export type User = {
  id: number;
  username: string;
  email: string;
  full_name: string | null;
  role: Role;
  is_active: boolean;
  must_change_password: boolean;
  last_login: string | null;
  created_at: string | null;
  deactivated_at: string | null;
  profile_id: number | null;
  profile_status: string | null;
  profile_active: boolean | null;
};

export type UsersList = { users: User[]; roles: Role[]; min_password: number };

export const ROLE_NAME: Record<Role, string> = {
  admin: "Administrador",
  gerencia: "Gerencia",
  ingeniero: "Ingeniero",
  operador: "Operador",
};

export function useUsers(isEnabled: boolean) {
  return useQuery<UsersList>({
    queryKey: ["users"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get<UsersList>("/users")).data,
  });
}

export type NewUser = { username: string; email: string; full_name?: string; role: Role; password: string };

export function useCreateUser() {
  const qc = useQueryClient();
  return useMutation<User, unknown, NewUser>({
    mutationFn: async (b) => (await apiClient.post<User>("/users", b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useActivateUser() {
  const qc = useQueryClient();
  return useMutation<User & { revoked_sessions: number }, unknown, { id: number; is_active: boolean }>({
    mutationFn: async ({ id, is_active: isActive }) => (await apiClient.post(`/users/${id}/activation`, { is_active: isActive })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}

export function useResetPassword() {
  const qc = useQueryClient();
  return useMutation<User, unknown, { id: number; password: string }>({
    mutationFn: async ({ id, password }) => (await apiClient.post(`/users/${id}/password`, { password })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });
}
