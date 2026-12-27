// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import ReauthenticationField from "./ReauthenticationField";
import { errorHttp } from "@/test/utilities";

afterEach(cleanup);

describe("ReauthenticationField (E0a)", () => {
  it("pide la contraseña sin mostrarla y dice para qué", () => {
    const onChange = vi.fn();
    render(<ReauthenticationField id="clave" action="aprobar la orden" value="" onChange={onChange} />);
    const input = screen.getByLabelText<HTMLInputElement>("Contraseña (reautenticación para aprobar la orden)");
    expect(input.type).toBe("password");
    expect(input.autocomplete).toBe("current-password");
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.change(input, { target: { value: "clave-ficticia" } });
    expect(onChange).toHaveBeenCalledWith("clave-ficticia");
  });

  it.each([
    [403, "Contraseña incorrecta: no se registró la aprobación de la orden"],
    [429, "Demasiados intentos con contraseña incorrecta: espere 15 minutos"],
  ])("con %i muestra el mensaje de la API junto al campo", (status, message) => {
    render(<ReauthenticationField id="clave" action="firmar" value="x" onChange={vi.fn()} error={errorHttp(status, message)} />);
    expect(screen.getByRole("alert").textContent).toContain(message);
    expect(screen.getByLabelText(/Contraseña/).getAttribute("aria-describedby")).toBe("clave-error");
  });
});
