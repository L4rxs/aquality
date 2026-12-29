// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useState } from "react";
import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import CalibrationPanel from "./CalibrationPanel";
import { apiClient } from "@/lib/api/client";
import { createWrapper } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);

const summary = { id: 6, type: "rugosidad", base_calibration_id: 3, period: "3/2026", status: "ejecutando", mae_after: null, adjusted_nodes: null, date: null };
const detail = {
  id: 6, type: "rugosidad", base_calibration_id: 3, task_id: "t-6", network: { id: 1, code: "x", name: "X" }, period: "3/2026",
  message: null, warning: null, metrics: {}, factors: {}, nodes: [], nodes_without_location: 0,
  model: { active_sha256: "a", base_sha256: "a", candidate_sha256: null, approved_sha256: null, candidate_exists: false, is_obsolete: false },
  can_approve: false, can_calibrate_roughness: false, roughness_message: null, requires_phrase: false, confirmation_phrase: null,
  executed_by_user: null, approved_by_user: null, approved_at: null, executed_at: null,
};
const groups = { calibration_id: 6, base_calibration_id: 3, status: "error", message: null, warning: null, fit: null, holdout: null, holdout_points: [], seed: null, noise_mwc: null, required_improvement_mwc: null, groups: [] };

/** As the page does it: `onSelect` is a new function, and the state a new object, in each render. */
function Page() {
  const [selection, setSelection] = useState<{ id: number | null }>({ id: null });
  return <CalibrationPanel networkId={1} networkName="X" selection={selection.id} onSelect={(id) => setSelection({ id })} />;
}

describe("CalibrationPanel", () => {
  let status: string;
  beforeEach(() => {
    // jsdom has none; the panel only uses it to shade its edges
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
    status = "ejecutando";
    get.mockReset();
    get.mockImplementation(async (url: string) => {
      await new Promise((r) => setTimeout(r, 5));
      if (url === "/tasks/t-6") {
        status = "error";
        return { data: { state: "SUCCESS", db_status: "COMPLETED", error: null, result: null } };
      }
      if (url === "/calibrations/history") return { data: { network_id: 1, total: 1, calibrations: [{ ...summary, status }] } };
      if (url === "/calibrations/history/6") return { data: { ...detail, status, warning: status === "error" ? "Mediciones insuficientes" : null } };
      if (url === "/calibrations/6/groups") return { data: groups };
      if (url === "/calibrations/versions")
        return { data: { network: detail.network, active_model: null, active_since_calibration: null, versions: [], note: "" } };
      return { data: { id: 1, username: "ing", role: "ingeniero" } };
    });
  });

  it("al terminar la tarea muestra el resultado y deja de consultar", async () => {
    const { Wrapper } = createWrapper();
    render(<Page />, { wrapper: Wrapper });
    await screen.findByText(/Mediciones insuficientes/);
    await act(() => new Promise((r) => setTimeout(r, 300)));
    const details = get.mock.calls.filter(([url]) => url === "/calibrations/history/6");
    expect(details.length).toBeLessThanOrEqual(2); // the first one and the one after the end
    expect(screen.queryByTestId("rugosidad-progreso")).toBeNull();
    // It never had a candidate: nothing was lost
    expect(screen.queryByText(/ya no existe en el servidor/)).toBeNull();
  });
});
