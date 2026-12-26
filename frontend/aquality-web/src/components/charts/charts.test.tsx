// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import Series from "./Series";
import Histogram from "./Histogram";

afterEach(cleanup);

describe("Serie (F24b)", () => {
  it("es una imagen con su etiqueta, la serie en fg y la banda en gris", () => {
    const { container } = render(<Series values={[20, 21, 22, 21]} band={{ min: 15, max: 50 }} tag="Presión 24 h" />);
    expect(screen.getByRole("img", { name: "Presión 24 h" })).toBeTruthy();
    expect(container.querySelector(".stroke-fg")).toBeTruthy();
    expect(container.querySelector("rect.fill-line-strong\\/35")).toBeTruthy();
    // Inside the band: no colour and no marks
    expect(container.querySelector(".stroke-status-alarm, .stroke-status-warning")).toBeNull();
  });

  it("marca una sola vez cada tramo fuera de banda: ■ bajo (alarma), ▲ alto (advertencia)", () => {
    const { container } = render(
      <Series values={[20, 10, 9, 20, 60, 61, 20]} band={{ min: 15, max: 50 }} tag="Presión" />
    );
    expect(container.querySelectorAll("rect.fill-status-alarm")).toHaveLength(1);
    expect(container.querySelectorAll("path.stroke-status-warning").length).toBeGreaterThan(0);
  });

  it("los huecos (null) cortan la línea en vez de inventar lecturas", () => {
    const { container } = render(<Series values={[20, 21, null, null, 22, 23]} tag="Con hueco" />);
    expect(container.querySelectorAll("path.stroke-fg")).toHaveLength(2);
  });
});

describe("Histograma (F24b)", () => {
  it("agrupa por intervalos y colorea solo lo que sale de la banda", () => {
    const { container } = render(
      <Histogram values={[0.1, 0.5, 0.6, 0.6, 2.5]} step={0.1} band={{ min: 0.2, max: 2 }} unit="mg/L" tag="Cloro" />
    );
    expect(screen.getAllByRole("img", { name: "Cloro" }).length).toBeGreaterThan(0);
    expect(container.querySelectorAll(".bg-status-alarm").length).toBeGreaterThan(0);
    expect(container.querySelectorAll(".border-status-warning").length).toBeGreaterThan(0);
  });

  it("sin valores lo dice", () => {
    render(<Histogram values={[]} step={1} band={{ min: null, max: 72 }} unit="h" tag="Edad" />);
    expect(screen.getByText("Sin datos.")).toBeTruthy();
  });
});
