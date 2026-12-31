// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ToolsPanel from "./ToolsPanel";

if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}

const mockUser = vi.hoisted(() => ({
  value: { data: { id: 1, username: "admin", role: "admin", organization_id: 1 } as Record<string, unknown> | undefined, isLoading: false },
}));
const apiGet = vi.hoisted(() => vi.fn());
const apiPost = vi.hoisted(() => vi.fn());

vi.mock("@/hooks/useCurrentUser", () => ({
  useCurrentUser: () => mockUser.value,
  can: (user: { role?: string } | undefined, roles: string[]) => !!user?.role && roles.includes(user.role),
}));

vi.mock("@/lib/api/client", () => ({
  apiClient: {
    get: (...args: unknown[]) => apiGet(...args),
    post: (...args: unknown[]) => apiPost(...args),
  },
}));

const SAMPLE_TOOL = {
  name: "query_regulation",
  title: "Consultar normativa hidráulica",
  description: "Consulta umbrales normativos vigentes (Res. 0330/2017).",
  version: "1.0.0",
  scope: "herramientas:leer",
  level: "A0",
  mode: "sincrona",
  read_only: true,
  requires_approval: false,
  celery_task: null,
  max_output_bytes: 64000,
  input_schema: { type: "object", properties: { parameter: { type: "string" } } },
  output_schema: { type: "object", properties: { rules: { type: "array" } } },
};

const SAMPLE_LEDGER = {
  items: [
    {
      id: 10,
      chain_position: 1,
      execution_id: "11111111-2222-3333-4444-555555555555",
      event_type: "llamada_herramienta",
      user_id: null,
      service_account_id: 4,
      question_sha256: null,
      tool_name: "query_regulation",
      tool_version: "1.0.0",
      idempotency_key: "a".repeat(64),
      input_sha256: "b".repeat(64),
      output_sha256: "c".repeat(64),
      is_error: false,
      model_profile: null,
      rules_version: "R-1234567890ab",
      model_version_id: null,
      approval: null,
      detail: { duration_ms: 12.4 },
      created_at: "2026-12-31T18:00:00+00:00",
      previous_fingerprint: "0".repeat(64),
      row_fingerprint: "d".repeat(64),
    },
  ],
  total: 1,
  limit: 20,
  offset: 0,
};

function renderPanel() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToolsPanel />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  mockUser.value = { data: { id: 1, username: "admin", role: "admin", organization_id: 1 }, isLoading: false };
});

describe("ToolsPanel", () => {
  it("rechaza al rol operador sin consultar el catálogo ni el registro", () => {
    mockUser.value = { data: { id: 2, username: "op", role: "operador", organization_id: 1 }, isLoading: false };
    renderPanel();
    expect(screen.getByTestId("tools-no-permission")).toBeTruthy();
    expect(apiGet).not.toHaveBeenCalled();
  });

  it("muestra el catálogo con esquemas plegables al ingeniero, sin registro ni botón de verificar", async () => {
    mockUser.value = { data: { id: 3, username: "ing", role: "ingeniero", organization_id: 1 }, isLoading: false };
    apiGet.mockResolvedValueOnce({ data: [SAMPLE_TOOL] });
    renderPanel();

    await waitFor(() => expect(screen.getByTestId("tool-card-query_regulation")).toBeTruthy());
    expect(screen.getByText("v1.0.0")).toBeTruthy();
    expect(screen.getByText("Nivel A0")).toBeTruthy();
    expect(screen.getByText(/Esquema de entrada/)).toBeTruthy();
    expect(screen.queryByTestId("agent-ledger-section")).toBeNull();
    expect(screen.queryByTestId("verify-chain-button")).toBeNull();
  });

  it("permite al admin ver el catálogo, los eventos del registro y verificar la cadena", async () => {
    apiGet.mockImplementation(async (url: string) => {
      if (url === "/tools") return { data: [SAMPLE_TOOL] };
      if (url === "/agent-ledger") return { data: SAMPLE_LEDGER };
      throw new Error(`Unexpected GET ${url}`);
    });
    apiPost.mockResolvedValueOnce({
      data: {
        organization_id: 1,
        rows: 1,
        ok: true,
        issues: [],
        head_position: 1,
        head_fingerprint: "d".repeat(64),
        verified_at: "2026-12-31T18:05:00+00:00",
      },
    });

    renderPanel();

    await waitFor(() => expect(screen.getByTestId("tool-card-query_regulation")).toBeTruthy());
    await waitFor(() => expect(screen.getByText("#1")).toBeTruthy());

    fireEvent.click(screen.getByTestId("verify-chain-button"));

    await waitFor(() => expect(screen.getByTestId("verify-chain-result")).toBeTruthy());
    expect(screen.getByText(/Cadena íntegra: 1 eventos verificados/)).toBeTruthy();
    expect(apiPost).toHaveBeenCalledWith("/agent-ledger/verify");
  });

  it("muestra estado vacío cuando no hay herramientas ni eventos", async () => {
    apiGet.mockImplementation(async (url: string) => {
      if (url === "/tools") return { data: [] };
      if (url === "/agent-ledger") return { data: { items: [], total: 0, limit: 20, offset: 0 } };
      throw new Error(`Unexpected GET ${url}`);
    });

    renderPanel();

    await waitFor(() => expect(screen.getByText(/No hay herramientas registradas/)).toBeTruthy());
    await waitFor(() => expect(screen.getByTestId("agent-ledger-empty")).toBeTruthy());
  });
});
