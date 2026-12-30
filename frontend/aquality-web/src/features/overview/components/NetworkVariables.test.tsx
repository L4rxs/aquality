// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { OverviewData } from "@/hooks/useOverviewDashboard";
import { getDemoOverview } from "@/lib/demo/overviewDemo";
import { NetworkVariables } from "./NetworkVariables";

afterEach(cleanup);

const noData = (): OverviewData => {
  const d = getDemoOverview(1);
  return {
    ...d,
    nrw_pct: null,
    nrw_delta: null,
    current_demand_lps: null,
    demand_trend: null,
    epanet_model: { ...d.epanet_model, mean_pressure_mwc: null, pressure_range: { min: null, max: null } },
  };
};

describe("NetworkVariables (S0, P1-04)", () => {
  it("sin balance ni simulación dice «Sin datos», no 0, y no dibuja el puntero", () => {
    render(<NetworkVariables data={noData()} />);
    expect(screen.getAllByText("Sin datos")).toHaveLength(3);
    expect(screen.queryByText(/0,00 %/)).toBeNull();
    expect(screen.queryAllByTestId("puntero")).toHaveLength(0);
    expect(screen.queryByText("baja")).toBeNull();
  });

  it("un 0 medido se muestra como 0", () => {
    render(<NetworkVariables data={{ ...noData(), nrw_pct: 0 }} />);
    expect(screen.getByText(/^0(,00)? %$/)).toBeTruthy();
    expect(screen.getAllByTestId("puntero")).toHaveLength(1);
  });

  it("usa el umbral técnico dinámico que entrega la API y no menciona SSPD", () => {
    const { container } = render(
      <NetworkVariables data={{ ...noData(), nrw_pct: 22, nrw_limit_pct: 18 }} />
    );
    expect(screen.getByText(/umbral técnico hasta 18 %/)).toBeTruthy();
    expect(screen.getByText(/sobre umbral técnico/)).toBeTruthy();
    expect(container.textContent).not.toMatch(/SSPD/i);
  });

  it("sin umbral técnico configurado no dibuja puntero ni banda para el IANC", () => {
    render(<NetworkVariables data={{ ...noData(), nrw_pct: 22, nrw_limit_pct: null }} />);
    expect(screen.getByText("Sin umbral técnico configurado")).toBeTruthy();
    expect(screen.getByText("22,00 %")).toBeTruthy();
    expect(screen.queryAllByTestId("puntero")).toHaveLength(0);
  });
});
