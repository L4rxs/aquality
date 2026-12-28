// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { ModelVersions } from "./CalibrationPanel";

const { useModelVersions } = vi.hoisted(() => ({ useModelVersions: vi.fn() }));
vi.mock("@/hooks/useCalibrations", async (original) => ({
  ...(await original<typeof import("@/hooks/useCalibrations")>()),
  useModelVersions,
}));

// Las claves son las de GET /calibrations/versions; tests/test_f04_calibration.py comprueba el servidor
const response = {
  network: { id: 1, code: "cerete", name: "Cereté" },
  active_since_calibration: 7,
  versions: [],
  note: "",
};

describe("ModelVersions", () => {
  beforeEach(() => useModelVersions.mockReset());

  it("muestra la huella del modelo activo", () => {
    const activeModel = { file: "red_activa.inp", sha256: "cbe360883913" + "0".repeat(52), modified_at: "2026-12-28T14:01:00+00:00", size_bytes: 10 };
    useModelVersions.mockReturnValue({ data: { ...response, active_model: activeModel }, isLoading: false, isError: false });
    render(<ModelVersions networkId={1} />);
    expect(screen.getByTitle(activeModel.sha256).textContent).toContain("cbe360");
    expect(screen.queryByText("Sin modelo")).toBeNull();
    expect(screen.getByText(/archivo del/)).toBeTruthy();
  });

  it("dice «Sin modelo» solo cuando no lo hay", () => {
    useModelVersions.mockReturnValue({ data: { ...response, active_model: null }, isLoading: false, isError: false });
    render(<ModelVersions networkId={1} />);
    expect(screen.getByText("Sin modelo")).toBeTruthy();
  });
});
