// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24c (D-M2-4): el login no trae ningún usuario escrito.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import LoginPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/config/runtime", () => ({ cargarConfigEjecucion: async () => ({ apiUrl: "http://api.prueba" }) }));

describe("LoginPage", () => {
  it("el usuario empieza vacío y el formulario marca la hidratación", () => {
    const { container } = render(<LoginPage />);
    expect((screen.getByLabelText("Usuario") as HTMLInputElement).value).toBe("");
    expect(container.querySelector("form")?.getAttribute("data-hidratado")).toBe("true");
  });
});
