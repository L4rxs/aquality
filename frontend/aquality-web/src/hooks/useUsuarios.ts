// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// F27b · gestión de usuarios (solo admin; el backend lo exige con require_role).
//   GET  /usuarios                     usuarios, roles y largo mínimo de la contraseña
//   POST /usuarios                     crea con rol y contraseña inicial (se cambia al entrar)
//   POST /usuarios/{id}/activacion     desactiva o reactiva (nada se borra)
//   POST /usuarios/{id}/password       contraseña temporal
// ──────────────────────────────────────────────────────────────────────

export type Rol = "admin" | "gerencia" | "ingeniero" | "operador";

export type Usuario = {
  id: number;
  username: string;
  email: string;
  nombre_completo: string | null;
  rol: Rol;
  activo: boolean;
  debe_cambiar_password: boolean;
  ultimo_login: string | null;
  created_at: string | null;
  desactivado_en: string | null;
  perfil_id: number | null;
  perfil_estado: string | null;
  perfil_activo: boolean | null;
};

export type ListaUsuarios = { usuarios: Usuario[]; roles: Rol[]; min_password: number };

export const NOMBRE_ROL: Record<Rol, string> = {
  admin: "Administrador",
  gerencia: "Gerencia",
  ingeniero: "Ingeniero",
  operador: "Operador",
};

export function useUsuarios(habilitado: boolean) {
  return useQuery<ListaUsuarios>({
    queryKey: ["usuarios"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get<ListaUsuarios>("/usuarios")).data,
  });
}

export type NuevoUsuario = { username: string; email: string; nombre_completo?: string; rol: Rol; password: string };

export function useCrearUsuario() {
  const qc = useQueryClient();
  return useMutation<Usuario, unknown, NuevoUsuario>({
    mutationFn: async (b) => (await apiClient.post<Usuario>("/usuarios", b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["usuarios"] }),
  });
}

export function useActivarUsuario() {
  const qc = useQueryClient();
  return useMutation<Usuario & { sesiones_revocadas: number }, unknown, { id: number; activo: boolean }>({
    mutationFn: async ({ id, activo }) => (await apiClient.post(`/usuarios/${id}/activacion`, { activo })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["usuarios"] }),
  });
}

export function useRestablecerPassword() {
  const qc = useQueryClient();
  return useMutation<Usuario, unknown, { id: number; password: string }>({
    mutationFn: async ({ id, password }) => (await apiClient.post(`/usuarios/${id}/password`, { password })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["usuarios"] }),
  });
}
