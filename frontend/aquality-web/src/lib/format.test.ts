// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, test } from "vitest";
import { fmtInt, fmtNum, parseNum } from "./format";

test("un dato que falta se dice, nunca sale como 0", () => {
  for (const missing of [null, undefined]) {
    expect(fmtNum(missing, 2)).toBe("Sin datos");
    expect(fmtInt(missing)).toBe("Sin datos");
  }
  expect(fmtNum(0, 1)).toBe("0,0");
  expect(fmtInt(0)).toBe("0");
});

test("un número escrito a la colombiana se entiende igual, y lo ambiguo no se adivina", () => {
  const understood: Array<[string, number]> = [
    ["12.500", 12500], ["12.000", 12000], ["1.250.000,5", 1250000.5], ["12,5", 12.5], ["12500", 12500], [" 0 ", 0], ["0,125", 0.125],
  ];
  for (const [typed, value] of understood) expect(parseNum(typed), typed).toBe(value);
  for (const typed of ["", "12.5", "1,250.00", "1.25.000", "0.500", "-5", "1e20", "12 500", "abc", "12,"]) {
    expect(parseNum(typed), typed).toBeNull();
  }
});
