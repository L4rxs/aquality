// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";

export type ToolDetail = {
  name: string;
  title: string;
  description: string;
  version: string;
  scope: string;
  level: string;
  mode: string;
  read_only: boolean;
  requires_approval: boolean;
  celery_task: string | null;
  max_output_bytes: number;
  input_schema: Record<string, unknown>;
  output_schema: Record<string, unknown>;
};

export type AgentLedgerEvent = {
  id: number;
  chain_position: number;
  execution_id: string;
  event_type: string;
  user_id: number | null;
  service_account_id: number | null;
  question_sha256: string | null;
  tool_name: string | null;
  tool_version: string | null;
  idempotency_key: string | null;
  input_sha256: string | null;
  output_sha256: string | null;
  is_error: boolean;
  model_profile: string | null;
  rules_version: string | null;
  model_version_id: number | null;
  approval: Record<string, unknown> | null;
  detail: Record<string, unknown>;
  created_at: string;
  previous_fingerprint: string;
  row_fingerprint: string;
};

export type AgentLedgerPage = {
  items: AgentLedgerEvent[];
  total: number;
  limit: number;
  offset: number;
};

export type AgentLedgerIssue = {
  chain_position: number | null;
  row_id: number | null;
  problem: string;
};

export type AgentLedgerVerification = {
  organization_id: number;
  rows: number;
  ok: boolean;
  issues: AgentLedgerIssue[];
  head_position: number | null;
  head_fingerprint: string | null;
  verified_at: string;
};

export type AgentLedgerFilters = {
  tool_name?: string;
  is_error?: boolean;
  limit?: number;
  offset?: number;
};

export function useToolsCatalog(isEnabled: boolean) {
  return useQuery<ToolDetail[]>({
    queryKey: ["tools-catalog"],
    enabled: isEnabled,
    queryFn: async () => (await apiClient.get<ToolDetail[]>("/tools")).data,
  });
}

export function useAgentLedger(isEnabled: boolean, filters: AgentLedgerFilters) {
  return useQuery<AgentLedgerPage>({
    queryKey: ["agent-ledger", filters],
    enabled: isEnabled,
    queryFn: async () =>
      (
        await apiClient.get<AgentLedgerPage>("/agent-ledger", {
          params: {
            ...(filters.tool_name ? { tool_name: filters.tool_name } : {}),
            ...(filters.is_error !== undefined ? { is_error: filters.is_error } : {}),
            limit: filters.limit ?? 20,
            offset: filters.offset ?? 0,
          },
        })
      ).data,
  });
}

export function useVerifyAgentLedger() {
  return useMutation<AgentLedgerVerification, unknown, void>({
    mutationFn: async () => (await apiClient.post<AgentLedgerVerification>("/agent-ledger/verify")).data,
  });
}
