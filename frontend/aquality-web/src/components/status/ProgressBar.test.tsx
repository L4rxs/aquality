// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import ProgressBar, { taskProgress } from "./ProgressBar";

afterEach(cleanup);

describe("ProgressBar (F24b)", () => {
  it("con etapa publicada es determinada: porcentaje y texto del servidor", () => {
    render(<ProgressBar title="Reporte semanal" progress={{ percentage: 50, message: "Construyendo el PDF" }} />);
    const bar = screen.getByRole("progressbar");
    expect(bar.getAttribute("aria-valuenow")).toBe("50");
    expect(screen.getByText("Construyendo el PDF")).toBeTruthy();
    expect(screen.getByText("50 %")).toBeTruthy();
  });

  it("sin etapa no inventa avance: dice en cola o iniciando", () => {
    render(<ProgressBar title="Cierre" progress={{ percentage: 0, message: null, queueName: true }} />);
    expect(screen.queryByText(/%/)).toBeNull();
    expect(screen.getByText(/En cola/)).toBeTruthy();
  });

  it("taskProgress lee la respuesta de /tasks", () => {
    expect(taskProgress({ state: "IN_PROGRESS", progress: 30, message: "Simulando" })).toEqual({
      percentage: 30,
      message: "Simulando",
      queueName: false,
    });
    expect(taskProgress(undefined).queueName).toBe(true);
  });
});
