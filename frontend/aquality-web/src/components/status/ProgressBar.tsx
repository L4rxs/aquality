// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { fmtInt } from "@/lib/format";

/** Progress reported by the server for a long task (GET /tasks/{id}). */
export type TaskProgress = {
  /** 0–100; 0 while the task has not reported any stage. */
  percentage: number;
  /** Text of the current stage, as the task writes it ("Construyendo el PDF"). */
  message: string | null;
  /** The task is still waiting for a free worker. */
  queueName?: boolean;
};

/** Progress taken from the response of GET /tasks/{id}. */
export function taskProgress(
  t: { state?: string | null; progress?: number | null; message?: string | null } | null | undefined
): TaskProgress {
  return { percentage: t?.progress ?? 0, message: t?.message ?? null, queueName: !t || t.state === "PENDING" };
}

/**
 * Real progress bar (F24b). Determinate as soon as the task reports its first stage; before that,
 * the thin indeterminate bar of DESIGN.md with the text "En cola…" or "Iniciando…". It does not
 * invent progress: the width is the percentage published by the server.
 */
export default function ProgressBar({ title, progress }: { title: string; progress: TaskProgress }) {
  const determined = progress.percentage > 0;
  const text = progress.message ?? (progress.queueName ? "En cola, esperando un worker libre…" : "Iniciando…");
  return (
    <div className="flex flex-col gap-1.5" aria-live="polite">
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="font-semibold text-fg">{title}</span>
        {determined && <span className="metric-value text-fg-muted">{fmtInt(progress.percentage)} %</span>}
      </div>
      <div
        role="progressbar"
        aria-label={title}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={determined ? progress.percentage : undefined}
        aria-valuetext={determined ? `${fmtInt(progress.percentage)} %: ${text}` : text}
        className="relative h-1.5 w-full overflow-hidden rounded-full bg-surface-raised"
      >
        {determined ? (
          <div
            className="h-full rounded-full bg-fg transition-[width] duration-[var(--duration-slow)] ease-[var(--ease-out-expo)]"
            style={{ width: `${progress.percentage}%` }}
          />
        ) : (
          <div className="barra-indeterminada absolute inset-y-0 w-1/3 rounded-full bg-fg-muted" />
        )}
      </div>
      <span className="text-[13px] text-fg-muted">{text}</span>
    </div>
  );
}
