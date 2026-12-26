// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// F25: the remote control table is drawn in stretches for networks with thousands of valves.
import { describe, expect, it } from "vitest";
import { visibleRows, ROW_STEP } from "./DeviceList";
import type { Device } from "@/hooks/useRemoteControl";

const device = (i: number): Device => ({
  id: `V${i}`,
  type: "valve",
  status: "open",
  statusSource: "modelo",
  diameter_mm: 100,
  zone: "a → b",
  lon: null,
  lat: null,
});

describe("visibleRows", () => {
  const many = Array.from({ length: 2918 }, (_, i) => device(i));

  it("dibuja solo el primer tramo", () => {
    expect(visibleRows(many, ROW_STEP, null)).toHaveLength(ROW_STEP);
  });

  it("agrega la seleccionada aunque esté más abajo", () => {
    const rows = visibleRows(many, ROW_STEP, "V2900");
    expect(rows).toHaveLength(ROW_STEP + 1);
    expect(rows.at(-1)?.id).toBe("V2900");
  });

  it("no duplica la seleccionada si ya se ve", () => {
    expect(visibleRows(many, ROW_STEP, "V3")).toHaveLength(ROW_STEP);
  });
});
