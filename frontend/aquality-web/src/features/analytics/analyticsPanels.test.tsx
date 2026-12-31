// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ForecastPanel from "@/features/nhits/ForecastPanel";
import NightFlowPanel from "@/features/analytics/NightFlowPanel";
import IpufBalancePanel from "@/features/analytics/IpufBalancePanel";
import BalanceDashboard from "@/features/water-balance/BalanceDashboard";
import AnomalyTable from "@/features/stumpy/AnomalyTable";
import AlarmQueue from "@/features/overview/components/AlarmQueue";
import EventTape from "@/features/overview/components/EventTape";
import MapAlarmPanel from "@/features/map/MapAlarmPanel";
import { apiClient } from "@/lib/api/client";
import type { Anomaly } from "@/hooks/useAnomalies";
import { createWrapper, errorHttp } from "@/test/utilities";

const mockUserRole = vi.hoisted(() => ({ current: "ingeniero" }));
const mockMapState = vi.hoisted(() => ({
  selectElement: vi.fn(),
  setNetworkId: vi.fn(),
  selectedNetworkId: 1,
}));

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/hooks/useActiveNetworkId", () => ({ useActiveNetworkId: () => 1 }));
vi.mock("@/hooks/useNetworks", () => ({
  useNetworkCode: () => "cerete",
  useNetworks: () => ({ data: [{ id: 1, code: "cerete", name: "Cereté" }] }),
}));
vi.mock("@/hooks/useCurrentUser", () => ({
  useCurrentUser: () => ({ data: { id: 10, username: "prueba", full_name: "Prueba", role_name: mockUserRole.current } }),
  can: (user: { role_name: string } | null | undefined, roles: string[]) => !!user && roles.includes(user.role_name),
}));
vi.mock("@/store/mapStore", () => ({
  useMapStore: (sel?: (s: typeof mockMapState) => unknown) => (sel ? sel(mockMapState) : mockMapState),
}));
vi.mock("@/store/mapInstanceStore", () => ({
  useMapInstanceStore: (sel?: (s: { mapInstance: null }) => unknown) =>
    sel ? sel({ mapInstance: null }) : { mapInstance: null },
}));
vi.mock("@/store/scenarioStore", () => ({
  useScenarioStore: (sel?: (s: { simulationDate: string; simulationHour: number }) => unknown) => {
    const state = { simulationDate: "2026-12-30", simulationHour: 1439 };
    return sel ? sel(state) : state;
  },
}));
vi.mock("@/store/alarmAckStore", () => ({
  useAlarmAckStore: (sel?: (s: { acks: Record<number, string>; acknowledge: () => void }) => unknown) => {
    const state = { acks: {}, acknowledge: vi.fn() };
    return sel ? sel(state) : state;
  },
}));
vi.mock("@/store/uiStore", () => ({
  useUIStore: (sel?: (s: { activeAlarmCount: number; setMapFocusTarget: () => void }) => unknown) => {
    const state = { activeAlarmCount: 2, setMapFocusTarget: vi.fn() };
    return sel ? sel(state) : state;
  },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/features/nhits/NodeSelector", () => ({
  default: function MockNodeSelector({ onNodeChange }: { onNodeChange: (id: string) => void }) {
    React.useEffect(() => {
      onNodeChange("J-1");
    }, [onNodeChange]);
    return <div>Selector J-1</div>;
  },
}));
vi.mock("@/features/nhits/ForecastChart", () => ({
  default: () => <div data-testid="forecast-chart">Grafico pronostico</div>,
}));
vi.mock("@/features/water-balance/FlowZones", () => ({
  default: () => <div data-testid="flow-zones">Tramos</div>,
}));
vi.mock("@/hooks/usePressureThresholds", () => ({ usePressureThresholds: () => ({ data: undefined }) }));
vi.mock("@/hooks/usePressureStatus", () => ({ usePressureStatus: () => ({ data: undefined, isError: false }) }));

const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);

class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", MockResizeObserver);

beforeEach(() => {
  mockUserRole.current = "ingeniero";
  get.mockReset();
  post.mockReset();
});

afterEach(cleanup);

describe("ForecastPanel (E1c2)", () => {
  it("muestra métricas reales, aviso ▲ cuando no supera referencia y estado apagado", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/analytics/forecast") {
        return {
          data: {
            network_id: 1,
            is_available: true,
            analytics_enabled: false,
            message: null,
            sensors: [
              {
                node_id: "J-1",
                message: "Ningún modelo supera repetir la semana anterior",
                run: {
                  id: 1,
                  node_id: "J-1",
                  model: "seasonal_naive_168",
                  baseline_model: "seasonal_naive_168",
                  validation_windows: 6,
                  mae: 2.1,
                  baseline_mae: 2.0,
                  beats_baseline: false,
                  message: "Ningún modelo supera repetir la semana anterior",
                  metrics: { seasonal_naive_168: { mae: 2.1, wape: 0.14, smape: 0.15, mase: 1.05 } },
                  created_at: "2026-12-29T10:00:00Z",
                },
                hours: [{ timestamp: "2026-12-29T11:00:00Z", demand_ls: 10.5 }],
              },
            ],
          },
        };
      }
      return { data: { points: [{ timestamp: "2026-12-29T10:00:00Z", demand_lps: 9.2 }] } };
    });
    const { Wrapper } = createWrapper();
    render(<ForecastPanel />, { wrapper: Wrapper });
    expect((await screen.findByTestId("forecast-baseline-notice")).textContent).toMatch(/▲/);
    expect(screen.getByText(/apagado en esta instalación/i)).toBeTruthy();
    expect(screen.getByText(/14,0 % \/ 15,0 %/)).toBeTruthy();
    expect(screen.getByText(/Ventanas de validación: 6/)).toBeTruthy();
  });

  it("muestra sin sensores, sin permiso (403) y error de red", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/analytics/forecast") {
        return {
          data: {
            network_id: 1,
            is_available: false,
            analytics_enabled: false,
            message: "Sin datos de sensores: el pronóstico requiere telemetría real",
            sensors: [{ node_id: "J-1", run: null, hours: [], message: "Sin datos de sensores: el pronóstico requiere telemetría real" }],
          },
        };
      }
      return { data: { points: [] } };
    });
    const w1 = createWrapper();
    render(<ForecastPanel />, { wrapper: w1.Wrapper });
    expect((await screen.findByTestId("ia-sin-sensores")).textContent).toContain(
      "Sin datos de sensores: el pronóstico requiere telemetría real"
    );
    cleanup();

    get.mockRejectedValue(errorHttp(403, "Rol no autorizado"));
    const w2 = createWrapper();
    render(<ForecastPanel />, { wrapper: w2.Wrapper });
    expect(await screen.findByText(/Sin permiso para consultar el pronóstico/i, {}, { timeout: 5000 })).toBeTruthy();
    cleanup();

    get.mockRejectedValue(errorHttp(500, "Fallo interno"));
    const w3 = createWrapper();
    render(<ForecastPanel />, { wrapper: w3.Wrapper });
    expect(await screen.findByText(/No se pudo consultar el pronóstico/i, {}, { timeout: 5000 })).toBeTruthy();
  });
});

describe("NightFlowPanel (E1c2)", () => {
  it("muestra línea base, CUSUM sobre límite ▲ y motivo de noches incompletas", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/analytics/night-flow") {
        return {
          data: {
            network_id: 1,
            analytics_enabled: false,
            unit: "L/s",
            cusum_k: 0.5,
            cusum_h: 5.0,
            message: null,
            sensors: [
              {
                node_id: "Q-1",
                baseline: { median: 4.2, sigma: 0.6, days: 56, since: "2026-10-01", until: "2026-11-25" },
                is_over_limit: true,
                first_day_over_limit: "2026-12-20",
                message: null,
                nights: [
                  {
                    night: "2026-12-28",
                    min_flow: null,
                    min_flow_at: null,
                    measured_hours: 1,
                    required_hours: 2,
                    window_start_hour: 2,
                    window_end_hour: 5,
                    reason: "Solo 1 de 2 horas medidas",
                    cusum: null,
                  },
                  {
                    night: "2026-12-29",
                    min_flow: 7.4,
                    min_flow_at: "2026-12-29T07:00:00Z",
                    measured_hours: 3,
                    required_hours: 2,
                    window_start_hour: 2,
                    window_end_hour: 5,
                    reason: null,
                    cusum: 6.8,
                  },
                ],
              },
            ],
          },
        };
      }
      return { data: { network_id: 1, analytics_enabled: false, total: 0, detections: [], last_run_at: null, not_evaluated: [], message: null } };
    });
    const { Wrapper } = createWrapper();
    render(<NightFlowPanel networkId={1} />, { wrapper: Wrapper });
    expect(await screen.findByText(/4,20 L\/s/)).toBeTruthy();
    expect(screen.getAllByText(/▲/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Solo 1 de 2 horas medidas/)).toBeTruthy();
    expect(screen.getByText(/analítica automática está apagada/i)).toBeTruthy();
  });

  it("muestra vacío y 403", async () => {
    get.mockResolvedValue({ data: { network_id: 1, analytics_enabled: false, unit: "L/s", cusum_k: null, cusum_h: null, message: "Sin sensores de caudal", sensors: [] } });
    const w1 = createWrapper();
    render(<NightFlowPanel networkId={1} />, { wrapper: w1.Wrapper });
    expect(await screen.findByText("Sin datos de caudal nocturno")).toBeTruthy();
    cleanup();

    get.mockRejectedValue(errorHttp(403, "Sin acceso"));
    const w2 = createWrapper();
    render(<NightFlowPanel networkId={1} />, { wrapper: w2.Wrapper });
    expect(
      await screen.findByText(/No tienes permiso para consultar el caudal nocturno/i, {}, { timeout: 5000 })
    ).toBeTruthy();
  });
});

describe("IpufBalancePanel (E1c2)", () => {
  const sampleRow = {
    id: 12,
    network_id: 1,
    sector_id: null,
    sector_name: null,
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    inflow_m3: 10000,
    inflow_source: "macromedicion",
    billed_m3: 7500,
    billed_subscribers: 350,
    ipuf: null,
    formula_version: null,
    ipuf_reference: null,
    reference_rule: null,
    replaces_id: null,
    replaced_by_id: null,
    is_current: true,
    note: null,
    created_by: 1,
    created_at: "2026-12-01T12:00:00Z",
    message: "IPUF: fórmula pendiente de confirmar contra el texto oficial",
  };

  it("avisa fórmula pendiente, permite corregir con replaces_id como ingeniero y es solo lectura para gerencia", async () => {
    get.mockResolvedValue({
      data: {
        network_id: 1,
        analytics_enabled: false,
        formula_available: false,
        message: "IPUF: fórmula pendiente de confirmar contra el texto oficial",
        balances: [sampleRow],
      },
    });
    post.mockResolvedValue({ data: { ...sampleRow, id: 13, replaces_id: 12, billed_m3: 7800 } });

    const w1 = createWrapper();
    render(<IpufBalancePanel networkId={1} />, { wrapper: w1.Wrapper });
    expect((await screen.findByTestId("ipuf-formula-notice")).textContent).toContain(
      "IPUF: fórmula pendiente de confirmar contra el texto oficial"
    );
    expect(await screen.findByText("Sin datos")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Corregir" }));
    expect(screen.getByText("Corregir registro #12")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Volumen facturado agregado (m³)"), { target: { value: "7.800,5" } });
    fireEvent.click(screen.getByRole("button", { name: "Revisar corrección" }));
    // Nothing is stored until the figures, as understood, are confirmed
    expect(post).not.toHaveBeenCalled();
    expect(screen.getByTestId("ipuf-review").textContent).toMatch(/Entrada: 10\.000 m³Facturado: 7\.800,5 m³Suscriptores: 350/);
    fireEvent.click(screen.getByRole("button", { name: "Confirmar y guardar" }));

    await waitFor(() =>
      expect(post).toHaveBeenCalledWith(
        "/analytics/ipuf-balance",
        expect.objectContaining({ network_id: 1, replaces_id: 12, billed_m3: 7800.5, inflow_source: "macromedicion" })
      )
    );
    cleanup();

    mockUserRole.current = "gerencia";
    const w2 = createWrapper();
    render(<IpufBalancePanel networkId={1} />, { wrapper: w2.Wrapper });
    expect(await screen.findByText("Vigente")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Revisar/ })).toBeNull();
  });

  it("entiende los miles con punto, rechaza lo ambiguo y avisa si se facturó más de lo que entró", async () => {
    const withDecimals = { ...sampleRow, inflow_m3: 10000.125 };
    get.mockResolvedValue({
      data: { network_id: 1, analytics_enabled: false, formula_available: false, message: "x", balances: [withDecimals] },
    });
    const { Wrapper } = createWrapper();
    render(<IpufBalancePanel networkId={1} />, { wrapper: Wrapper });
    fireEvent.click(await screen.findByRole("button", { name: "Corregir" }));
    const inflow = screen.getByLabelText("Volumen de entrada (m³)") as HTMLInputElement;
    const review = () => fireEvent.click(screen.getByRole("button", { name: "Revisar corrección" }));
    expect(inflow.value).toBe("10000,125");

    fireEvent.change(inflow, { target: { value: "12.5" } });
    review();
    expect(screen.getByRole("alert").textContent).toContain("los miles con punto y los decimales con coma");
    expect(screen.queryByTestId("ipuf-review")).toBeNull();

    fireEvent.change(inflow, { target: { value: "1.250.000,5" } });
    review();
    expect(screen.getByTestId("ipuf-review").textContent).toContain("Entrada: 1.250.000,5 m³");
    expect(screen.queryByText(/Lo facturado es mayor/)).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Volver a editar" }));
    fireEvent.change(inflow, { target: { value: "500" } });
    review();
    expect(screen.getByText(/Lo facturado es mayor que lo que entró/)).toBeTruthy();
    expect(post).not.toHaveBeenCalled();
  });

  it("muestra aviso 403 para operador", async () => {
    mockUserRole.current = "operador";
    get.mockRejectedValue(errorHttp(403, "Sin permiso"));
    const { Wrapper } = createWrapper();
    render(<IpufBalancePanel networkId={1} />, { wrapper: Wrapper });
    expect(await screen.findByTestId("ipuf-forbidden", {}, { timeout: 5000 })).toBeTruthy();
  });
});

describe("BalanceDashboard (E1c2)", () => {
  it("usa el umbral de la API, rotula datos simulados y no menciona SSPD", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/water-balance/nrw") {
        return {
          data: {
            total: 1,
            nrw_limit_pct: 22,
            data: [
              {
                timestamp: "2026-12-29T12:00:00Z",
                network: "Cereté",
                inflow_ls: 100,
                billed_ls: 75,
                lost_ls: 25,
                nrw_pct: 25,
                technical_alert: true,
                simulated_min_demand_lps: 18.5,
              },
            ],
          },
        };
      }
      return { data: { network_id: 1, analytics_enabled: false, formula_available: false, message: "IPUF: fórmula pendiente de confirmar contra el texto oficial", balances: [] } };
    });
    const { Wrapper } = createWrapper();
    const { container } = render(<BalanceDashboard />, { wrapper: Wrapper });
    expect(await screen.findByText(/IANC medido con macromedición y facturación/i)).toBeTruthy();
    expect(screen.getByText(/umbral técnico hasta 22 %/i)).toBeTruthy();
    expect(screen.getByText(/Demanda mínima simulada:/i)).toBeTruthy();
    expect(screen.getByText(/18,50 L\/s/)).toBeTruthy();
    expect(container.textContent).not.toMatch(/SSPD/i);
  });

  it("un balance del modelo no muestra pérdidas ni un 0 % falso", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/water-balance/nrw") {
        return {
          data: {
            total: 1,
            nrw_limit_pct: 30,
            data: [{ timestamp: "2026-12-29T12:00:00Z", network: "Cereté", inflow_ls: 100, billed_ls: 100, lost_ls: null, nrw_pct: null, technical_alert: false, simulated_min_demand_lps: 40 }],
          },
        };
      }
      return { data: { network_id: 1, analytics_enabled: false, formula_available: false, message: "x", balances: [] } };
    });
    const { Wrapper } = createWrapper();
    const { container } = render(<BalanceDashboard />, { wrapper: Wrapper });
    expect(await screen.findByText(/El modelo no puede medir pérdidas/)).toBeTruthy();
    expect(screen.getAllByText("Sin datos").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryAllByTestId("puntero")).toHaveLength(0);
    expect(screen.queryByRole("region", { name: "Tendencia del IANC" })).toBeNull();
    expect(container.textContent).not.toMatch(/0,00? %/);
  });

  it("maneja umbral nulo y 403 de operador", async () => {
    get.mockImplementation(async (url: string) => {
      if (url === "/water-balance/nrw") {
        return {
          data: {
            total: 1,
            nrw_limit_pct: null,
            data: [{ timestamp: "2026-12-29T12:00:00Z", network: "Cereté", inflow_ls: 100, billed_ls: 75, lost_ls: 25, nrw_pct: 25, technical_alert: false, simulated_min_demand_lps: null }],
          },
        };
      }
      return { data: { network_id: 1, analytics_enabled: false, formula_available: false, message: "IPUF: fórmula pendiente de confirmar contra el texto oficial", balances: [] } };
    });
    const w1 = createWrapper();
    render(<BalanceDashboard />, { wrapper: w1.Wrapper });
    expect(await screen.findByText(/Sin umbral técnico configurado/i)).toBeTruthy();
    cleanup();

    mockUserRole.current = "operador";
    get.mockRejectedValue(errorHttp(403, "Sin permiso"));
    const w2 = createWrapper();
    render(<BalanceDashboard />, { wrapper: w2.Wrapper });
    expect(
      await screen.findByText(/No tienes permiso para consultar el balance hídrico global/i, {}, { timeout: 5000 })
    ).toBeTruthy();
  });
});

describe("Rótulos de alertas E1b", () => {
  // On the simulated day of the scenarioStore mock: with the real date the panel hides them as future ones
  const analyticsAnomalies: Anomaly[] = [
    {
      id: 101,
      node_id: "Q-NOCHE",
      origin: "analitica",
      type: "caudal_nocturno_alto",
      severity: "warning",
      description: "Caudal sobre línea base en Q-NOCHE",
      discord_score: 6.2,
      reference: 5.0,
      created_at: "2026-12-30T12:00:00-05:00",
      lat: 8.88,
      lon: -75.79,
    },
    {
      id: 102,
      node_id: "P-RESIDUO",
      origin: "analitica",
      type: "residuo_persistente",
      severity: "warning",
      description: "Diferencia sostenida en P-RESIDUO",
      discord_score: 11.4,
      reference: 10.0,
      created_at: "2026-12-30T12:00:00-05:00",
      lat: 8.89,
      lon: -75.8,
    },
  ];

  it("muestra nombres en español en AnomalyTable, AlarmQueue, EventTape y MapAlarmPanel", async () => {
    const w = createWrapper();
    render(<AnomalyTable data={analyticsAnomalies} onSelectAnomaly={vi.fn()} />, { wrapper: w.Wrapper });
    expect(screen.getByPlaceholderText("Buscar nodo o tipo...")).toBeTruthy();
    cleanup();

    render(<AlarmQueue anomalies={analyticsAnomalies} networkId={1} />, { wrapper: w.Wrapper });
    expect(screen.getByText("Caudal nocturno alto")).toBeTruthy();
    expect(screen.getByText("Posible fuga por diferencia con el modelo")).toBeTruthy();
    cleanup();

    render(<EventTape anomalies={analyticsAnomalies} events={[]} />, { wrapper: w.Wrapper });
    expect(screen.getByText(/Caudal nocturno alto en Q-NOCHE/)).toBeTruthy();
    expect(screen.getByText(/Posible fuga por diferencia con el modelo en P-RESIDUO/)).toBeTruthy();
    cleanup();

    get.mockImplementation(async (_url: string, cfg?: { params?: { origin?: string } }) => {
      const origin = cfg?.params?.origin;
      if (origin === "analitica") {
        return {
          data: {
            alerts: analyticsAnomalies.map((a) => ({
              id: a.id,
              node_id: a.node_id,
              origin: "analitica",
              type: a.type,
              severity: a.severity,
              description: a.description,
              created_at: a.created_at,
              lat: a.lat,
              lon: a.lon,
              detail: { evidence: { cusum: a.discord_score }, parameters: { h: a.reference } },
            })),
          },
        };
      }
      return { data: { alerts: [] } };
    });
    render(<MapAlarmPanel />, { wrapper: w.Wrapper });
    expect(await screen.findByText("Caudal nocturno alto")).toBeTruthy();
    expect(screen.getByText("Posible fuga por diferencia con el modelo")).toBeTruthy();
  });
});
