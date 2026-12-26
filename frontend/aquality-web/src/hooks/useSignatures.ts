// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { nombreDeDescarga } from "@/lib/api/downloads";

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
  /** F27b: un perfil desactivado no firma ni avala; sus documentos firmados se conservan. */
  activo?: boolean;
  motivo_desactivacion?: string | null;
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
    // El cliente envía JSON por defecto: sin este encabezado el FormData llega vacío.
    mutationFn: async (f) => (await apiClient.put<PerfilProfesional>("/perfil-profesional", f, {
      headers: { "Content-Type": "multipart/form-data" },
    })).data,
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

/** F27b: el admin desactiva (con motivo) o reactiva un perfil profesional. */
export function useActivarPerfil() {
  const qc = useQueryClient();
  return useMutation<PerfilProfesional, unknown, { id: number; activo: boolean; motivo?: string }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<PerfilProfesional>(`/perfil-profesional/${id}/activacion`, b)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["perfiles-profesionales"] });
      qc.invalidateQueries({ queryKey: ["aval-reglas"] });
    },
  });
}

export function useValidarPerfil() {
  const qc = useQueryClient();
  return useMutation<PerfilProfesional, unknown, { id: number; aprobar: boolean; motivo?: string }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<PerfilProfesional>(`/perfil-profesional/${id}/validacion`, b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["perfiles-profesionales"] }),
  });
}

// ── Documentos firmables (F27): /firmas ────────────────────────────────

export type Documento = {
  id: number;
  tipo: "dictamen_auditoria" | "reporte_regulatorio";
  referencia_id: number;
  /** F27b: identificador visible del dictamen (AUD-…) o del reporte (REP-…). */
  id_visible?: string | null;
  declaracion?: string | null;
  titulo: string;
  estado: "pendiente_firma" | "firmado" | "anulado";
  reglas_version: string | null;
  firmante: { nombre: string; profesion: string; matricula: string } | null;
  aval_reglas: { avalado: boolean } | null;
  firma_tipo: string | null;
  huella_firma: string | null;
  firmado_en: string | null;
  anulado_en: string | null;
  motivo_anulacion: string | null;
  reemplaza_a: number | null;
  reemplazado_por: number | null;
  creado_en: string;
};

export const ESTADO_DOCUMENTO: Record<Documento["estado"], string> = {
  pendiente_firma: "Pendiente de firma",
  firmado: "Firmado",
  anulado: "Anulado",
};
export const TIPO_DOCUMENTO: Record<Documento["tipo"], string> = {
  dictamen_auditoria: "Dictamen de auditoría",
  reporte_regulatorio: "Reporte regulatorio",
};

export function useDocumentos(habilitado: boolean) {
  return useQuery<{ documentos: Documento[]; declaracion: string; declaraciones?: Partial<Record<Documento["tipo"], string>> }>({
    queryKey: ["firmas"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get("/firmas")).data,
  });
}

export function useFirmarDocumento() {
  const qc = useQueryClient();
  return useMutation<Documento, unknown, { id: number; password: string; acepta_declaracion: boolean }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<Documento>(`/firmas/${id}/firmar`, b)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["firmas"] });
      qc.invalidateQueries({ queryKey: ["auditoria"] });
      qc.invalidateQueries({ queryKey: ["reportes"] });
    },
  });
}

export function useAnularDocumento() {
  const qc = useQueryClient();
  return useMutation<{ anulado: Documento; reemplazo: Documento }, unknown, { id: number; motivo: string }>({
    mutationFn: async ({ id, motivo }) => (await apiClient.post(`/firmas/${id}/anular`, { motivo })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["firmas"] }),
  });
}

/** Descarga el PDF vigente del documento (el firmado si lo hay). */
export async function descargarDocumento(id: number): Promise<void> {
  const r = await apiClient.get(`/firmas/${id}/pdf`, { responseType: "blob" });
  const nombre = nombreDeDescarga(r.headers["content-disposition"], `documento_${id}.pdf`);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data as Blob);
  a.download = nombre;
  a.click();
  URL.revokeObjectURL(a.href);
}

// ─────────────────────────── aval del conjunto de reglas ───────────────────

export type AvalReglas =
  | { avalado: false; reglas_version: string }
  | { avalado: true; reglas_version: string; aval_id: number; nombre: string; matricula: string; fecha: string };

export type EstadoAval = {
  reglas_version: string;
  aval: AvalReglas;
  declaracion: string;
  historial: {
    id: number;
    reglas_version: string;
    nombre: string;
    matricula: string;
    avalado_en: string | null;
    vigente: boolean;
    /** F27b: si el aval sigue avalando dictámenes nuevos y por qué no (revocado, perfil desactivado o vencido). */
    ingeniero_id?: number;
    avala?: boolean;
    motivo_no_avala?: string | null;
    revocado_en?: string | null;
    motivo_revocacion?: string | null;
  }[];
};

export function useAvalReglas(habilitado = true) {
  return useQuery<EstadoAval>({
    queryKey: ["aval-reglas"],
    enabled: habilitado,
    queryFn: async () => (await apiClient.get("/firmas/reglas/aval")).data,
  });
}

export function useAvalarReglas() {
  const qc = useQueryClient();
  return useMutation<EstadoAval, unknown, { reglas_version: string; password: string; acepta_declaracion: boolean }>({
    mutationFn: async (b) => (await apiClient.post<EstadoAval>("/firmas/reglas/aval", b)).data,
    onSuccess: (d) => qc.setQueryData(["aval-reglas"], d),
  });
}

/** F27b: revoca un aval con motivo (quien lo dio o un admin). Los dictámenes firmados no cambian. */
export function useRevocarAval() {
  const qc = useQueryClient();
  return useMutation<EstadoAval, unknown, { id: number; motivo: string }>({
    mutationFn: async ({ id, motivo }) => (await apiClient.post<EstadoAval>(`/firmas/reglas/aval/${id}/revocar`, { motivo })).data,
    onSuccess: (d) => qc.setQueryData(["aval-reglas"], d),
  });
}
