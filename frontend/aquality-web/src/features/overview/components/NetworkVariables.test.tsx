// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { OverviewData } from "@/hooks/useOverviewDashboard";
import { getDemoOverview } from "@/lib/demo/overviewDemo";
import { NetworkVariables } from "./NetworkVariables";

afterEach(cleanup);

const sinDatos = (): OverviewData => {
  const d = getDemoOverview(1);
  return {
    ...d,
    ianc_pct: null,
    ianc_delta: null,
    demanda_actual_lps: null,
    demanda_tendencia: null,
    modelo_epanet: { ...d.modelo_epanet, presion_media_mca: null, rango_presion: { min: null, max: null } },
  };
};

describe("NetworkVariables (S0, P1-04)", () => {
  it("sin balance ni simulación dice «Sin datos», no 0, y no dibuja el puntero", () => {
    render(<NetworkVariables data={sinDatos()} />);
    expect(screen.getAllByText("Sin datos")).toHaveLength(3);
    expect(screen.queryByText(/0,00 %/)).toBeNull();
    expect(screen.queryAllByTestId("puntero")).toHaveLength(0);
    expect(screen.queryByText("baja")).toBeNull();
  });

  it("un 0 medido se muestra como 0", () => {
    render(<NetworkVariables data={{ ...sinDatos(), ianc_pct: 0 }} />);
    expect(screen.getByText(/^0(,00)? %$/)).toBeTruthy();
    expect(screen.getAllByTestId("puntero")).toHaveLength(1);
  });
});
