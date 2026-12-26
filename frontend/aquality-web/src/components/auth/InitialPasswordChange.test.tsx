// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiClient: { post: (...a: unknown[]) => post(...a) } }));

import CambioPasswordInicial from "./InitialPasswordChange";

afterEach(() => { cleanup(); post.mockReset(); });

const llenar = (actual: string, nueva: string, repetida: string) => {
  fireEvent.change(screen.getByLabelText("Contraseña inicial"), { target: { value: actual } });
  fireEvent.change(screen.getByLabelText("Contraseña nueva"), { target: { value: nueva } });
  fireEvent.change(screen.getByLabelText("Repita la contraseña nueva"), { target: { value: repetida } });
};

describe("CambioPasswordInicial (F27b)", () => {
  it("no deja enviar una contraseña corta, distinta en la repetición o igual a la inicial", () => {
    render(<CambioPasswordInicial alCambiar={() => {}} />);
    const boton = screen.getByRole("button", { name: /Cambiar contraseña y continuar/ });
    llenar("Inicial-Ficticia-1", "corta", "corta");
    expect(screen.getByRole("alert").textContent).toContain("al menos 10");
    llenar("Inicial-Ficticia-1", "Nueva-Ficticia-22", "Otra-Ficticia-22");
    expect(screen.getByRole("alert").textContent).toContain("no coinciden");
    llenar("Inicial-Ficticia-1", "Inicial-Ficticia-1", "Inicial-Ficticia-1");
    expect(screen.getByRole("alert").textContent).toContain("distinta");
    expect((boton as HTMLButtonElement).disabled).toBe(true);
  });

  it("envía al backend y continúa al cambiarla", async () => {
    post.mockResolvedValue({ data: {} });
    const alCambiar = vi.fn();
    render(<CambioPasswordInicial alCambiar={alCambiar} />);
    llenar("Inicial-Ficticia-1", "Nueva-Ficticia-22", "Nueva-Ficticia-22");
    fireEvent.click(screen.getByRole("button", { name: /Cambiar contraseña y continuar/ }));
    await vi.waitFor(() => expect(alCambiar).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith("/auth/cambiar-password", { current_password: "Inicial-Ficticia-1", new_password: "Nueva-Ficticia-22" });
  });
});
