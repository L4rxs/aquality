// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Política común para esperar tareas largas (cierre, calibración, auditoría,
 * reportes, visitas, carga de redes). Paso 0 de F10a, tras la verificación de
 * F9: un 502 de Caddy en el primer cierre dejó la pantalla esperando sin
 * mostrar el error.
 *
 * Reglas:
 * - un error transitorio (502/503/504, sin conexión o tiempo agotado) se
 *   reintenta solo unas pocas veces con espera creciente;
 * - si sigue fallando, el sondeo SE DETIENE y se muestra el error con la opción
 *   de reintentar;
 * - ninguna espera es indefinida: cada flujo tiene un plazo (algo más que la
 *   limpieza de tareas colgadas del backend, F3) y al vencer se informa.
 */
import { useCallback, useEffect, useRef } from "react";
import { asApiError, describeApiError } from "@/lib/api/errors";

/** Reintentos automáticos ante un error transitorio antes de mostrarlo. */
export const TRANSIENT_RETRIES = 3;

/** Plazos de espera por flujo (2× el límite duro de la tarea + margen). */
export const TIMEOUTS_MS = {
  shutdown: 7 * 60_000,
  contingency: 7 * 60_000,
  calibration: 11 * 60_000,
  audit: 65 * 60_000,
  report: 11 * 60_000,
  visit: 7 * 60_000,
  network: 11 * 60_000,
  preliminaryReport: 11 * 60_000,
} as const;

/** Error que indica que la espera superó su plazo sin que la tarea terminara. */
export class WaitTimeoutError extends Error {
  constructor(public readonly timeoutMs: number) {
    super(
      `La tarea no terminó en ${Math.round(timeoutMs / 60_000)} min. Puede seguir en cola o el ` +
        "worker no está respondiendo. Reintenta la consulta o revisa el estado de los servicios."
    );
    this.name = "WaitTimeoutError";
  }
}

/** ¿El error es de los que suelen pasar solos (proxy, arranque, red)? */
export function isTransientError(err: unknown): boolean {
  if (err instanceof WaitTimeoutError) return false;
  const e = asApiError(err);
  const status = e.response?.status;
  if (status !== undefined) return status === 502 || status === 503 || status === 504;
  return e.code === "ECONNABORTED" || e.code === "ERR_NETWORK" || e.code === "ETIMEDOUT" || !!e.request;
}

/** `retry` para TanStack Query: solo errores transitorios, pocas veces. */
export function retryIfTransient(attempts: number, err: unknown): boolean {
  return isTransientError(err) && attempts < TRANSIENT_RETRIES;
}

/** `retryDelay`: 1 s, 2 s, 4 s… hasta 8 s. */
export function retryDelay(attempt: number): number {
  return Math.min(1000 * 2 ** attempt, 8000);
}

/** Mensaje para el usuario, con una pista si el error es transitorio. */
export function describeWaitError(err: unknown): string {
  if (err instanceof WaitTimeoutError) return err.message;
  const base = describeApiError(err);
  return isTransientError(err)
    ? `${base} Se reintentó ${TRANSIENT_RETRIES} veces; el servidor puede estar arrancando o saturado.`
    : base;
}

/**
 * Plazo de una espera ligada a `clave` (un task_id, un run, un plan). Se
 * reinicia cuando cambia la clave o al reintentar. `comprobar()` lanza
 * `EsperaVencida` si el plazo pasó; se llama dentro del `queryFn`.
 */
export function useElapsedTimeout(key: unknown, timeoutMs: number) {
  const start = useRef<number | null>(null);
  useEffect(() => {
    start.current = null;
  }, [key]);
  const check = useCallback(() => {
    const now = Date.now();
    if (start.current === null) start.current = now;
    if (now - start.current > timeoutMs) throw new WaitTimeoutError(timeoutMs);
  }, [timeoutMs]);
  const restart = useCallback(() => {
    start.current = null;
  }, []);
  return { check, restart };
}

/** `refetchInterval` que se detiene si la consulta quedó en error. */
export function pollInterval(
  inProgress: boolean,
  queryStatus: "pending" | "error" | "success",
  intervalMs: number
): number | false {
  return inProgress && queryStatus !== "error" ? intervalMs : false;
}
