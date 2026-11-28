// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ErrorConReintento from "./ErrorConReintento";

afterEach(cleanup);

describe("ErrorConReintento", () => {
  it("anuncia el error con ■ y el botón reintenta", () => {
    const reintentar = vi.fn();
    render(<ErrorConReintento titulo="No se pudo analizar el cierre." detalle="Error del servidor (502)." onReintentar={reintentar} />);
    const alerta = screen.getByRole("alert");
    expect(alerta.textContent).toContain("■ No se pudo analizar el cierre.");
    expect(alerta.textContent).toContain("Error del servidor (502).");
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(reintentar).toHaveBeenCalledTimes(1);
  });

  it("sin acción de reintento no muestra el botón", () => {
    render(<ErrorConReintento titulo="Falló." detalle={null} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("Error sin detalle.");
  });
});
