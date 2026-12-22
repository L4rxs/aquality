// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, test } from "vitest";
import { currentShift } from "./shift";

// Hora de Colombia = UTC − 5
test.each([
  ["2026-12-22T10:59:59Z", "Turno de la noche"],
  ["2026-12-22T11:00:00Z", "Turno de la mañana"],
  ["2026-12-22T18:59:59Z", "Turno de la mañana"],
  ["2026-12-22T19:00:00Z", "Turno de la tarde"],
  ["2026-12-23T02:59:59Z", "Turno de la tarde"],
  ["2026-12-23T03:00:00Z", "Turno de la noche"],
])("%s → %s", (instant, title) => {
  expect(currentShift(new Date(instant)).title).toBe(title);
});

test("la fecha es la de Colombia, no la UTC", () => {
  expect(currentShift(new Date("2026-12-23T03:00:00Z")).date).toBe("Martes, 22 de diciembre de 2026");
});
