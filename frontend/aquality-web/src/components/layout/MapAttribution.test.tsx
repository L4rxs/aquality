// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

let path = "/map";
vi.mock("next/navigation", () => ({ usePathname: () => path }));

import MapAttribution from "./MapAttribution";
import { useMapStore } from "@/store/mapStore";

afterEach(cleanup);

describe("MapAttribution (F27b)", () => {
  it("en /mapa sube sobre la línea de tiempo y nombra OpenStreetMap y CARTO", () => {
    path = "/map";
    useMapStore.setState({ baseMap: "dark" });
    render(<MapAttribution />);
    const a = screen.getByTestId("atribucion-mapa");
    expect(a.textContent).toBe("© OpenStreetMap contributors © CARTO");
    expect(a.className).toContain("bottom-24");
    expect(a.className).toContain("z-50");
  });

  it("con el mapa satelital nombra a Esri y en otras pantallas va al borde", () => {
    path = "/water-balance";
    useMapStore.setState({ baseMap: "satellite" });
    render(<MapAttribution />);
    const a = screen.getByTestId("atribucion-mapa");
    expect(a.textContent).toBe("Tiles © Esri");
    expect(a.className).toContain("bottom-0");
  });
});
