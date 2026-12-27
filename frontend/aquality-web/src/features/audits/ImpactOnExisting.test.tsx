// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Execution, ImpactOnExisting } from "@/hooks/useAudits";

const post = vi.fn();
vi.mock("@/lib/api/client", () => ({ apiClient: { post: (...a: unknown[]) => post(...a) } }));

import { ExceptionView, ExceptionForm, ImpactOnExistingView, REST_PER_PAGE, groupImpact } from "./ImpactOnExisting";

afterEach(() => { cleanup(); post.mockReset(); });

const IMPACT: ImpactOnExisting = {
  hour: 6,
  limits_mwc: [15, 12, 10],
  absolute_limit_mwc: 10,
  drop_thresholds_m: { menor: 0.05, requiere_revision: 0.1, significativa: 0.3 },
  count_by_class: { despreciable: 1, menor: 0, requiere_revision: 3, significativa: 0 },
  users: [
    { junction: "U1", pressure_a: 10.03, pressure_b: 9.81, variation_m: -0.22, variation_pct: -2.2, class: "requiere_revision",
      crosses: [10], prior_deficit: true, result: "rechaza", mean_a: 10.04, mean_b: 9.94, minimum_a: 10.03, minimum_b: 9.81 },
    { junction: "K0", pressure_a: 29.99, pressure_b: 29.77, variation_m: -0.22, variation_pct: -0.7, class: "requiere_revision",
      crosses: [], prior_deficit: false, result: "revision_tecnica" },
  ],
  users_listed_from: 2,
  reject: 1,
  preexisting_deficit: { users: 1, area_fraction: 0.2, junctions: ["U1"] },
  bands: [{ limit: 10, fraction_without_project: 0, fraction_with_project: 0.2, increase_due_to_project: 0.2, moved_by_project: 1 }],
  interpretation: "Criterio técnico del ingeniero civil revisor (F24c)",
};

const wrap = (ui: React.ReactElement) =>
  render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);

describe("Impacto sobre usuarios existentes (F24c, D-M2-5)", () => {
  it("separa lo que rechaza (■) de la revisión técnica (▲) y muestra el déficit preexistente", () => {
    render(<ImpactOnExistingView imp={IMPACT} />);
    expect(screen.getByTestId("impacto-10-U1").textContent).toContain("■");
    expect(screen.getByTestId("impacto-10-U1").textContent).toContain("Requiere corrección");
    expect(screen.getByTestId("impacto-10-U1").textContent).toContain("cruza 10");
    expect(screen.getByTestId("impacto-K0").textContent).toContain("▲");
    // Without a complementary indicator no value is invented
    expect(screen.getByTestId("impacto-K0").textContent).toContain("—");
    expect(screen.getByTestId("deficit-preexistente").textContent).toContain("1 usuarios");
  });

  it("la excepción exige justificación, mitigación y contraseña, y la envía", async () => {
    post.mockResolvedValue({ data: {} });
    wrap(<ExceptionForm pid={7} run={{ id: 3 } as Execution} />);
    const button = screen.getByRole("button", { name: "Emitir excepción justificada" }) as HTMLButtonElement;
    fireEvent.change(screen.getByLabelText("Justificación técnica (obligatoria)"), { target: { value: "corta" } });
    expect(button.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("Justificación técnica (obligatoria)"), { target: { value: "Justificación ficticia suficientemente larga" } });
    fireEvent.change(screen.getByLabelText("Medidas de mitigación (obligatorias)"), { target: { value: "Mitigación ficticia suficientemente larga" } });
    fireEvent.change(screen.getByLabelText("Contraseña (reautenticación para emitir la excepción)"), { target: { value: "clave-ficticia" } });
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    await vi.waitFor(() => expect(post).toHaveBeenCalled());
    expect(post.mock.calls[0][0]).toBe("/audits/projects/7/runs/3/exception");
  });

  it("la excepción emitida muestra el veredicto automático, el nombre y la matrícula", () => {
    render(<ExceptionView e={{ justification: "J", mitigation: "M", name: "Ingeniera Ficticia", profession: "Ingeniería civil",
      license_number: "PRUEBA-1", issued_at: "2026-12-12T10:00:00Z", automatic_verdict: "RECHAZADO", existing_users: ["U1"] }} />);
    const t = screen.getByTestId("excepcion-justificada").textContent ?? "";
    expect(t).toContain("Veredicto automático: Rechazado");
    expect(t).toContain("PRUEBA-1");
  });

  it("D-M2b-3: los 7 que cruzan 10 mca con 2 cm salen completos y primero; el resto, paginado y con 'Ver todos'", () => {
    const seven = ["NV02578", "N00143", "NV00859", "NV00861", "N00612", "HID_0239", "N01376"].map((junction) => ({
      junction, pressure_a: 10.004, pressure_b: 9.984, variation_m: -0.02, variation_pct: -0.2, class: "despreciable" as const,
      crosses: [10], prior_deficit: true, result: "revision_tecnica" as const,
    }));
    const many = Array.from({ length: 600 }, (_, i) => ({
      junction: `S${String(i).padStart(4, "0")}`, pressure_a: 25, pressure_b: 25 - (0.31 + i / 1000), variation_m: -(0.31 + i / 1000),
      variation_pct: -1.3, class: "significativa" as const, crosses: [], prior_deficit: false, result: "revision_tecnica" as const,
    }));
    const imp: ImpactOnExisting = {
      ...IMPACT,
      users: [...many, ...seven],
      users_listed_from: 607,
      bands: [{ limit: 10, fraction_without_project: 0.31, fraction_with_project: 0.3073, increase_due_to_project: 0.0012,
        fraction_added: 0.0012, net_variation: -0.0027, moved_by_project: 7 }],
    };
    const { groups, rest } = groupImpact(imp);
    expect(groups).toHaveLength(1);
    expect(groups[0].users.map((u) => u.junction).sort()).toEqual(seven.map((u) => u.junction).sort());
    expect(rest[0].junction).toBe("S0599");

    render(<ImpactOnExistingView imp={imp} />);
    expect(screen.getByTestId("cruzan-10").textContent).toContain("Cruzan 10 mca: 7 usuarios");
    for (const u of seven) expect(screen.getByTestId(`impacto-10-${u.junction}`)).toBeTruthy();
    // The increase is the new area (positive); the net difference goes apart
    const band = screen.getByTestId("banda-10").textContent ?? "";
    expect(band).toContain("0,120 %");
    expect(band).toContain("7 usuarios");
    expect(band).toContain("-0,27 %");
    expect(screen.getByTestId("impacto-resto-conteo").textContent).toContain(`${REST_PER_PAGE} de 600`);
    expect(screen.queryByTestId("impacto-S0000")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Ver todos (600)" }));
    expect(screen.getByTestId("impacto-S0000")).toBeTruthy();
    expect(screen.queryByTestId("impacto-resto-conteo")).toBeNull();
  });
});
