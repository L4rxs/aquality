// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Step 0 of F10a: the follow-up of the calibration cannot stay in "Calibración en cola…" if the
// server answers 502.
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useApproveCalibration, useCalibrationTask } from "./useCalibrations";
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

describe("useApproveCalibration (E0a)", () => {
  it("envía la contraseña de quien aprueba y expone el 403 sin perderlo", async () => {
    const post = vi.mocked(apiClient.post);
    post.mockRejectedValueOnce(errorHttp(403, "Contraseña incorrecta: no se registró la aprobación de la calibración"));
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useApproveCalibration(1), { wrapper: Wrapper });
    act(() => result.current.mutate({ id: 5, phrase: null, password: "errada" }));
    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(post).toHaveBeenCalledWith("/calibrations/5/approve", {
      confirm_without_validation: false, confirmation_text: null, password: "errada",
    });
  });
});
