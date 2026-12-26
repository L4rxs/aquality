// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Paso 0 de F10a: un 502 o un tiempo agotado durante "Analizar un cierre" debe
// mostrarse como error con opción de reintentar; nunca una espera indefinida.
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useShutdownAnalysis } from "./useShutdownAnalysis";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp, timedOutError } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));

const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);
const PIPES = { data: { type: "FeatureCollection", count: 0, features: [] } };
const IN_PROGRESS = { data: { state: "STARTED", db_status: "IN_PROGRESS", error: null, result: null } };

function mount() {
  const { Wrapper } = createWrapper();
  return renderHook(() => useShutdownAnalysis("P1", 1), { wrapper: Wrapper });
}

/** Avanza los relojes falsos y deja correr las promesas. */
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
afterEach(() => {
  vi.useRealTimers();
});

describe("useShutdownAnalysis ante fallos del proxy", () => {
  it("un 502 al encolar muestra el error y reintentar vuelve a enviar el análisis", async () => {
    get.mockImplementation(async (url: string) => (url.startsWith("/tasks/") ? IN_PROGRESS : PIPES));
    post.mockRejectedValueOnce(errorHttp(502)).mockResolvedValueOnce({ data: { task_id: "t-1" } });

    const { result } = mount();
    await waitFor(() => expect(result.current.phase).toBe("error"));
    expect(result.current.error).toMatch(/502/);

    act(() => result.current.retry());
    await waitFor(() => expect(result.current.phase).toBe("simulando"));
    expect(post).toHaveBeenCalledTimes(2);
  });

  it("502 repetidos al sondear: reintenta pocas veces, se detiene y muestra el error", async () => {
    post.mockResolvedValue({ data: { task_id: "t-2" } });
    get.mockImplementation(async (url: string) => {
      if (url.startsWith("/tasks/")) throw errorHttp(502);
      return PIPES;
    });

    const { result } = mount();
    await waitFor(() => expect(get).toHaveBeenCalledWith("/tasks/t-2"));
    expect(result.current.phase).toBe("simulando"); // durante los reintentos
    await advance(20_000);
    await waitFor(() => expect(result.current.phase).toBe("error"));
    expect(result.current.error).toMatch(/Error del servidor \(502\).*reintentó/);

    // Ya no se sigue consultando por su cuenta
    const calls = get.mock.calls.filter(([u]) => String(u).startsWith("/tasks/")).length;
    await advance(30_000);
    expect(get.mock.calls.filter(([u]) => String(u).startsWith("/tasks/")).length).toBe(calls);

    // Reintentar retoma el sondeo de la MISMA tarea (sin volver a encolar)
    get.mockImplementation(async (url: string) =>
      url.startsWith("/tasks/")
        ? { data: { state: "SUCCESS", db_status: "COMPLETED", error: null, result: { status: "completado", pipe_id: "P1", nodes: [], summary: {}, isolation: {} } } }
        : PIPES
    );
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.phase).toBe("listo"));
    expect(post).toHaveBeenCalledTimes(1);
  });

  it("un tiempo agotado persistente también termina en error explicado", async () => {
    post.mockResolvedValue({ data: { task_id: "t-3" } });
    get.mockImplementation(async (url: string) => {
      if (url.startsWith("/tasks/")) throw timedOutError();
      return PIPES;
    });
    const { result } = mount();
    await advance(20_000);
    await waitFor(() => expect(result.current.phase).toBe("error"));
    expect(result.current.error).toMatch(/tardó demasiado/);
  });

  it("una tarea que nunca termina vence su plazo en vez de esperar para siempre", async () => {
    post.mockResolvedValue({ data: { task_id: "t-4" } });
    get.mockImplementation(async (url: string) => (url.startsWith("/tasks/") ? IN_PROGRESS : PIPES));
    const { result } = mount();
    await waitFor(() => expect(result.current.phase).toBe("simulando"));
    await advance(8 * 60_000);
    await waitFor(() => expect(result.current.phase).toBe("error"));
    expect(result.current.error).toMatch(/no terminó en 7 min/);
  });
});
