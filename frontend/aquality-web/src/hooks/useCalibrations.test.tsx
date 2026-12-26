// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Paso 0 de F10a: el seguimiento de la calibración no puede quedarse en
// "Calibración en cola…" si el servidor responde 502.
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useTareaCalibracion } from "./useCalibrations";
import { apiClient } from "@/lib/api/client";
import { crearEnvoltorio, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  get.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("useTareaCalibracion", () => {
  it("con 502 persistentes expone el error y 'volver a consultar' retoma la misma tarea", async () => {
    get.mockRejectedValue(errorHttp(502));
    const { Envoltorio } = crearEnvoltorio();
    const { result } = renderHook(() => useTareaCalibracion("cal-1"), { wrapper: Envoltorio });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(20_000);
    });
    await waitFor(() => expect(result.current.errorEspera).toMatch(/502/));

    get.mockResolvedValue({ data: { state: "SUCCESS", estado_db: "COMPLETED", result: { estado: "calibrado" } } });
    act(() => result.current.reintentar());
    await waitFor(() => expect(result.current.data?.estado_db).toBe("COMPLETED"));
    expect(result.current.errorEspera).toBeNull();
    expect(get).toHaveBeenLastCalledWith("/tareas/cal-1");
  });
});
