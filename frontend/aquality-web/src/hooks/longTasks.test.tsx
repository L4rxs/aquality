// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F10a (bloque 5): hooks principales de tareas largas — auditoría, visitas y
// reportes — con la política común de espera (paso 0).
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuditProject } from "./useAudits";
import { usePlan } from "./useVisits";
import { useReports } from "./useReports";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  get.mockReset();
  post.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("useAuditProject", () => {
  it("sondea mientras la auditoría corre y se detiene al terminar", async () => {
    const project = (status: string) => ({ data: { id: 1, last_audit: { id: 7, status } } });
    get.mockResolvedValueOnce(project("ejecutando")).mockResolvedValue(project("completado"));
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useAuditProject(1), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data?.last_audit?.status).toBe("ejecutando"));
    await advance(2500);
    await waitFor(() => expect(result.current.data?.last_audit?.status).toBe("completado"));
    const calls = get.mock.calls.length;
    await advance(10_000);
    expect(get.mock.calls.length).toBe(calls);
    expect(result.current.waitError).toBeNull();
  });

  it("una auditoría que nunca termina vence el plazo con un mensaje claro", async () => {
    get.mockResolvedValue({ data: { id: 1, last_audit: { id: 8, status: "ejecutando" } } });
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useAuditProject(1), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data).toBeDefined());
    await advance(66 * 60_000);
    await waitFor(() => expect(result.current.waitError).toMatch(/no terminó en 65 min/));
  });
});

describe("usePlan (visitas)", () => {
  it("con 502 persistentes durante la simulación expone el error y se puede reintentar", async () => {
    const plan = (status: string) => ({
      data: { id: 3, simulation: { status, hour: 9, computed_at: null }, points: [], links: [] },
    });
    get.mockResolvedValueOnce(plan("ejecutando")).mockRejectedValue(errorHttp(502));
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => usePlan(3), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.data?.simulation.status).toBe("ejecutando"));
    await advance(30_000);
    await waitFor(() => expect(result.current.waitError).toMatch(/502/));
    get.mockResolvedValue(plan("lista"));
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.data?.simulation.status).toBe("lista"));
  });
});

describe("useReports", () => {
  it("un 502 al seguir la tarea no la da por fallida: muestra el error y deja volver a consultar", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/reports/history") return { data: { total: 0, data: [] } };
      throw errorHttp(502);
    });
    post.mockResolvedValue({ data: { task_id: "rep-1" } });
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useReports("cerete"), { wrapper: Wrapper });
    act(() => result.current.generate());
    await waitFor(() => expect(result.current.status).toBe("generando"));
    await advance(30_000);
    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.generationError).toMatch(/502/);
    expect(result.current.refetch).toBeTypeOf("function");

    get.mockImplementation(async (url: string) =>
      url === "/reports/history" ? { data: { total: 1, data: [] } } : { data: { state: "SUCCESS" } }
    );
    act(() => result.current.refetch?.());
    await waitFor(() => expect(result.current.status).toBe("idle"));
    expect(post).toHaveBeenCalledTimes(1); // no se generó otro reporte
  });
});
