// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api/client";
import { useMapStore } from "@/store/mapStore";
import { crearEnvoltorio } from "@/test/utilidades";
import type { ContingencyResult } from "@/hooks/useContingency";
import ContingencyResults, { hoursAndMinutes } from "./ContingencyResults";
import FailureForm from "./FailureForm";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);

const node = (id: string, state: string) => ({
  id, state, sector: "Norte", first_out_clock: "09:00", hours_out: 5, undelivered_m3: 180, failure_min_pressure_mwc: null, lon: -75.8, lat: 8.9,
});
const RESULT: ContingencyResult = {
  estado: "completado",
  network: { id: 1, code: "x", name: "Red de prueba" },
  failure: { element_type: "pump", element_ids: ["B1"], start_clock: "06:00", end_clock: "14:00", duration_h: 8, isolation_messages: [] },
  summary: { nodes: 3, without_service: 1, low_pressure: 0, already_without_service: 0, undelivered_m3: 180, first_out_clock: "09:00" },
  sectors: [{ name: "Norte", nodes: 3, nodes_without_service: 1, nodes_low_pressure: 0, first_out_clock: "09:00", max_hours_out: 5, undelivered_m3: 180 }],
  tanks: [
    { id: "T1", outcome: "empties", reserve_h: 2.91, usable_volume_m3: 157.1, empty_at_clock: "08:55" },
    { id: "T2", outcome: "no_data", reserve_h: null, usable_volume_m3: null },
    { id: "T3", outcome: "lasts", reserve_h: null, usable_volume_m3: 500 },
  ],
  restoration: { criterion: "Primero el de más volumen.", endorsed: false, order: [{ position: 1, name: "Norte", undelivered_m3: 180, first_out_clock: "09:00" }] },
  notice: "AVISO\nFecha: [escriba la fecha]",
  nodes: [node("A", "sin_servicio"), node("B", "con_caida"), node("C", "sin_cambio")],
  min_pressure_mwc: null,
  model: { version: 4, sha256: "a".repeat(64), simulated_at: "2026-12-23T17:00:00Z" },
  confidence: { total: 3, levels: { validado_campo: 0 } },
  simulation: { engine: "EPANET 2.2", demand_model: "PDD", full_demand_pressure_mwc: 5, unconverged_hours: [] },
};

function form(props: Partial<React.ComponentProps<typeof FailureForm>> = {}) {
  const onSimulate = vi.fn();
  const { Envoltorio } = crearEnvoltorio();
  render(
    <Envoltorio>
      <FailureForm
        networkId={1}
        elements={[{ type: "pump", id: "B1" }, { type: "pump", id: "B2" }, { type: "tank", id: "T1" }]}
        loading={false}
        busy={false}
        canRun
        onSimulate={onSimulate}
        {...props}
      />
    </Envoltorio>
  );
  return onSimulate;
}
const button = () => screen.getByRole("button", { name: "Simular la falla" });

beforeEach(() => {
  get.mockReset();
  useMapStore.setState({ selectedElement: null });
});

describe("FailureForm", () => {
  it("permite fallar varias bombas a la vez y exige una duración válida", () => {
    const onSimulate = form();
    expect(button()).toHaveProperty("disabled", true);
    fireEvent.click(screen.getByLabelText("B1"));
    fireEvent.click(screen.getByLabelText("B2"));
    fireEvent.change(screen.getByLabelText("Hora de la falla"), { target: { value: "6" } });
    fireEvent.change(screen.getByLabelText("Horas para repararla"), { target: { value: "73" } });
    expect(button()).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText("Horas para repararla"), { target: { value: "12" } });
    fireEvent.click(button());
    expect(onSimulate).toHaveBeenCalledWith({ element_type: "pump", element_ids: ["B1", "B2"], start_hour: 6, duration_h: 12 });
  });

  it("al cambiar de tipo olvida lo elegido y dice si la red no tiene ese elemento", () => {
    form();
    fireEvent.click(screen.getByLabelText("B1"));
    fireEvent.click(screen.getByLabelText("Captación"));
    expect(screen.getByText("El modelo de esta red no tiene captaciones.")).toBeTruthy();
    expect(button()).toHaveProperty("disabled", true);
  });

  it("una tubería tocada en el mapa queda elegida", async () => {
    get.mockResolvedValue({ data: { features: [{ properties: { id: "P1" } }, { properties: { id: "P2" } }] } });
    const onSimulate = form();
    fireEvent.click(screen.getByLabelText("Tubería"));
    await waitFor(() => expect(screen.getByRole("option", { name: "P2" })).toBeTruthy());
    act(() => useMapStore.setState({ selectedElement: { id: "P2", type: "tuberia", properties: {} } as never }));
    fireEvent.click(button());
    expect(onSimulate.mock.calls[0][0]).toMatchObject({ element_type: "pipe", element_ids: ["P2"] });
  });

  it("gerencia consulta pero no simula", () => {
    form({ canRun: false });
    expect(screen.queryByRole("button", { name: "Simular la falla" })).toBeNull();
    expect(screen.getByText(/Su rol puede consultar/)).toBeTruthy();
  });
});

describe("ContingencyResults", () => {
  it("dice quién se queda sin agua, la reserva y que es simulado y sin aval", () => {
    render(<ContingencyResults result={RESULT} />);
    expect(screen.getByText("■ 1 de 3 nudos se quedan sin agua, los primeros a las 09:00")).toBeTruthy();
    expect(screen.getByText(/Dura 2 h 55 min: se vacía a las 08:55/)).toBeTruthy();
    expect(screen.getByText("Alcanza para las 8 h de la falla")).toBeTruthy();
    expect(screen.getByText("Sin datos")).toBeTruthy(); // tanque sin dimensiones: nunca 0
    expect(screen.getByText(/Criterio propuesto, sin aval de un ingeniero/)).toBeTruthy();
    expect(screen.getByTestId("contingency-source").textContent).toMatch(/Resultado simulado, no medido\. Modelo versión 4/);
    expect(screen.getByTestId("contingency-source").textContent).toMatch(/Ningún nudo está validado/);
  });

  it("copia el aviso tal como quedó editado", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    render(<ContingencyResults result={RESULT} />);
    fireEvent.change(screen.getByLabelText("Aviso a usuarios"), { target: { value: "AVISO revisado" } });
    fireEvent.click(screen.getByRole("button", { name: "Copiar el aviso" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("AVISO revisado"));
  });

  it("sin afectados no hay orden ni aviso", () => {
    render(
      <ContingencyResults
        result={{ ...RESULT, notice: null, nodes: [], restoration: { ...RESULT.restoration, order: [] }, summary: { ...RESULT.summary, without_service: 0 } }}
      />
    );
    expect(screen.getByText("Ningún nudo se queda sin agua por esta falla")).toBeTruthy();
    expect(screen.queryByText("Aviso a usuarios")).toBeNull();
  });
});

it("hoursAndMinutes", () => {
  expect([2.91, 3, 0.5].map(hoursAndMinutes)).toEqual(["2 h 55 min", "3 h", "30 min"]);
});
