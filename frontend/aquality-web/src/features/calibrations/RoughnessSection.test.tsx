// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RoughnessProgress, RoughnessRequest, RoughnessResult } from "./RoughnessSection";
import type { CalibrationDetail, RoughnessGroups } from "@/hooks/useCalibrations";
import { apiClient } from "@/lib/api/client";
import { createWrapper, errorHttp } from "@/test/utilities";

vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn(), post: vi.fn() } }));
const get = vi.mocked(apiClient.get);
const post = vi.mocked(apiClient.post);

const group = {
  name: "Diámetro 125 a 225 mm", material: null, decade: null, min_diameter_mm: 150, max_diameter_mm: 200,
  pipe_count: 1, length_m: 1234, min_factor: 0.5, max_factor: 1.3, factor: 0.82, sensitivity_mwc: 1.4,
  is_identifiable: true, is_at_limit: false, note: null,
};
// The keys are those of GET /calibrations/{id}/groups; tests/test_e1_roughness.py checks the server
const response: RoughnessGroups = {
  calibration_id: 9, base_calibration_id: 8, status: "pechoso", message: null, warning: "No mejora",
  fit: { points: 8, pairs: 80, active_mae_mwc: 3.1, demand_mae_mwc: 2.9, roughness_mae_mwc: 0.4 },
  holdout: { points: 4, pairs: 40, active_mae_mwc: 2.11, demand_mae_mwc: 2.22, roughness_mae_mwc: 2.33 },
  holdout_points: ["A", "B", "C", "D"], seed: 1, noise_mwc: 0.5, required_improvement_mwc: 0.25,
  groups: [
    group,
    { ...group, name: "Diámetro 225 a 350 mm", factor: 0.5, is_at_limit: true, note: "Quedó en el límite: revise." },
    { ...group, name: "Diámetro hasta 125 mm", factor: 1, sensitivity_mwc: 0.1, is_identifiable: false, note: "Menor que el ruido." },
  ],
};
const demand = { id: 8, can_calibrate_roughness: true, roughness_message: null } as CalibrationDetail;

function show(element: React.ReactElement) {
  const { Wrapper } = createWrapper();
  return render(element, { wrapper: Wrapper });
}

beforeEach(() => {
  get.mockReset();
  post.mockReset();
});

describe("RoughnessResult", () => {
  beforeEach(() => get.mockResolvedValue({ data: response }));

  it("muestra el error de los tres modelos en reservadas y en ajuste aunque no mejore", async () => {
    show(<RoughnessResult id={9} />);
    const rows = within(await screen.findByTestId("rugosidad-errores")).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.textContent)).toEqual([
      "Modelo activo2,11 mca3,10 mca",
      "Candidato de demanda2,22 mca2,90 mca",
      "Candidato de rugosidad2,33 mca0,40 mca",
    ]);
    expect(get).toHaveBeenCalledWith("/calibrations/9/groups");
  });

  it("un grupo no identificable no aparece como calibrado y uno en el límite se avisa", async () => {
    show(<RoughnessResult id={9} />);
    const [ok, limit, unknown] = within(await screen.findByTestId("rugosidad-grupos")).getAllByRole("row").slice(1);
    expect(ok.textContent).toContain("0,82");
    expect(ok.textContent).not.toContain("▲");
    expect(limit.textContent).toContain("▲ Quedó en el límite");
    expect(unknown.textContent).toContain("No identificable");
    expect(unknown.textContent).not.toContain("1,00");
  });

  it("recuerda revisar el balance de agua: las presiones no distinguen rugosidad de fugas", async () => {
    show(<RoughnessResult id={9} />);
    expect(await screen.findByText(/balance de agua/)).toBeTruthy();
  });

  it("si no se calibró no inventa una tabla", async () => {
    get.mockResolvedValue({ data: { ...response, groups: [], fit: null, holdout: null } });
    show(<RoughnessResult id={9} />);
    await waitFor(() => expect(screen.queryByText(/Cargando/)).toBeNull());
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("RoughnessRequest", () => {
  it("explica que la de demanda solo escala demandas y crea la de rugosidad", async () => {
    post.mockResolvedValue({ data: { task_id: "t", calibration_id: 12, message: "" } });
    const onRequested = vi.fn();
    show(<RoughnessRequest d={demand} networkId={1} canEdit onRequested={onRequested} />);
    expect(screen.getByText(/solo escaló las demandas/)).toBeTruthy();
    fireEvent.click(screen.getByTestId("rugosidad-calibrar"));
    await waitFor(() => expect(onRequested).toHaveBeenCalledWith(12));
    expect(post).toHaveBeenCalledWith("/calibrations/8/roughness");
  });

  it("muestra el motivo del servidor si ya hay una en curso", async () => {
    post.mockRejectedValue(errorHttp(409, "Ya hay una calibración de rugosidad en curso"));
    show(<RoughnessRequest d={demand} networkId={1} canEdit onRequested={vi.fn()} />);
    fireEvent.click(screen.getByTestId("rugosidad-calibrar"));
    expect((await screen.findByRole("alert")).textContent).toContain("Ya hay una calibración de rugosidad en curso");
  });

  it("sin una base que sirva o sin permiso no hay botón, y dice por qué", () => {
    const { unmount } = show(
      <RoughnessRequest
        d={{ ...demand, can_calibrate_roughness: false, roughness_message: "El modelo activo cambió" }}
        networkId={1} canEdit onRequested={vi.fn()}
      />
    );
    expect(screen.getByTestId("rugosidad-no-disponible").textContent).toContain("El modelo activo cambió");
    expect(screen.queryByRole("button")).toBeNull();
    unmount();
    show(<RoughnessRequest d={demand} networkId={1} canEdit={false} onRequested={vi.fn()} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/Solo los roles admin e ingeniero/)).toBeTruthy();
  });
});

describe("RoughnessProgress", () => {
  it.each(["COMPLETED", "FAILED"])("avisa una sola vez cuando la tarea queda en %s", async (status) => {
    get.mockResolvedValue({ data: { state: "SUCCESS", db_status: status, error: null, result: null } });
    const onFinished = vi.fn();
    show(<RoughnessProgress taskId="t-1" onFinished={onFinished} />);
    await waitFor(() => expect(onFinished).toHaveBeenCalledTimes(1));
    expect(get).toHaveBeenCalledWith("/tasks/t-1");
  });
});
