// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { fmtInt } from "@/lib/format";

/** Progreso que informa el servidor para una tarea larga (GET /tareas/{id}). */
export type ProgresoTarea = {
  /** 0–100; 0 mientras la tarea no ha informado ninguna etapa. */
  porcentaje: number;
  /** Texto de la etapa en curso, tal como lo escribe la tarea ("Construyendo el PDF"). */
  mensaje: string | null;
  /** La tarea aún espera un worker libre. */
  enCola?: boolean;
};

/** Progreso a partir de la respuesta de GET /tareas/{id}. */
export function progresoDeTarea(
  t: { state?: string | null; progress?: number | null; mensaje?: string | null } | null | undefined
): ProgresoTarea {
  return { porcentaje: t?.progress ?? 0, mensaje: t?.mensaje ?? null, enCola: !t || t.state === "PENDING" };
}

/**
 * Barra de progreso real (F24b). Determinada en cuanto la tarea informa su
 * primera etapa; antes, la barra indeterminada fina de DESIGN.md con el texto
 * "En cola…" o "Iniciando…". No inventa avance: el ancho es el porcentaje que
 * publicó el servidor.
 */
export default function BarraProgreso({ titulo, progreso }: { titulo: string; progreso: ProgresoTarea }) {
  const determinada = progreso.porcentaje > 0;
  const texto = progreso.mensaje ?? (progreso.enCola ? "En cola, esperando un worker libre…" : "Iniciando…");
  return (
    <div className="flex flex-col gap-1.5" aria-live="polite">
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="font-semibold text-fg">{titulo}</span>
        {determinada && <span className="metric-value text-fg-muted">{fmtInt(progreso.porcentaje)} %</span>}
      </div>
      <div
        role="progressbar"
        aria-label={titulo}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={determinada ? progreso.porcentaje : undefined}
        aria-valuetext={determinada ? `${fmtInt(progreso.porcentaje)} %: ${texto}` : texto}
        className="relative h-1.5 w-full overflow-hidden rounded-full bg-surface-raised"
      >
        {determinada ? (
          <div
            className="h-full rounded-full bg-fg transition-[width] duration-[var(--duration-slow)] ease-[var(--ease-out-expo)]"
            style={{ width: `${progreso.porcentaje}%` }}
          />
        ) : (
          <div className="barra-indeterminada absolute inset-y-0 w-1/3 rounded-full bg-fg-muted" />
        )}
      </div>
      <span className="text-[13px] text-fg-muted">{texto}</span>
    </div>
  );
}
