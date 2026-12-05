// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// F27 · perfil profesional del ingeniero y firma electrónica.
//   GET/PUT /perfil-profesional                   perfil propio (multipart)
//   GET     /perfil-profesional/todos              admin: perfiles y vencimientos
//   POST    /perfil-profesional/{id}/validacion    admin: validar o rechazar
// La autorización la decide siempre el backend (require_role).
// ──────────────────────────────────────────────────────────────────────

export type Vigencia = "vigente" | "por_vencer" | "vencido" | "sin_certificado";

export type PerfilProfesional = {
  id: number;
  usuario_id: number;
  username?: string;
  nombre_completo: string;
  profesion: string;
  matricula: string;
  matricula_expedida: string;
  certificado_expedido: string | null;
  certificado_vence: string | null;
  estado: "pendiente_validacion" | "validado" | "rechazado";
  motivo_rechazo: string | null;
  validado_en: string | null;
  tiene_certificado: boolean;
  tiene_firma: boolean;
  vigencia: Vigencia;
  dias_para_vencer: number | null;
  aviso: string | null;
  puede_firmar: boolean;
  motivo_no_firma: string | null;
};

export type MiPerfil = { perfil: PerfilProfesional | null; finalidad: string; finalidad_version: string };

export const ESTADO_PERFIL: Record<PerfilProfesional["estado"], string> = {
  pendiente_validacion: "Pendiente de validación",
  validado: "Validado",
  rechazado: "Rechazado",
};

export function useMiPerfil(habilitado = true) {
  return useQuery<MiPerfil>({
    queryKey: ["perfil-profesional"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get<MiPerfil>("/perfil-profesional")).data,
  });
}

export function useGuardarPerfil() {
  const qc = useQueryClient();
  return useMutation<PerfilProfesional, unknown, FormData>({
    mutationFn: async (f) => (await apiClient.put<PerfilProfesional>("/perfil-profesional", f)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["perfil-profesional"] }),
  });
}

export type PerfilesAdmin = {
  perfiles: PerfilProfesional[];
  por_vencer: Array<{ perfil_id: number; vigencia: Vigencia; dias_para_vencer: number | null; aviso: string | null }>;
};

export function usePerfilesAdmin(habilitado: boolean) {
  return useQuery<PerfilesAdmin>({
    queryKey: ["perfiles-profesionales"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get<PerfilesAdmin>("/perfil-profesional/todos")).data,
  });
}

export function useValidarPerfil() {
  const qc = useQueryClient();
  return useMutation<PerfilProfesional, unknown, { id: number; aprobar: boolean; motivo?: string }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<PerfilProfesional>(`/perfil-profesional/${id}/validacion`, b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["perfiles-profesionales"] }),
  });
}
