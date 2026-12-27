// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// E0a: the whole path of an order in Telecontrol, with the API answering what the backend answers.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ControlPanel from "./ControlPanel";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/hooks/useActiveNetworkId", () => ({ useActiveNetworkId: () => 1 }));
vi.mock("@/hooks/useNetworks", () => ({ useNetworks: () => ({ data: [{ id: 1, code: "cerete", name: "Cereté" }] }) }));
vi.mock("@/lib/api/paginate", () => ({
  fetchAllPages: vi.fn(async () =>
    ["V9", "V10"].map((id) => ({
      type: "Feature",
      geometry: null,
      properties: { id, type: "valve", initial_status: "open", start_node_id: "A", end_node_id: "B" },
    }))
  ),
}));
vi.mock("@/components/layout/ModulePanel", () => ({
  default: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);
const LABEL = "Contraseña (reautenticación para aprobar la orden)";

const order = (id: number, status: string, valve = "V9") => ({
  id, valve_id: valve, requested_status: "closed", status, is_high_risk: false, affected_nodes: 3, max_negative_delta: -1.25,
  prior_simulation: { critical_nodes: 0, min_delta_mwc: -1.25, top_critical: [] }, rejection_reason: null,
  created_at: "2026-12-27T10:00:00+00:00", simulated_at: null, recorded_at: status === "orden_registrada" ? "2026-12-27T10:05:00+00:00" : null,
});

let stored: ReturnType<typeof order>[];

beforeEach(() => {
  stored = [];
  get.mockReset().mockImplementation(async (url: string) => {
    // The list endpoint answers a plain list, not an object with `commands`
    if (url === "/scada/control/commands") return { data: stored };
    return { data: order(7, "simulacion_exitosa") };
  });
  post.mockReset().mockImplementation(async (url: string) =>
    url.endsWith("/approve")
      ? { data: { message: "Orden registrada", command_id: 7, valve_id: "V9", requested_status: "closed", status: "orden_registrada" } }
      : { data: { command_id: 7 } }
  );
});
afterEach(cleanup);

async function simulate() {
  const { Wrapper } = createWrapper();
  const view = render(<ControlPanel />, { wrapper: Wrapper });
  fireEvent.click(await screen.findByText("V9"));
  fireEvent.click(await screen.findByTestId("valve-toggle"));
  fireEvent.click(await screen.findByTestId("aprobar-comando"));
  return view;
}

const submit = () => screen.getByRole<HTMLButtonElement>("button", { name: "Aprobar y registrar orden" });

describe("Telecontrol (E0a)", () => {
  it("lista las órdenes del servidor y toma el estado de la última registrada", async () => {
    stored = [order(4, "orden_registrada")];
    const { Wrapper } = createWrapper();
    render(<ControlPanel />, { wrapper: Wrapper });
    expect(await screen.findByText("ORDEN REGISTRADA")).toBeTruthy();
    fireEvent.click(screen.getAllByText("V9")[0]);
    expect(await screen.findByText("Cerrada")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/ejecutad/i);
  });

  it("no aprueba sin contraseña y la envía al aprobar", async () => {
    await simulate();
    const dialog = await screen.findByTestId("aprobar-orden");
    expect(dialog.textContent).toContain("no actúa sobre equipos físicos");
    expect(dialog.textContent).toContain("1.25 mca");
    expect(submit().disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(LABEL), { target: { value: "clave-ficticia" } });
    stored = [order(7, "orden_registrada")];
    fireEvent.click(submit());
    await waitFor(() => expect(post).toHaveBeenLastCalledWith("/scada/control/commands/7/approve", { password: "clave-ficticia" }));
    await waitFor(() => expect(screen.queryByTestId("aprobar-orden")).toBeNull());
    expect(await screen.findByText("ORDEN REGISTRADA")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/ejecutad/i);
  });

  it("con la contraseña errada deja el diálogo abierto, con el mensaje y la orden intacta", async () => {
    await simulate();
    post.mockRejectedValueOnce(errorHttp(403, "Contraseña incorrecta: no se registró la aprobación de la orden"));
    fireEvent.change(await screen.findByLabelText(LABEL), { target: { value: "errada" } });
    fireEvent.click(submit());
    expect((await screen.findByRole("alert")).textContent).toContain("Contraseña incorrecta: no se registró la aprobación de la orden");
    expect(submit().disabled).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Volver" }));
    await waitFor(() => expect(screen.queryByTestId("aprobar-orden")).toBeNull());
    expect(screen.getByTestId("simulation-results")).toBeTruthy();
  });

  it("el diálogo nombra la válvula de la orden aunque se elija otra en la lista", async () => {
    const { Wrapper } = createWrapper();
    render(<ControlPanel />, { wrapper: Wrapper });
    fireEvent.click(await screen.findByText("V9"));
    fireEvent.click(await screen.findByTestId("valve-toggle"));
    await screen.findByTestId("aprobar-comando");
    fireEvent.click(screen.getByText("V10"));
    fireEvent.click(screen.getByTestId("aprobar-comando"));
    expect((await screen.findByRole("dialog", { name: "Cerrar V9" })).textContent).not.toContain("V10");
  });
});
