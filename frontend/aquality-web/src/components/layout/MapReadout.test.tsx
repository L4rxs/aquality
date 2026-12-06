// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import MapReadout from "./MapReadout";
import { useUIStore } from "@/store/uiStore";

let ruta = "/mapa";
vi.mock("next/navigation", () => ({ usePathname: () => ruta }));

describe("MapReadout (F27b)", () => {
  beforeEach(() => {
    ruta = "/mapa";
  });

  it("por debajo de la z13 avisa que solo se dibujan las troncales", () => {
    useUIStore.setState({ mapZoom: 11.5, cursorCoords: null });
    render(<MapReadout />);
    expect(screen.getByTestId("aviso-troncales").textContent).toContain("acerque a 13");
  });

  it("desde la z13 no avisa", () => {
    useUIStore.setState({ mapZoom: 13, cursorCoords: null });
    render(<MapReadout />);
    expect(screen.queryByTestId("aviso-troncales")).toBeNull();
  });

  it("en /watermain no avisa: allí se dibujan todas las tuberías", () => {
    ruta = "/watermain";
    useUIStore.setState({ mapZoom: 11.5, cursorCoords: null });
    render(<MapReadout />);
    expect(screen.queryByTestId("aviso-troncales")).toBeNull();
  });
});
