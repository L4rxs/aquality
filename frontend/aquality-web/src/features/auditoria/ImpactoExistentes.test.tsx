// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Ejecucion, ImpactoExistentes } from "@/hooks/useAuditoria";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiClient: { post: (...a: unknown[]) => post(...a) } }));

import { ExcepcionVista, FormularioExcepcion, ImpactoExistentesVista, RESTO_POR_PAGINA, agruparImpacto } from "./ImpactoExistentes";

afterEach(() => { cleanup(); post.mockReset(); });

const IMPACTO: ImpactoExistentes = {
  hora: 6,
  limites_mca: [15, 12, 10],
  limite_absoluto_mca: 10,
  umbrales_caida_m: { menor: 0.05, requiere_revision: 0.1, significativa: 0.3 },
  conteo_por_clase: { despreciable: 1, menor: 0, requiere_revision: 3, significativa: 0 },
  usuarios: [
    { nudo: "U1", presion_a: 10.03, presion_b: 9.81, variacion_m: -0.22, variacion_pct: -2.2, clase: "requiere_revision",
      cruza: [10], deficit_previo: true, resultado: "rechaza", media_a: 10.04, media_b: 9.94, minimo_a: 10.03, minimo_b: 9.81 },
    { nudo: "K0", presion_a: 29.99, presion_b: 29.77, variacion_m: -0.22, variacion_pct: -0.7, clase: "requiere_revision",
      cruza: [], deficit_previo: false, resultado: "revision_tecnica" },
  ],
  usuarios_listados_de: 2,
  rechazan: 1,
  deficit_preexistente: { usuarios: 1, fraccion_area: 0.2, nudos: ["U1"] },
  bandas: [{ limite: 10, fraccion_sin_proyecto: 0, fraccion_con_proyecto: 0.2, aumento_por_proyecto: 0.2, llevados_por_proyecto: 1 }],
  interpretacion: "Criterio técnico del ingeniero civil revisor (F24c)",
};

const envolver = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("Impacto sobre usuarios existentes (F24c, D-M2-5)", () => {
  it("separa lo que rechaza (■) de la revisión técnica (▲) y muestra el déficit preexistente", () => {
    render(<ImpactoExistentesVista imp={IMPACTO} />);
    expect(screen.getByTestId("impacto-10-U1").textContent).toContain("■");
    expect(screen.getByTestId("impacto-10-U1").textContent).toContain("Requiere corrección");
    expect(screen.getByTestId("impacto-10-U1").textContent).toContain("cruza 10");
    expect(screen.getByTestId("impacto-K0").textContent).toContain("▲");
    // Sin indicador complementario no se inventa un valor
    expect(screen.getByTestId("impacto-K0").textContent).toContain("—");
    expect(screen.getByTestId("deficit-preexistente").textContent).toContain("1 usuarios");
  });

  it("la excepción exige justificación, mitigación y contraseña, y la envía", async () => {
    post.mockResolvedValue({ data: {} });
    envolver(<FormularioExcepcion pid={7} run={{ id: 3 } as Ejecucion} />);
    const boton = screen.getByRole("button", { name: "Emitir excepción justificada" }) as HTMLButtonElement;
    fireEvent.change(screen.getByLabelText("Justificación técnica (obligatoria)"), { target: { value: "corta" } });
    expect(boton.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Justificación técnica (obligatoria)"), { target: { value: "Justificación ficticia suficientemente larga" } });
    fireEvent.change(screen.getByLabelText("Medidas de mitigación (obligatorias)"), { target: { value: "Mitigación ficticia suficientemente larga" } });
    fireEvent.change(screen.getByLabelText("Su contraseña"), { target: { value: "clave-ficticia" } });
    expect(boton.disabled).toBe(false);
    fireEvent.click(boton);
    await vi.waitFor(() => expect(post).toHaveBeenCalled());
    expect(post.mock.calls[0][0]).toBe("/auditoria/proyectos/7/auditorias/3/excepcion");
  });

  it("la excepción emitida muestra el veredicto automático, el nombre y la matrícula", () => {
    render(<ExcepcionVista e={{ justificacion: "J", mitigacion: "M", nombre: "Ingeniera Ficticia", profesion: "Ingeniería civil",
      matricula: "PRUEBA-1", emitida_en: "2026-12-12T10:00:00Z", veredicto_automatico: "RECHAZADO", usuarios_existentes: ["U1"] }} />);
    const t = screen.getByTestId("excepcion-justificada").textContent ?? "";
    expect(t).toContain("Veredicto automático: Rechazado");
    expect(t).toContain("PRUEBA-1");
  });

  it("D-M2b-3: los 7 que cruzan 10 mca con 2 cm salen completos y primero; el resto, paginado y con 'Ver todos'", () => {
    const siete = ["NV02578", "N00143", "NV00859", "NV00861", "N00612", "HID_0239", "N01376"].map((nudo) => ({
      nudo, presion_a: 10.004, presion_b: 9.984, variacion_m: -0.02, variacion_pct: -0.2, clase: "despreciable" as const,
      cruza: [10], deficit_previo: true, resultado: "revision_tecnica" as const,
    }));
    const muchos = Array.from({ length: 600 }, (_, i) => ({
      nudo: `S${String(i).padStart(4, "0")}`, presion_a: 25, presion_b: 25 - (0.31 + i / 1000), variacion_m: -(0.31 + i / 1000),
      variacion_pct: -1.3, clase: "significativa" as const, cruza: [], deficit_previo: false, resultado: "revision_tecnica" as const,
    }));
    const imp: ImpactoExistentes = {
      ...IMPACTO,
      usuarios: [...muchos, ...siete],
      usuarios_listados_de: 607,
      bandas: [{ limite: 10, fraccion_sin_proyecto: 0.31, fraccion_con_proyecto: 0.3073, aumento_por_proyecto: 0.0012,
        fraccion_llevada: 0.0012, variacion_neta: -0.0027, llevados_por_proyecto: 7 }],
    };
    const { grupos, resto } = agruparImpacto(imp);
    expect(grupos).toHaveLength(1);
    expect(grupos[0].usuarios.map((u) => u.nudo).sort()).toEqual(siete.map((u) => u.nudo).sort());
    expect(resto[0].nudo).toBe("S0599");

    render(<ImpactoExistentesVista imp={imp} />);
    expect(screen.getByTestId("cruzan-10").textContent).toContain("Cruzan 10 mca: 7 usuarios");
    for (const u of siete) expect(screen.getByTestId(`impacto-10-${u.nudo}`)).toBeTruthy();
    // El aumento es el área nueva (positiva), la resta neta va aparte
    const banda = screen.getByTestId("banda-10").textContent ?? "";
    expect(banda).toContain("0,120 %");
    expect(banda).toContain("7 usuarios");
    expect(banda).toContain("-0,27 %");
    expect(screen.getByTestId("impacto-resto-conteo").textContent).toContain(`${RESTO_POR_PAGINA} de 600`);
    expect(screen.queryByTestId("impacto-S0000")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Ver todos (600)" }));
    expect(screen.getByTestId("impacto-S0000")).toBeTruthy();
    expect(screen.queryByTestId("impacto-resto-conteo")).toBeNull();
  });
});
