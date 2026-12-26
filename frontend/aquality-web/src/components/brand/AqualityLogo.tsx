// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import Link from "next/link";
import { cn } from "@/lib/utils";

/**
 * AQUALITY logo: an A of two folded planes with a drop carved inside.
 *
 * Brand rule: the symbol is grey at rest. Only on hover, press or focus does the A take a blue and
 * the drop a lighter one that glows. The colours come from the --brand-* tokens (see globals.css).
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
  /** Width in px; the height keeps the 120:124 ratio. */
  size?: number;
  className?: string;
  /** Accessible name. If it is omitted, the symbol is decorative. */
  title?: string;
};

/**
 * Symbol alone. It reacts to the state of its ancestor with the `group/logo` class (a link or a
 * button), so the whole clickable area activates the colour.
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
  /** Target of the link. Without `href` a non-navigable container is rendered. */
  href?: string;
  size?: number;
  /** Shows the name next to the symbol. */
  wordmark?: boolean;
  className?: string;
  wordmarkClassName?: string;
  /** Accessible name of the link when there is no visible text. */
  label?: string;
};

/** Symbol with an optional name, as a link or as a static block. */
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
