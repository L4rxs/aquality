// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import { RotateCcw } from "lucide-react";

type ErrorConReintentoProps = {
  /** Qué no se pudo hacer, p. ej. "No se pudo analizar el cierre." */
  titulo: string;
  /** Detalle del error (mensaje de la API o del plazo vencido). */
  detalle: string | null;
  /** Vuelve a intentar; si no se pasa, no se muestra el botón. */
  onReintentar?: () => void;
  /** Texto del botón. */
  textoBoton?: string;
  /** Indicación adicional (qué revisar). */
  pista?: string;
};

/**
 * Error de una tarea con la opción de reintentar (paso 0 de F10a): ninguna
 * espera de tarea queda sin salida. Alarma con forma ■ (DESIGN.md) y botón de
 * 44 px.
 */
export default function ErrorConReintento({
  titulo,
  detalle,
  onReintentar,
  textoBoton = "Reintentar",
  pista,
}: ErrorConReintentoProps) {
  return (
    <div role="alert" className="rounded-lg border border-status-alarm/40 bg-status-alarm/10 p-3 text-xs text-fg">
      <p>
        <span className="font-bold text-status-alarm">■ {titulo}</span> {detalle ?? "Error sin detalle."}
      </p>
      {pista && <p className="mt-1 text-fg-muted">{pista}</p>}
      {onReintentar && (
        <button
          type="button"
          onClick={onReintentar}
          className="mt-2 inline-flex min-h-[44px] items-center gap-1.5 rounded-md border border-border px-3 text-xs font-semibold text-fg hover:bg-surface-raised focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          {textoBoton}
        </button>
      )}
    </div>
  );
}
