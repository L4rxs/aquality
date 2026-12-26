// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F25: la tabla de telecontrol dibuja por tramos para redes con miles de válvulas.
import { describe, expect, it } from "vitest";
import { filasVisibles, PASO_FILAS } from "./DeviceList";
import type { Dispositivo } from "@/hooks/useRemoteControl";

const dispositivo = (i: number): Dispositivo => ({
  id: `V${i}`,
  tipo: "valve",
  estado: "open",
  fuenteEstado: "modelo",
  diametro_mm: 100,
  zona: "a → b",
  lon: null,
  lat: null,
});

describe("filasVisibles", () => {
  const muchas = Array.from({ length: 2918 }, (_, i) => dispositivo(i));

  it("dibuja solo el primer tramo", () => {
    expect(filasVisibles(muchas, PASO_FILAS, null)).toHaveLength(PASO_FILAS);
  });

  it("agrega la seleccionada aunque esté más abajo", () => {
    const filas = filasVisibles(muchas, PASO_FILAS, "V2900");
    expect(filas).toHaveLength(PASO_FILAS + 1);
    expect(filas.at(-1)?.id).toBe("V2900");
  });

  it("no duplica la seleccionada si ya se ve", () => {
    expect(filasVisibles(muchas, PASO_FILAS, "V3")).toHaveLength(PASO_FILAS);
  });
});
