// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

/**
 * Activity indicator without a spinner (F24b, DESIGN.md: indeterminate bar). `BusyInline` goes
 * inside a button, the size of an icon; the block carries text.
 */
export function BusyInline({ className = "" }: { className?: string }) {
  return (
    <span className={`relative inline-block h-1 w-4 shrink-0 overflow-hidden rounded-full bg-current/20 ${className}`} aria-hidden>
      <span className="barra-indeterminada absolute inset-y-0 w-1/2 rounded-full bg-current" />
    </span>
  );
}

export function BusyBlock({ text, className = "" }: { text: string; className?: string }) {
  return (
    <div role="status" className={`flex flex-col items-center gap-2 py-6 text-fg-muted ${className}`}>
      <span className="relative block h-0.5 w-32 overflow-hidden rounded-full bg-line" aria-hidden>
        <span className="barra-indeterminada absolute inset-y-0 w-1/3 bg-fg-muted" />
      </span>
      <span className="text-[15px]">{text}</span>
    </div>
  );
}
