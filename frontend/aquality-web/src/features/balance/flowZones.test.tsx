// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "@/lib/api/client";
import { crearEnvoltorio } from "@/test/utilidades";
import type { FlowZone } from "@/hooks/useFlowZones";
import FlowZones from "./FlowZones";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }));
const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);

const NONE = { inflow_lps: null, outflow_lps: null, consumption_lps: null, loss_lps: null };
const zone = (change: Partial<FlowZone>): FlowZone => ({
  id: 1,
  name: "Norte",
  state: "loss",
  problem: null,
  tolerance_pct: 5,
  tolerance_set_by: "Ingeniera Ficticia",
  tolerance_set_at: "2026-12-20T15:00:00Z",
  nodes: 4,
  closed_boundaries: [],
  test_data: false,
  no_consumption: false,
  meters: [
    { node_id: "A", pipe_id: "P1", direction: "in", reading_interval_min: 5, hours_without_data: 0, clock_offset_min: null },
  ],
  last_24h: {
    hours: 24, hours_with_data: 24, inflow_lps: 20, outflow_lps: 10, consumption_lps: 4, loss_lps: 6, loss_m3: 518.4, loss_pct: 30,
  },
  hourly: Array.from({ length: 24 }, (_, h) => ({ start: new Date(Date.UTC(2026, 11, 22, h)).toISOString(), ...NONE, loss_lps: 6 })),
  daily: [{ date: "2026-12-22", hours: 24, hours_with_data: 24, inflow_lps: 20, outflow_lps: 10, consumption_lps: 4, loss_lps: 6, loss_m3: 518.4, loss_pct: 30 }],
  ...change,
});

function show(zones: FlowZone[], role = "ingeniero") {
  get.mockImplementation(async (url: string) => {
    if (url === "/auth/me") return { data: { id: 1, username: "x", nombre_completo: null, rol_nombre: role } };
    if (url === "/flow-zones/meters") return { data: { meters: [{ node_id: "A", pipes: ["P0", "P1"] }] } };
    return { data: { network_id: 1, until: "2026-12-23T12:00:00Z", consumption_simulated_at: null, zones } };
  });
  const { Envoltorio } = crearEnvoltorio();
  render(<Envoltorio><FlowZones networkId={1} /></Envoltorio>);
}

beforeEach(() => {
  get.mockReset();
  post.mockReset();
});

describe("FlowZones", () => {
  it("keeps the order of the server and says loss with ▲ and words", async () => {
    show([zone({}), zone({ id: 2, name: "Sur", state: "within_tolerance" })]);
    const items = (await screen.findAllByRole("listitem")).filter((x) => x.querySelector("details"));
    expect(items.map((i) => i.querySelector("summary .font-bold")?.textContent)).toEqual(["Norte", "Sur"]);
    expect(items[0].textContent).toContain("▲ Pérdida sobre la tolerancia");
    expect(items[0].textContent).toContain("6,0 L/s");
    expect(items[1].querySelector("summary")!.textContent).not.toContain("▲");
  });

  it("without a tolerance the difference is not called a loss", async () => {
    show([zone({ state: "no_tolerance", tolerance_pct: null, tolerance_set_by: null, tolerance_set_at: null })]);
    const summary = (await screen.findByText("Norte")).closest("summary")!;
    expect(summary.textContent).toContain("Diferencia sin evaluar: falta la tolerancia");
    expect(summary.textContent).not.toContain("▲");
  });

  it("a gap says Sin datos and never 0", async () => {
    const empty = { ...NONE, hours: 24, hours_with_data: 21, loss_m3: null, loss_pct: null };
    show([
      zone({
        state: "no_data",
        last_24h: empty,
        daily: [{ ...empty, date: "2026-12-22" }],
        meters: [{ node_id: "A", pipe_id: "P1", direction: "in", reading_interval_min: 5, hours_without_data: 3, clock_offset_min: -60 }],
      }),
    ]);
    const item = (await screen.findByText("Norte")).closest("li")!;
    expect(within(item).getAllByText("Sin datos").length).toBeGreaterThan(5);
    expect(item.textContent).not.toMatch(/\b0,0 L\/s/);
    expect(item.textContent).toContain("21 de 24 horas");
    expect(item.textContent).toContain("3 de las últimas 24 horas con lecturas incompletas");
    expect(item.textContent).toContain("60 min de adelanto");
  });

  it("labels test readings", async () => {
    show([zone({ test_data: true })]);
    expect(await screen.findByText("Datos de prueba")).toBeTruthy();
  });

  it("the operator sees the stretches but cannot change them", async () => {
    show([zone({})], "operador");
    await screen.findByText("Norte");
    await waitFor(() => expect(get).toHaveBeenCalledWith("/auth/me"));
    expect(screen.queryByText("Definir un tramo")).toBeNull();
    expect(screen.queryByText("Borrar el tramo")).toBeNull();
    expect(screen.queryByText("Fijar tolerancia")).toBeNull();
  });

  it("defines a stretch and shows why the server refuses it", async () => {
    show([]);
    fireEvent.click(await screen.findByText("Definir un tramo"));
    fireEvent.change(await screen.findByLabelText("Nombre del tramo"), { target: { value: " Norte " } });
    fireEvent.click(screen.getByLabelText("Quitar el medidor 2"));
    const save = screen.getByRole("button", { name: "Guardar el tramo" });
    expect(save).toHaveProperty("disabled", true);
    fireEvent.change(screen.getByLabelText("Medidor"), { target: { value: "A" } });
    fireEvent.change(screen.getByLabelText("Tubería que mide"), { target: { value: "P1" } });
    post.mockRejectedValueOnce({ response: { status: 422, data: { detail: "Dentro del tramo queda T1." } } });
    fireEvent.click(save);
    expect((await screen.findByRole("alert")).textContent).toContain("Dentro del tramo queda T1.");
    expect(post).toHaveBeenCalledWith("/flow-zones", {
      network_id: 1,
      name: "Norte",
      meters: [{ node_id: "A", pipe_id: "P1", direction: "in", reading_interval_min: 5 }],
    });
  });
});
