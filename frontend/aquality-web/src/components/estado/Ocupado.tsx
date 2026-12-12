// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

/**
 * Indicador de actividad sin girador (F24b, DESIGN.md: barra indeterminada).
 * `enLinea` va dentro de un botón, del tamaño de un icono; el bloque lleva texto.
 */
export function OcupadoEnLinea({ className = "" }: { className?: string }) {
  return (
    <span className={`relative inline-block h-1 w-4 shrink-0 overflow-hidden rounded-full bg-current/20 ${className}`} aria-hidden>
      <span className="barra-indeterminada absolute inset-y-0 w-1/2 rounded-full bg-current" />
    </span>
  );
}

export function OcupadoBloque({ texto, className = "" }: { texto: string; className?: string }) {
  return (
    <div role="status" className={`flex flex-col items-center gap-2 py-6 text-fg-muted ${className}`}>
      <span className="relative block h-0.5 w-32 overflow-hidden rounded-full bg-line" aria-hidden>
        <span className="barra-indeterminada absolute inset-y-0 w-1/3 bg-fg-muted" />
      </span>
      <span className="text-[15px]">{texto}</span>
    </div>
  );
}
