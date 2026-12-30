// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// E1a: the panel shows what the server says: its hours, its error and why there is no forecast.
import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useForecast } from "./useForecast";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/hooks/useActiveNetworkId", () => ({ useActiveNetworkId: () => 7 }));
const get = vi.mocked(apiClient.get);

function answer(forecast: unknown) {
  get.mockImplementation(async (url: string) => {
    if (url === "/analytics/forecast") return { data: forecast };
    // The simulation ended two days before the forecast
    return { data: { points: [{ timestamp: "2026-01-01T00:00:00Z", demand_lps: 99 }] } };
  });
}

beforeEach(() => get.mockReset());

describe("useForecast (E1a / E1c2)", () => {
  it("usa las horas del servidor, no las cuenta desde la última simulación", async () => {
    answer({
      network_id: 7,
      is_available: true,
      analytics_enabled: false,
      message: null,
      sensors: [
        {
          node_id: "N-SYN",
          message: "Ningún modelo supera repetir la semana anterior",
          run: {
            id: 42,
            node_id: "N-SYN",
            model: "seasonal_naive_168",
            baseline_model: "seasonal_naive_168",
            validation_windows: 7,
            mae: 1.5,
            baseline_mae: 1.5,
            beats_baseline: false,
            message: "Ningún modelo supera repetir la semana anterior",
            metrics: {
              seasonal_naive_168: { mae: 1.5, wape: 0.125, smape: 0.14, mase: 1.0 },
            },
            created_at: "2026-01-03T10:40:00Z",
          },
          hours: [{ timestamp: "2026-01-03T10:00:00Z", demand_ls: 12.5 }],
        },
      ],
    });
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useForecast("N-SYN"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const data = result.current.data!;
    expect(data.prediction.map((p) => [p.timestamp, p.predicted_demand_ls])).toEqual([["2026-01-03T10:00:00Z", 12.5]]);
    expect(data.modelVersion).toBe("Repetir la semana anterior");
    expect(data.analytics_enabled).toBe(false);
    expect([data.validation_mae, data.baseline_mae, data.beats_baseline]).toEqual([1.5, 1.5, false]);
    expect(data.validation_wape_pct).toBeCloseTo(12.5);
    expect(data.validation_smape_pct).toBeCloseTo(14.0);
    expect(data.validation_mase).toBe(1.0);
    expect(data.validation_windows).toBe(7);
    expect(data.message).toMatch(/Ningún modelo supera/);
    expect(data.validation_rmse).toBeNull();
  });

  it("sin pronóstico entrega el motivo y ninguna cifra", async () => {
    const reason = "Sin datos suficientes: el pronóstico necesita 672 horas seguidas de caudal medido y hay 24";
    answer({
      network_id: 7,
      is_available: false,
      analytics_enabled: false,
      message: reason,
      sensors: [{ node_id: "N-SYN", run: null, hours: [], message: reason }],
    });
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useForecast("N-SYN"), { wrapper: Wrapper });
    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const data = result.current.data!;
    expect(data.prediction).toEqual([]);
    expect(data.analytics_enabled).toBe(false);
    expect([data.modelVersion, data.validation_mae, data.beats_baseline]).toEqual([null, null, null]);
    expect([data.validation_wape_pct, data.validation_smape_pct, data.validation_mase, data.validation_windows]).toEqual([
      null,
      null,
      null,
      null,
    ]);
    expect(data.message).toBe(reason);
  });

  it("si la API falla, queda en error y no muestra un pronóstico", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/analytics/forecast") throw errorHttp(500);
      return { data: { points: [] } };
    });
    const { Wrapper } = createWrapper();
    const { result } = renderHook(() => useForecast("N-SYN"), { wrapper: Wrapper });
    // As in the app, it tries once more (1 s later) before giving up
    await waitFor(() => expect(result.current.isError).toBe(true), { timeout: 5000 });
    expect(result.current.data).toBeUndefined();
  });
});
