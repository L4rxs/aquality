// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import PropertiesPanel from "./PropertiesPanel";
import { useMapStore } from "@/store/mapStore";
import { createWrapper } from "@/test/utilities";

vi.mock("next/navigation", () => ({ usePathname: () => "/map", useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/lib/api/client", () => ({ apiClient: { get: vi.fn().mockResolvedValue({ data: {} }) } }));

/** The properties are those of the tile of the pipes (alembic/versions/0020c_mvt_english.py). */
function showPipe(properties: Record<string, unknown>) {
  useMapStore.getState().selectElement({ id: "T-1", type: "tuberia", properties: { diameter_mm: 100, ...properties } });
  const { Wrapper } = createWrapper();
  render(<PropertiesPanel />, { wrapper: Wrapper });
}

afterEach(() => useMapStore.getState().selectElement(null));

describe("PropertiesPanel de una tubería", () => {
  it("muestra las roturas que tiene registradas la base", () => {
    showPipe({ risk_score: 3 });
    expect(screen.getByText("Roturas históricas").nextElementSibling?.textContent).toBe("3");
  });

  it.each([0, null, undefined])("con %s no muestra la fila: la base no tiene roturas registradas", (value) => {
    showPipe({ risk_score: value });
    expect(screen.queryByText("Roturas históricas")).toBeNull();
    expect(screen.getByText("Diámetro").nextElementSibling?.textContent).toBe("100 mm");
  });

  it("no tiene una fila de presión: la base no la guarda por tubería", () => {
    showPipe({});
    expect(screen.queryByText("Presión promedio")).toBeNull();
  });
});
