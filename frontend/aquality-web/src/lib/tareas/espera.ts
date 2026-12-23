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
import { describeApiError } from "@/lib/api/errors";

/** Reintentos automáticos ante un error transitorio antes de mostrarlo. */
export const REINTENTOS_TRANSITORIOS = 3;

/** Plazos de espera por flujo (2× el límite duro de la tarea + margen). */
export const PLAZOS_MS = {
  cierre: 7 * 60_000,
  contingency: 7 * 60_000,
  calibracion: 11 * 60_000,
  auditoria: 65 * 60_000,
  reporte: 11 * 60_000,
  visita: 7 * 60_000,
  red: 11 * 60_000,
  informe: 11 * 60_000,
} as const;

/** Error que indica que la espera superó su plazo sin que la tarea terminara. */
export class EsperaVencida extends Error {
  constructor(public readonly plazoMs: number) {
    super(
      `La tarea no terminó en ${Math.round(plazoMs / 60_000)} min. Puede seguir en cola o el ` +
        "worker no está respondiendo. Reintenta la consulta o revisa el estado de los servicios."
    );
    this.name = "EsperaVencida";
  }
}

/** ¿El error es de los que suelen pasar solos (proxy, arranque, red)? */
export function esErrorTransitorio(err: unknown): boolean {
  if (err instanceof EsperaVencida) return false;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- errores de axios sin tipo común
  const e = err as any;
  const estado: number | undefined = e?.response?.status;
  if (estado !== undefined) return estado === 502 || estado === 503 || estado === 504;
  return e?.code === "ECONNABORTED" || e?.code === "ERR_NETWORK" || e?.code === "ETIMEDOUT" || !!e?.request;
}

/** `retry` para TanStack Query: solo errores transitorios, pocas veces. */
export function reintentarSiTransitorio(intentos: number, err: unknown): boolean {
  return esErrorTransitorio(err) && intentos < REINTENTOS_TRANSITORIOS;
}

/** `retryDelay`: 1 s, 2 s, 4 s… hasta 8 s. */
export function retrasoReintento(intento: number): number {
  return Math.min(1000 * 2 ** intento, 8000);
}

/** Mensaje para el usuario, con una pista si el error es transitorio. */
export function describirErrorEspera(err: unknown): string {
  if (err instanceof EsperaVencida) return err.message;
  const base = describeApiError(err);
  return esErrorTransitorio(err)
    ? `${base} Se reintentó ${REINTENTOS_TRANSITORIOS} veces; el servidor puede estar arrancando o saturado.`
    : base;
}

/**
 * Plazo de una espera ligada a `clave` (un task_id, un run, un plan). Se
 * reinicia cuando cambia la clave o al reintentar. `comprobar()` lanza
 * `EsperaVencida` si el plazo pasó; se llama dentro del `queryFn`.
 */
export function usePlazoEspera(clave: unknown, plazoMs: number) {
  const inicio = useRef<number | null>(null);
  useEffect(() => {
    inicio.current = null;
  }, [clave]);
  const comprobar = useCallback(() => {
    const ahora = Date.now();
    if (inicio.current === null) inicio.current = ahora;
    if (ahora - inicio.current > plazoMs) throw new EsperaVencida(plazoMs);
  }, [plazoMs]);
  const reiniciar = useCallback(() => {
    inicio.current = null;
  }, []);
  return { comprobar, reiniciar };
}

/** `refetchInterval` que se detiene si la consulta quedó en error. */
export function intervaloMientras(
  enCurso: boolean,
  estadoConsulta: "pending" | "error" | "success",
  intervaloMs: number
): number | false {
  return enCurso && estadoConsulta !== "error" ? intervaloMs : false;
}
