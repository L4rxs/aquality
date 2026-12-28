// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import type { ShutdownResult } from "@/hooks/useShutdownAnalysis";
import ShutdownPanel from "./ShutdownPanel";

const result = {
  status: "completado",
  network: { id: 1, code: "cerete", name: "Cereté" },
  pipe_id: "T1",
  isolation: {
    mode: "solo_tuberia",
    boundary: [],
    closed_elements: [],
    segment: { nodes: [], pipes: ["T1"] },
    sources_in_segment: [],
    sources_reachable_without_valve: [],
    message: "Se cierra solo la tubería",
  },
  minimum_pressure_mwc: null,
  minimum_pressure_rule: { value: null, rule: null, note: "" },
  drop_threshold_mwc: null,
  drop_rule: { value: null, rule: null, note: "", status: null },
  summary: {
    total_nodes: 0,
    nodes_in_model: 0,
    by_status: { sin_servicio: 0, bajo_minimo: 0, empeora_bajo_minimo: 0 },
    affected: 0,
    without_service_zero_pressure: 0,
    demand_without_service_ls: null,
    maximum_drop_mwc: null,
    mean_drop_affected_mwc: null,
    nodes_with_drop: 0,
  },
  simulation: { engine: "EPANET", demand_model: "DDA", duration_h: 24, steps: 25 },
  nodes: [],
  nodes_without_location: 0,
  affected_users: null,
  affected_population: null,
  users_note: "",
  duration_s: 1,
} as unknown as ShutdownResult;

/** What the printed draft of a work order says. */
function printedDraft(isDemo: boolean): string {
  const write = vi.fn();
  vi.spyOn(window, "open").mockReturnValue({ document: { write, close: vi.fn() } } as unknown as Window);
  render(
    <ShutdownPanel
      networkName="Cereté"
      isDemo={isDemo}
      selectedPipeId="T1"
      onPipeChange={() => {}}
      phase="listo"
      error={null}
      result={result}
      pipes={[]}
      pipesGeoJSON={null}
      isLoading={false}
      loadError={null}
    />
  );
  fireEvent.click(screen.getByRole("button", { name: /Imprimir borrador/ }));
  return write.mock.calls[0][0] as string;
}

describe("ShutdownPanel (E0e)", () => {
  beforeEach(() => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("en una red de demostración lo dicen el panel y el borrador impreso", () => {
    expect(printedDraft(true)).toContain("RED DE DEMOSTRACIÓN");
    expect(screen.getByTestId("insignia-demostracion").textContent).toBe("Red de demostración");
  });

  it("en la red de un operador no aparece el rótulo", () => {
    expect(printedDraft(false)).not.toContain("DEMOSTRACIÓN");
    expect(screen.queryByTestId("insignia-demostracion")).toBeNull();
  });
});
