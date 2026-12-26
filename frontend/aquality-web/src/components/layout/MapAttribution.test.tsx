// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

let ruta = "/map";
vi.mock("next/navigation", () => ({ usePathname: () => ruta }));

import AtribucionMapa from "./MapAttribution";
import { useMapStore } from "@/store/mapStore";

afterEach(cleanup);

describe("AtribucionMapa (F27b)", () => {
  it("en /mapa sube sobre la línea de tiempo y nombra OpenStreetMap y CARTO", () => {
    ruta = "/map";
    useMapStore.setState({ baseMap: "dark" });
    render(<AtribucionMapa />);
    const a = screen.getByTestId("atribucion-mapa");
    expect(a.textContent).toBe("© OpenStreetMap contributors © CARTO");
    expect(a.className).toContain("bottom-24");
    expect(a.className).toContain("z-50");
  });

  it("con el mapa satelital nombra a Esri y en otras pantallas va al borde", () => {
    ruta = "/water-balance";
    useMapStore.setState({ baseMap: "satellite" });
    render(<AtribucionMapa />);
    const a = screen.getByTestId("atribucion-mapa");
    expect(a.textContent).toBe("Tiles © Esri");
    expect(a.className).toContain("bottom-0");
  });
});
