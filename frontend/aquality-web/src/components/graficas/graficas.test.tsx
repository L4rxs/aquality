// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import Serie from "./Serie";
import Histograma from "./Histograma";

afterEach(cleanup);

describe("Serie (F24b)", () => {
  it("es una imagen con su etiqueta, la serie en fg y la banda en gris", () => {
    const { container } = render(<Serie valores={[20, 21, 22, 21]} banda={{ min: 15, max: 50 }} etiqueta="Presión 24 h" />);
    expect(screen.getByRole("img", { name: "Presión 24 h" })).toBeTruthy();
    expect(container.querySelector(".stroke-fg")).toBeTruthy();
    expect(container.querySelector("rect.fill-line-strong\\/35")).toBeTruthy();
    // Dentro de la banda: sin color ni marcas
    expect(container.querySelector(".stroke-status-alarm, .stroke-status-warning")).toBeNull();
  });

  it("marca una sola vez cada tramo fuera de banda: ■ bajo (alarma), ▲ alto (advertencia)", () => {
    const { container } = render(
      <Serie valores={[20, 10, 9, 20, 60, 61, 20]} banda={{ min: 15, max: 50 }} etiqueta="Presión" />
    );
    expect(container.querySelectorAll("rect.fill-status-alarm")).toHaveLength(1);
    expect(container.querySelectorAll("path.stroke-status-warning").length).toBeGreaterThan(0);
  });

  it("los huecos (null) cortan la línea en vez de inventar lecturas", () => {
    const { container } = render(<Serie valores={[20, 21, null, null, 22, 23]} etiqueta="Con hueco" />);
    expect(container.querySelectorAll("path.stroke-fg")).toHaveLength(2);
  });
});

describe("Histograma (F24b)", () => {
  it("agrupa por intervalos y colorea solo lo que sale de la banda", () => {
    const { container } = render(
      <Histograma valores={[0.1, 0.5, 0.6, 0.6, 2.5]} paso={0.1} banda={{ min: 0.2, max: 2 }} unidad="mg/L" etiqueta="Cloro" />
    );
    expect(screen.getAllByRole("img", { name: "Cloro" }).length).toBeGreaterThan(0);
    expect(container.querySelectorAll(".bg-status-alarm").length).toBeGreaterThan(0);
    expect(container.querySelectorAll(".border-status-warning").length).toBeGreaterThan(0);
  });

  it("sin valores lo dice", () => {
    render(<Histograma valores={[]} paso={1} banda={{ min: null, max: 72 }} unidad="h" etiqueta="Edad" />);
    expect(screen.getByText("Sin datos.")).toBeTruthy();
  });
});
