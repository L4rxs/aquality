// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { expect, test } from "vitest";
import { fmtInt, fmtNum } from "./format";

test("un dato que falta se dice, nunca sale como 0", () => {
  for (const missing of [null, undefined]) {
    expect(fmtNum(missing, 2)).toBe("Sin datos");
    expect(fmtInt(missing)).toBe("Sin datos");
  }
  expect(fmtNum(0, 1)).toBe("0,0");
  expect(fmtInt(0)).toBe("0");
});
