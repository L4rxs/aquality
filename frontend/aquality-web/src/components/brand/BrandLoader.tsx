// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

// Mismo dibujo que AqualityMark (components/brand/AqualityLogo.tsx): no se redibuja la marca.
const LEGS = [
  { points: "60,8 12,110 34,110 60,50", opacity: 1 },
  { points: "60,8 108,110 86,110 60,50", opacity: 0.5 },
];
const DROP = [
  { points: "51,107 60,117 60,94", opacity: 0.55 },
  { points: "60,117 69,107 60,94", opacity: 0.32 },
  { points: "47,89 51,107 60,94", opacity: 0.8 },
  { points: "69,107 73,89 60,94", opacity: 0.45 },
  { points: "60,58 47,89 60,94", opacity: 1 },
  { points: "60,58 60,94 73,89", opacity: 0.62 },
];

/**
 * Animación de marca de la carga inicial (F24b): el símbolo en gris de reposo
 * y las facetas de la gota que aparecen una vez, de abajo arriba, como si se
 * llenara. Discreta, sin color (el azul es solo para la interacción), y con
 * "reducir movimiento" aparece entera de inmediato.
 */
export default function MarcaCarga({ texto }: { texto: string }) {
  return (
    <div className="flex flex-col items-center gap-4" role="status">
      <svg viewBox="0 0 120 124" width={56} height={58} aria-hidden className="shrink-0">
        <g className="fill-brand-rest">
          {LEGS.map((f) => (
            <polygon key={f.points} points={f.points} fillOpacity={f.opacity} />
          ))}
        </g>
        <g className="fill-brand-rest">
          {DROP.map((f, i) => (
            <polygon
              key={f.points}
              points={f.points}
              fillOpacity={f.opacity}
              className="faceta-carga"
              style={{ animationDelay: `${120 + i * 70}ms` }}
            />
          ))}
        </g>
      </svg>
      <div className="h-0.5 w-28 overflow-hidden rounded-full bg-surface-raised" aria-hidden>
        <div className="barra-indeterminada h-full w-1/3 bg-fg-muted" />
      </div>
      <span className="text-[13px] text-fg-muted">{texto}</span>
    </div>
  );
}
