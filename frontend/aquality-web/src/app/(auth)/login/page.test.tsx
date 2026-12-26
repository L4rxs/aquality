// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24c (D-M2-4): the login never comes with a username already written.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LoginPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/config/runtime", () => ({ loadExecutionConfig: async () => ({ apiUrl: "http://api.prueba" }) }));

describe("LoginPage", () => {
  it("el usuario empieza vacío y el formulario marca la hidratación", () => {
    const { container } = render(<LoginPage />);
    expect((screen.getByLabelText("Usuario") as HTMLInputElement).value).toBe("");
    expect(container.querySelector("form")?.getAttribute("data-hydrated")).toBe("true");
  });

  it("F24d (D-M2b-7): orden de foco usuario → contraseña → Mostrar → Ingresar", () => {
    const { container } = render(<LoginPage />);
    const focusable = [...(container.querySelector("form")?.querySelectorAll<HTMLElement>("input, button, a[href]") ?? [])].filter((e) => e.tabIndex >= 0);
    const names = focusable.map((e) => e.id || e.textContent?.trim());
    expect(names.slice(0, 4)).toEqual(["login-usuario", "login-contrasena", "Mostrar", "Ingresar"]);
  });
});
