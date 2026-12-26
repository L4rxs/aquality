// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24c (D-M2-8): con el sistema detectado, "Sistema detectado: …" sale una sola vez.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Decision, PreliminaryReport } from "@/hooks/useNetworkImport";
import CoordinateForm from "./CoordinatesForm";

const report = {
  coordinates: {
    status: "detectado",
    message: "Sistema detectado: EPSG:9377 (MAGNA-SIRGAS / Origen-Nacional).",
    detected_crs: "EPSG:9377",
    candidates: [{ code: "EPSG:9377", name: "MAGNA-SIRGAS / Origen-Nacional", center: { lat: 8.88, lon: -75.79 } }],
    reference_nodes: [],
  },
} as unknown as PreliminaryReport;

describe("CoordinateForm", () => {
  it("no repite la línea del sistema detectado", () => {
    render(<CoordinateForm report={report} decision={{ controlPoints: [] } as unknown as Decision} systems={[]} change={vi.fn()} />);
    expect(screen.getAllByText(/Sistema detectado/)).toHaveLength(1);
    expect(screen.getByText("EPSG:9377")).toBeTruthy();
  });
});
