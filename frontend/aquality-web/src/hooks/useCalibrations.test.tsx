// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Paso 0 de F10a: el seguimiento de la calibración no puede quedarse en
// "Calibración en cola…" si el servidor responde 502.
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useCalibrationTask } from "./useCalibrations";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  get.mockReset();
});
afterEach(() => vi.useRealTimers());

describe("useCalibrationTask", () => {
  it("con 502 persistentes expone el error y 'volver a consultar' retoma la misma tarea", async () => {
    get.mockRejectedValue(errorHttp(502));
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useCalibrationTask("cal-1"), { wrapper: Wrapper });

    await act(async () => {
      await vi.advanceTimersByTimeAsync(20_000);
    });
    await waitFor(() => expect(result.current.waitError).toMatch(/502/));

    get.mockResolvedValue({ data: { state: "SUCCESS", db_status: "COMPLETED", result: { status: "calibrado" } } });
    act(() => result.current.retry());
    await waitFor(() => expect(result.current.data?.db_status).toBe("COMPLETED"));
    expect(result.current.waitError).toBeNull();
    expect(get).toHaveBeenLastCalledWith("/tasks/cal-1");
  });
});
