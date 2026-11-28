// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";

/**
 * Logo de AQUALITY: una A de dos planos plegados con una gota tallada dentro.
 *
 * Regla de marca: el símbolo es gris en reposo. Solo al pasar el cursor, pulsar
 * o recibir foco, la A toma un azul y la gota otro más claro que resplandece.
 * Los colores salen de los tokens --brand-* (ver globals.css).
 */

const LEGS = [
  { points: "60,8 12,110 34,110 60,50", opacity: 1 },
  { points: "60,8 108,110 86,110 60,50", opacity: 0.5 },
];

const DROP = [
  { points: "60,58 47,89 60,94", opacity: 1 },
  { points: "60,58 60,94 73,89", opacity: 0.62 },
  { points: "47,89 51,107 60,94", opacity: 0.8 },
  { points: "51,107 60,117 60,94", opacity: 0.55 },
  { points: "60,117 69,107 60,94", opacity: 0.32 },
  { points: "69,107 73,89 60,94", opacity: 0.45 },
];

type MarkProps = {
  /** Ancho en px; el alto conserva la proporción 120:124. */
  size?: number;
  className?: string;
  /** Nombre accesible. Si se omite, el símbolo es decorativo. */
  title?: string;
};

/**
 * Símbolo solo. Reacciona al estado de su ancestro con la clase `group/logo`
 * (un enlace o botón), así toda el área pulsable activa el color.
 */
export function AqualityMark({ size = 28, className, title }: MarkProps) {
  return (
    <svg
      viewBox="0 0 120 124"
      width={size}
      height={Math.round((size * 124) / 120)}
      className={cn("shrink-0", className)}
      role={title ? "img" : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <g className="fill-brand-rest transition-[fill] duration-150 ease-out group-hover/logo:fill-brand-a group-active/logo:fill-brand-a group-focus-visible/logo:fill-brand-a">
        {LEGS.map((f) => (
          <polygon key={f.points} points={f.points} fillOpacity={f.opacity} />
        ))}
      </g>
      <g className="fill-brand-rest transition-[fill,filter] duration-150 ease-out group-hover/logo:fill-brand-drop group-active/logo:fill-brand-drop group-focus-visible/logo:fill-brand-drop group-hover/logo:brand-drop-glow group-active/logo:brand-drop-glow group-focus-visible/logo:brand-drop-glow">
        {DROP.map((f) => (
          <polygon key={f.points} points={f.points} fillOpacity={f.opacity} />
        ))}
      </g>
    </svg>
  );
}

type LogoProps = {
  /** Destino del enlace. Sin `href` se renderiza un contenedor no navegable. */
  href?: string;
  size?: number;
  /** Muestra el nombre junto al símbolo. */
  wordmark?: boolean;
  className?: string;
  wordmarkClassName?: string;
  /** Nombre accesible del enlace cuando no hay texto visible. */
  label?: string;
};

/** Símbolo con nombre opcional, como enlace o como bloque estático. */
export default function AqualityLogo({
  href,
  size = 28,
  wordmark = true,
  className,
  wordmarkClassName,
  label = "AQUALITY",
}: LogoProps) {
  const content = (
    <>
      <AqualityMark size={size} title={wordmark ? undefined : label} />
      {wordmark && (
        <span className={cn("font-bold tracking-[0.06em] text-fg", wordmarkClassName)}>
          AQUALITY
        </span>
      )}
    </>
  );

  const classes = cn("group/logo inline-flex items-center gap-2.5 rounded-sm", className);

  if (href) {
    return (
      <Link href={href} className={classes} aria-label={wordmark ? undefined : label}>
        {content}
      </Link>
    );
  }

  return (
    <span className={classes} tabIndex={-1}>
      {content}
    </span>
  );
}
