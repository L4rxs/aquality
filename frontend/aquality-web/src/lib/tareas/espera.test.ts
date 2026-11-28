// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import {
  EsperaVencida,
  REINTENTOS_TRANSITORIOS,
  describirErrorEspera,
  esErrorTransitorio,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
} from "./espera";
import { errorHttp, errorTiempoAgotado } from "@/test/utilidades";

describe("política de espera de tareas (paso 0 de F10a)", () => {
  it("trata 502, 503, 504, tiempo agotado y red caída como transitorios", () => {
    for (const s of [502, 503, 504]) expect(esErrorTransitorio(errorHttp(s))).toBe(true);
    expect(esErrorTransitorio(errorTiempoAgotado())).toBe(true);
    expect(esErrorTransitorio({ code: "ERR_NETWORK", request: {} })).toBe(true);
  });

  it("no reintenta errores que no se arreglan solos ni un plazo vencido", () => {
    for (const s of [400, 403, 404, 422, 500]) expect(esErrorTransitorio(errorHttp(s))).toBe(false);
    expect(esErrorTransitorio(new EsperaVencida(60_000))).toBe(false);
  });

  it("reintenta un transitorio solo unas pocas veces, con espera creciente acotada", () => {
    expect(reintentarSiTransitorio(0, errorHttp(502))).toBe(true);
    expect(reintentarSiTransitorio(REINTENTOS_TRANSITORIOS, errorHttp(502))).toBe(false);
    expect(reintentarSiTransitorio(0, errorHttp(404))).toBe(false);
    expect([0, 1, 2, 3, 10].map(retrasoReintento)).toEqual([1000, 2000, 4000, 8000, 8000]);
  });

  it("deja de sondear cuando la consulta queda en error o la tarea terminó", () => {
    expect(intervaloMientras(true, "success", 1000)).toBe(1000);
    expect(intervaloMientras(true, "error", 1000)).toBe(false);
    expect(intervaloMientras(false, "success", 1000)).toBe(false);
  });

  it("explica el 502 y el plazo vencido en español", () => {
    expect(describirErrorEspera(errorHttp(502))).toMatch(/Error del servidor \(502\).*Se reintentó 3 veces/);
    expect(describirErrorEspera(errorTiempoAgotado())).toMatch(/tardó demasiado/);
    expect(describirErrorEspera(new EsperaVencida(7 * 60_000))).toMatch(/no terminó en 7 min/);
  });
});
