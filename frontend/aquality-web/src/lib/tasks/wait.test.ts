// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { describe, expect, it } from "vitest";
import {
  WaitTimeoutError,
  TRANSIENT_RETRIES,
  describeWaitError,
  isTransientError,
  pollInterval,
  retryIfTransient,
  retryDelay,
} from "./wait";
import { errorHttp, timedOutError } from "@/test/utilities";

describe("política de espera de tareas (paso 0 de F10a)", () => {
  it("trata 502, 503, 504, tiempo agotado y red caída como transitorios", () => {
    for (const s of [502, 503, 504]) expect(isTransientError(errorHttp(s))).toBe(true);
    expect(isTransientError(timedOutError())).toBe(true);
    expect(isTransientError({ code: "ERR_NETWORK", request: {} })).toBe(true);
  });

  it("no reintenta errores que no se arreglan solos ni un plazo vencido", () => {
    for (const s of [400, 403, 404, 422, 500]) expect(isTransientError(errorHttp(s))).toBe(false);
    expect(isTransientError(new WaitTimeoutError(60_000))).toBe(false);
  });

  it("reintenta un transitorio solo unas pocas veces, con espera creciente acotada", () => {
    expect(retryIfTransient(0, errorHttp(502))).toBe(true);
    expect(retryIfTransient(TRANSIENT_RETRIES, errorHttp(502))).toBe(false);
    expect(retryIfTransient(0, errorHttp(404))).toBe(false);
    expect([0, 1, 2, 3, 10].map(retryDelay)).toEqual([1000, 2000, 4000, 8000, 8000]);
  });

  it("deja de sondear cuando la consulta queda en error o la tarea terminó", () => {
    expect(pollInterval(true, "success", 1000)).toBe(1000);
    expect(pollInterval(true, "error", 1000)).toBe(false);
    expect(pollInterval(false, "success", 1000)).toBe(false);
  });

  it("explica el 502 y el plazo vencido en español", () => {
    expect(describeWaitError(errorHttp(502))).toMatch(/Error del servidor \(502\).*Se reintentó 3 veces/);
    expect(describeWaitError(timedOutError())).toMatch(/tardó demasiado/);
    expect(describeWaitError(new WaitTimeoutError(7 * 60_000))).toMatch(/no terminó en 7 min/);
  });
});
