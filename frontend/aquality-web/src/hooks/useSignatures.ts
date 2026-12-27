// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { downloadName } from "@/lib/api/downloads";

// ──────────────────────────────────────────────────────────────────────
// F27 · professional profile of the engineer and electronic signature.
//   GET/PUT /professional-profile                    own profile (multipart)
//   GET     /professional-profile/all                admin: profiles and expiries
//   POST    /professional-profile/{id}/validation    admin: validate or reject
// The backend (require_role) always decides the authorisation.
// ──────────────────────────────────────────────────────────────────────

export type Validity = "vigente" | "por_vencer" | "vencido" | "sin_certificado";

export type ProfessionalProfile = {
  id: number;
  user_id: number;
  username?: string;
  full_name: string;
  profession: string;
  license_number: string;
  license_issued_on: string;
  certificate_issued_on: string | null;
  certificate_expires_on: string | null;
  status: "pendiente_validacion" | "validado" | "rechazado";
  rejection_reason: string | null;
  validated_at: string | null;
  has_certificate: boolean;
  has_signature: boolean;
  validity: Validity;
  days_to_expiry: number | null;
  notice: string | null;
  can_sign: boolean;
  not_signing_reason: string | null;
  /** F27b: a deactivated profile neither signs nor endorses; its signed documents are kept. */
  is_active?: boolean;
  deactivation_reason?: string | null;
};

export type MyProfile = { profile: ProfessionalProfile | null; purpose: string; purpose_version: string };

export const PROFILE_STATUS: Record<ProfessionalProfile["status"], string> = {
  pendiente_validacion: "Pendiente de validación",
  validado: "Validado",
  rechazado: "Rechazado",
};

export function useMyProfile(isEnabled = true) {
  return useQuery<MyProfile>({
    queryKey: ["professional-profile"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get<MyProfile>("/professional-profile")).data,
  });
}

export function useSaveProfile() {
  const qc = useQueryClient();
  return useMutation<ProfessionalProfile, unknown, FormData>({
    // The client sends JSON by default: without this header the FormData arrives empty.
    mutationFn: async (f) => (await apiClient.put<ProfessionalProfile>("/professional-profile", f, {
      headers: { "Content-Type": "multipart/form-data" },
    })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["professional-profile"] }),
  });
}

export type ProfilesAdmin = {
  profiles: ProfessionalProfile[];
  expiring: Array<{ profile_id: number; validity: Validity; days_to_expiry: number | null; notice: string | null }>;
};

export function useProfilesAdmin(isEnabled: boolean) {
  return useQuery<ProfilesAdmin>({
    queryKey: ["professional-profiles"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get<ProfilesAdmin>("/professional-profile/all")).data,
  });
}

/** F27b: the admin deactivates (with a reason) or reactivates a professional profile. */
export function useActivateProfile() {
  const qc = useQueryClient();
  return useMutation<ProfessionalProfile, unknown, { id: number; is_active: boolean; reason?: string }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<ProfessionalProfile>(`/professional-profile/${id}/activation`, b)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["professional-profiles"] });
      qc.invalidateQueries({ queryKey: ["endorsement-rules"] });
    },
  });
}

export function useValidateProfile() {
  const qc = useQueryClient();
  return useMutation<ProfessionalProfile, unknown, { id: number; approve: boolean; reason?: string }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<ProfessionalProfile>(`/professional-profile/${id}/validation`, b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["professional-profiles"] }),
  });
}

// ── Signable documents (F27): /signatures ────────────────────────────────

export type Document = {
  id: number;
  type: "dictamen_auditoria" | "reporte_regulatorio";
  reference_id: number;
  /** F27b: visible identifier of the opinion (AUD-…) or of the report (REP-…). */
  public_id?: string | null;
  statement?: string | null;
  title: string;
  status: "pendiente_firma" | "firmado" | "anulado";
  rules_version: string | null;
  signer: { name: string; profession: string; license_number: string } | null;
  rule_endorsement: { is_endorsed: boolean } | null;
  signature_type: string | null;
  signature_hash: string | null;
  signed_at: string | null;
  voided_at: string | null;
  void_reason: string | null;
  replaces_id: number | null;
  replaced_by_id: number | null;
  created_at: string;
};

export const DOCUMENT_STATUS: Record<Document["status"], string> = {
  pendiente_firma: "Pendiente de firma",
  firmado: "Firmado",
  anulado: "Anulado",
};
export const DOCUMENT_TYPE: Record<Document["type"], string> = {
  dictamen_auditoria: "Dictamen de auditoría",
  reporte_regulatorio: "Reporte regulatorio",
};

export function useDocuments(isEnabled: boolean) {
  return useQuery<{ documents: Document[]; statement: string; statements?: Partial<Record<Document["type"], string>> }>({
    queryKey: ["signatures"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get("/signatures")).data,
  });
}

export function useSignDocument() {
  const qc = useQueryClient();
  return useMutation<Document, unknown, { id: number; password: string; accepts_statement: boolean }>({
    mutationFn: async ({ id, ...b }) => (await apiClient.post<Document>(`/signatures/${id}/sign`, b)).data,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["signatures"] });
      qc.invalidateQueries({ queryKey: ["audit"] });
      qc.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useVoidDocument() {
  const qc = useQueryClient();
  return useMutation<{ voided: Document; replacement: Document }, unknown, { id: number; reason: string }>({
    mutationFn: async ({ id, reason }) => (await apiClient.post(`/signatures/${id}/void`, { reason })).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["signatures"] }),
  });
}

/** Downloads the current PDF of the document (the signed one if there is one). */
export async function downloadDocument(id: number): Promise<void> {
  const r = await apiClient.get(`/signatures/${id}/pdf`, { responseType: "blob" });
  const name = downloadName(r.headers["content-disposition"], `documento_${id}.pdf`);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(r.data as Blob);
  a.download = name;
  a.click();
  URL.revokeObjectURL(a.href);
}

// ─────────────────────────── endorsement of the rule set ───────────────────

export type RuleEndorsement =
  | { is_endorsed: false; rules_version: string }
  | { is_endorsed: true; rules_version: string; endorsement_id: number; name: string; license_number: string; date: string };

export type EndorsementStatus = {
  rules_version: string;
  endorsement: RuleEndorsement;
  statement: string;
  history: {
    id: number;
    rules_version: string;
    name: string;
    license_number: string;
    endorsed_at: string | null;
    is_current: boolean;
    /**
     * F27b: whether the endorsement still backs new opinions and why not (revoked, profile
     * deactivated or expired).
     */
    engineer_id?: number;
    endorses?: boolean;
    not_endorsing_reason?: string | null;
    revoked_at?: string | null;
    revocation_reason?: string | null;
  }[];
};

export function useRuleEndorsement(isEnabled = true) {
  return useQuery<EndorsementStatus>({
    queryKey: ["endorsement-rules"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get("/signatures/rules/endorsement")).data,
  });
}

export function useEndorseRules() {
  const qc = useQueryClient();
  return useMutation<EndorsementStatus, unknown, { rules_version: string; password: string; accepts_statement: boolean }>({
    mutationFn: async (b) => (await apiClient.post<EndorsementStatus>("/signatures/rules/endorsement", b)).data,
    onSuccess: (d) => qc.setQueryData(["endorsement-rules"], d),
  });
}

/**
 * F27b: revokes an endorsement with a reason and the password again (whoever gave it or an admin). The signed opinions do
 * not change.
 */
export function useRevokeEndorsement() {
  const qc = useQueryClient();
  return useMutation<EndorsementStatus, unknown, { id: number; reason: string; password: string }>({
    mutationFn: async ({ id, ...body }) => (await apiClient.post<EndorsementStatus>(`/signatures/rules/endorsement/${id}/revoke`, body)).data,
    onSuccess: (d) => qc.setQueryData(["endorsement-rules"], d),
  });
}
