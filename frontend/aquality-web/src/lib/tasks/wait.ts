// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
/**
 * Common policy to wait for long tasks (shutdown, calibration, audit, reports, visits, network
 * load). Step 0 of F10a, after the verification of F9: a Caddy 502 in the first shutdown left the
 * screen waiting without showing the error.
 *
 * Rules:
 * - a transient error (502/503/504, no connection or timeout) is retried by itself only a few times
 *   with a growing wait;
 * - if it keeps failing, the polling STOPS and the error is shown with the option to retry;
 * - no wait is endless: each flow has a timeout (somewhat longer than the cleanup of hung tasks of
 *   the backend, F3) and when it expires it is reported.
 */
import { useCallback, useEffect, useRef } from "react";
import { asApiError, describeApiError } from "@/lib/api/errors";

/** Automatic retries after a transient error before showing it. */
export const TRANSIENT_RETRIES = 3;

/** Waiting timeouts per flow (2× the hard limit of the task + margin). */
export const TIMEOUTS_MS = {
  shutdown: 7 * 60_000,
  contingency: 7 * 60_000,
  calibration: 11 * 60_000,
  // E1c: 600 s of the task, plus the wait in the queue
  roughness: 21 * 60_000,
  audit: 65 * 60_000,
  report: 11 * 60_000,
  visit: 7 * 60_000,
  network: 11 * 60_000,
  preliminaryReport: 11 * 60_000,
} as const;

/** Error that says the wait exceeded its timeout without the task ending. */
export class WaitTimeoutError extends Error {
  constructor(public readonly timeoutMs: number) {
    super(
      `La tarea no terminó en ${Math.round(timeoutMs / 60_000)} min. Puede seguir en cola o el ` +
        "worker no está respondiendo. Reintenta la consulta o revisa el estado de los servicios."
    );
    this.name = "WaitTimeoutError";
  }
}

/** Is the error one of those that usually go away by themselves (proxy, start-up, network)? */
export function isTransientError(err: unknown): boolean {
  if (err instanceof WaitTimeoutError) return false;
  const e = asApiError(err);
  const status = e.response?.status;
  if (status !== undefined) return status === 502 || status === 503 || status === 504;
  return e.code === "ECONNABORTED" || e.code === "ERR_NETWORK" || e.code === "ETIMEDOUT" || !!e.request;
}

/** `retry` for TanStack Query: transient errors only, a few times. */
export function retryIfTransient(attempts: number, err: unknown): boolean {
  return isTransientError(err) && attempts < TRANSIENT_RETRIES;
}

/** `retryDelay`: 1 s, 2 s, 4 s… up to 8 s. */
export function retryDelay(attempt: number): number {
  return Math.min(1000 * 2 ** attempt, 8000);
}

/** Message for the user, with a hint if the error is transient. */
export function describeWaitError(err: unknown): string {
  if (err instanceof WaitTimeoutError) return err.message;
  const base = describeApiError(err);
  return isTransientError(err)
    ? `${base} Se reintentó ${TRANSIENT_RETRIES} veces; el servidor puede estar arrancando o saturado.`
    : base;
}

/**
 * Timeout of a wait tied to `key` (a task_id, a run, a plan). It restarts when the key changes
 * or on retry. `check()` throws `WaitTimeoutError` if the period has passed; it is called inside the
 * `queryFn`.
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

/** `refetchInterval` that stops if the query ended in error. */
export function pollInterval(
  inProgress: boolean,
  queryStatus: "pending" | "error" | "success",
  intervalMs: number
): number | false {
  return inProgress && queryStatus !== "error" ? intervalMs : false;
}
