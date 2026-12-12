// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import BarraProgreso, { progresoDeTarea } from "./BarraProgreso";

afterEach(cleanup);

describe("BarraProgreso (F24b)", () => {
  it("con etapa publicada es determinada: porcentaje y texto del servidor", () => {
    render(<BarraProgreso titulo="Reporte semanal" progreso={{ porcentaje: 50, mensaje: "Construyendo el PDF" }} />);
    const barra = screen.getByRole("progressbar");
    expect(barra.getAttribute("aria-valuenow")).toBe("50");
    expect(screen.getByText("Construyendo el PDF")).toBeTruthy();
    expect(screen.getByText("50 %")).toBeTruthy();
  });

  it("sin etapa no inventa avance: dice en cola o iniciando", () => {
    render(<BarraProgreso titulo="Cierre" progreso={{ porcentaje: 0, mensaje: null, enCola: true }} />);
    expect(screen.queryByText(/%/)).toBeNull();
    expect(screen.getByText(/En cola/)).toBeTruthy();
  });

  it("progresoDeTarea lee la respuesta de /tareas", () => {
    expect(progresoDeTarea({ state: "IN_PROGRESS", progress: 30, mensaje: "Simulando" })).toEqual({
      porcentaje: 30,
      mensaje: "Simulando",
      enCola: false,
    });
    expect(progresoDeTarea(undefined).enCola).toBe(true);
  });
});
