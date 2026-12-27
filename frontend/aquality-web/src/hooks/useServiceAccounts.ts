// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

// ──────────────────────────────────────────────────────────────────────
// E0c · service accounts: keys so that other systems connect to the organization (admin only).
//   GET  /service-accounts                    without the keys
//   POST /service-accounts                    the only answer with the key (`token`)
//   POST /service-accounts/{id}/revocation    for good, with a reason
// ──────────────────────────────────────────────────────────────────────

export type ServiceAccount = {
  id: number;
  name: string;
  scopes: string[];
  token_prefix: string;
  status: "vigente" | "vencida" | "revocada";
  created_at: string;
  created_by: string | null;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  revoked_by: string | null;
  revocation_reason: string | null;
};

const KEY = ["service-accounts"];

export function useServiceAccounts(isEnabled: boolean) {
  return useQuery<ServiceAccount[]>({
    queryKey: KEY,
    enabled: isEnabled,
    refetchOnWindowFocus: false, // each consultation is written in the access log
    queryFn: async () => (await apiClient.get<{ accounts: ServiceAccount[] }>("/service-accounts")).data.accounts,
  });
}

export type NewServiceAccount = { name: string; scopes: string[]; expires_at: string | null; password: string };

export function useCreateServiceAccount() {
  const qc = useQueryClient();
  return useMutation<ServiceAccount & { token: string }, unknown, NewServiceAccount>({
    gcTime: 0, // the key and the password do not stay in the cache
    mutationFn: async (b) => (await apiClient.post("/service-accounts", b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  });
}

export function useRevokeServiceAccount() {
  const qc = useQueryClient();
  return useMutation<ServiceAccount, unknown, { id: number; reason: string; password: string }>({
    gcTime: 0,
    mutationFn: async ({ id, ...b }) => (await apiClient.post(`/service-accounts/${id}/revocation`, b)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: KEY }),
  });
}
