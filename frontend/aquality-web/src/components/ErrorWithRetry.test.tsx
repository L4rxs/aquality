// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ErrorWithRetry from "./ErrorWithRetry";

afterEach(cleanup);

describe("ErrorWithRetry", () => {
  it("anuncia el error con ■ y el botón reintenta", () => {
    const retry = vi.fn();
    render(<ErrorWithRetry title="No se pudo analizar el cierre." detail="Error del servidor (502)." onRetry={retry} />);
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("■ No se pudo analizar el cierre.");
    expect(alert.textContent).toContain("Error del servidor (502).");
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });

  it("sin acción de reintento no muestra el botón", () => {
    render(<ErrorWithRetry title="Falló." detail={null} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain("Error sin detalle.");
  });
});
