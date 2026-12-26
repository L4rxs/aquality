// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiClient: { post: (...a: unknown[]) => post(...a) } }));

import InitialPasswordChange from "./InitialPasswordChange";

afterEach(() => { cleanup(); post.mockReset(); });

const fill = (current: string, newPassword: string, repeated: string) => {
  fireEvent.change(screen.getByLabelText("Contraseña inicial"), { target: { value: current } });
  fireEvent.change(screen.getByLabelText("Contraseña nueva"), { target: { value: newPassword } });
  fireEvent.change(screen.getByLabelText("Repita la contraseña nueva"), { target: { value: repeated } });
};

describe("InitialPasswordChange (F27b)", () => {
  it("no deja enviar una contraseña corta, distinta en la repetición o igual a la inicial", () => {
    render(<InitialPasswordChange onChange={() => {}} />);
    const button = screen.getByRole("button", { name: /Cambiar contraseña y continuar/ });
    fill("Inicial-Ficticia-1", "corta", "corta");
    expect(screen.getByRole("alert").textContent).toContain("al menos 10");
    fill("Inicial-Ficticia-1", "Nueva-Ficticia-22", "Otra-Ficticia-22");
    expect(screen.getByRole("alert").textContent).toContain("no coinciden");
    fill("Inicial-Ficticia-1", "Inicial-Ficticia-1", "Inicial-Ficticia-1");
    expect(screen.getByRole("alert").textContent).toContain("distinta");
    expect((button as HTMLButtonElement).disabled).toBe(true);
  });

  it("envía al backend y continúa al cambiarla", async () => {
    post.mockResolvedValue({ data: {} });
    const onChange = vi.fn();
    render(<InitialPasswordChange onChange={onChange} />);
    fill("Inicial-Ficticia-1", "Nueva-Ficticia-22", "Nueva-Ficticia-22");
    fireEvent.click(screen.getByRole("button", { name: /Cambiar contraseña y continuar/ }));
    await vi.waitFor(() => expect(onChange).toHaveBeenCalled());
    expect(post).toHaveBeenCalledWith("/auth/change-password", { current_password: "Inicial-Ficticia-1", new_password: "Nueva-Ficticia-22" });
  });
});
