// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { RotateCcw } from "lucide-react";

type ErrorWithRetryProps = {
  /** What could not be done, e.g. "No se pudo analizar el cierre." */
  title: string;
  /** Detail of the error (message from the API or from the expired timeout). */
  detail: string | null;
  /** Tries again; if it is not given, the button is not shown. */
  onRetry?: () => void;
  /** Text of the button. */
  buttonText?: string;
  /** Additional hint (what to check). */
  track?: string;
};

/**
 * Error of a task with the option to retry (step 0 of F10a): no wait for a task is left without a
 * way out. Alarm with the ■ shape (DESIGN.md) and a 44 px button.
 */
export default function ErrorWithRetry({
  title,
  detail,
  onRetry,
  buttonText = "Reintentar",
  track,
}: ErrorWithRetryProps) {
  return (
    <div role="alert" className="rounded-lg border border-status-alarm/40 bg-status-alarm/10 p-3 text-xs text-fg">
      <p>
        <span className="font-bold text-status-alarm">■ {title}</span> {detail ?? "Error sin detalle."}
      </p>
      {track && <p className="mt-1 text-fg-muted">{track}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-2 inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border px-3 text-xs font-semibold text-fg hover:bg-surface-raised focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          {buttonText}
        </button>
      )}
    </div>
  );
}
