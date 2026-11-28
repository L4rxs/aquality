// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F10a (bloque 5): hooks principales de tareas largas — auditoría, visitas y
// reportes — con la política común de espera (paso 0).
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useProyectoAuditoria } from "./useAuditoria";
import { usePlan } from "./useVisitas";
import { useReportes } from "./useReportes";
import { apiClient } from "@/lib/api/client";
import { crearEnvoltorio, errorHttp } from "@/test/utilidades";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);

async function avanzar(ms: number) {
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

describe("useProyectoAuditoria", () => {
  it("sondea mientras la auditoría corre y se detiene al terminar", async () => {
    const proyecto = (estado: string) => ({ data: { id: 1, ultima_auditoria: { id: 7, estado } } });
    get.mockResolvedValueOnce(proyecto("ejecutando")).mockResolvedValue(proyecto("completado"));
    const { Envoltorio } = crearEnvoltorio();
    const { result } = renderHook(() => useProyectoAuditoria(1), { wrapper: Envoltorio });
    await waitFor(() => expect(result.current.data?.ultima_auditoria?.estado).toBe("ejecutando"));
    await avanzar(2500);
    await waitFor(() => expect(result.current.data?.ultima_auditoria?.estado).toBe("completado"));
    const llamadas = get.mock.calls.length;
    await avanzar(10_000);
    expect(get.mock.calls.length).toBe(llamadas);
    expect(result.current.errorEspera).toBeNull();
  });

  it("una auditoría que nunca termina vence el plazo con un mensaje claro", async () => {
    get.mockResolvedValue({ data: { id: 1, ultima_auditoria: { id: 8, estado: "ejecutando" } } });
    const { Envoltorio } = crearEnvoltorio();
    const { result } = renderHook(() => useProyectoAuditoria(1), { wrapper: Envoltorio });
    await waitFor(() => expect(result.current.data).toBeDefined());
    await avanzar(66 * 60_000);
    await waitFor(() => expect(result.current.errorEspera).toMatch(/no terminó en 65 min/));
  });
});

describe("usePlan (visitas)", () => {
  it("con 502 persistentes durante la simulación expone el error y se puede reintentar", async () => {
    const plan = (estado: string) => ({
      data: { id: 3, simulacion: { estado, hora: 9, calculada_en: null }, puntos: [], enlaces: [] },
    });
    get.mockResolvedValueOnce(plan("ejecutando")).mockRejectedValue(errorHttp(502));
    const { Envoltorio } = crearEnvoltorio();
    const { result } = renderHook(() => usePlan(3), { wrapper: Envoltorio });
    await waitFor(() => expect(result.current.data?.simulacion.estado).toBe("ejecutando"));
    await avanzar(30_000);
    await waitFor(() => expect(result.current.errorEspera).toMatch(/502/));
    get.mockResolvedValue(plan("lista"));
    act(() => result.current.reintentar());
    await waitFor(() => expect(result.current.data?.simulacion.estado).toBe("lista"));
  });
});

describe("useReportes", () => {
  it("un 502 al seguir la tarea no la da por fallida: muestra el error y deja volver a consultar", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/reportes/historial") return { data: { total: 0, datos: [] } };
      throw errorHttp(502);
    });
    post.mockResolvedValue({ data: { task_id: "rep-1" } });
    const { Envoltorio } = crearEnvoltorio();
    const { result } = renderHook(() => useReportes("cerete"), { wrapper: Envoltorio });
    act(() => result.current.generar());
    await waitFor(() => expect(result.current.estado).toBe("generando"));
    await avanzar(30_000);
    await waitFor(() => expect(result.current.estado).toBe("error"));
    expect(result.current.errorGeneracion).toMatch(/502/);
    expect(result.current.reconsultar).toBeTypeOf("function");

    get.mockImplementation(async (url: string) =>
      url === "/reportes/historial" ? { data: { total: 1, datos: [] } } : { data: { state: "SUCCESS" } }
    );
    act(() => result.current.reconsultar?.());
    await waitFor(() => expect(result.current.estado).toBe("idle"));
    expect(post).toHaveBeenCalledTimes(1); // no se generó otro reporte
  });
});
