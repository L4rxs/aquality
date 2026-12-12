// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F24c (D-M2-8): con el sistema detectado, "Sistema detectado: …" sale una sola vez.
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Decision, InformePrevio } from "@/hooks/useImportacionRed";
import CoordenadasForm from "./CoordenadasForm";

const informe = {
  coordenadas: {
    estado: "detectado",
    mensaje: "Sistema detectado: EPSG:9377 (MAGNA-SIRGAS / Origen-Nacional).",
    crs_detectado: "EPSG:9377",
    candidatos: [{ codigo: "EPSG:9377", nombre: "MAGNA-SIRGAS / Origen-Nacional", centro: { lat: 8.88, lon: -75.79 } }],
    nodos_referencia: [],
  },
} as unknown as InformePrevio;

describe("CoordenadasForm", () => {
  it("no repite la línea del sistema detectado", () => {
    render(<CoordenadasForm informe={informe} decision={{ puntosControl: [] } as unknown as Decision} sistemas={[]} cambiar={vi.fn()} />);
    expect(screen.getAllByText(/Sistema detectado/)).toHaveLength(1);
    expect(screen.getByText("EPSG:9377")).toBeTruthy();
  });
});
