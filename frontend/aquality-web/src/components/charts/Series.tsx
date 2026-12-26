// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React, { useEffect, useId, useRef, useState } from "react";
import { fmtNum } from "@/lib/format";

/**
 * Gráficas de serie del lenguaje visual (F24b, DESIGN.md "Visualización de datos").
 *
 * - Serie principal en `fg`, segunda serie en `data-alt`, banda normal y
 *   referencias en `line-strong`. Solo los puntos fuera de banda toman color,
 *   con su forma: ■ por debajo del mínimo (alarma) y ▲ por encima del máximo
 *   (advertencia), salvo que `fueraDeBanda` diga otra cosa.
 * - Un hueco (null) corta la línea: nunca se interpola un dato que no existe.
 * - SVG con clases de tokens: sigue el tema y no depende del canvas.
 */

export type Band = { min: number | null; max: number | null };

type Severity = "alarm" | "warning";

export type SeriesProps = {
  values: (number | null)[];
  /** Segunda serie neutra (comparación), opcional. */
  comparison?: (number | null)[];
  band?: Band;
  /** Línea de referencia (p. ej. el límite SSPD), con su rótulo. */
  reference?: { value: number; label: string };
  /** Severidad por debajo del mínimo y por encima del máximo de la banda. */
  outOfBand?: { low: Severity; high: Severity };
  /** Escala vertical fija; si no, se ajusta a los datos y a la banda. */
  domain?: [number, number];
  height?: number;
  /** Con ejes: rótulos de las marcas del eje x (mismo largo que `valores`) y unidad del eje y. */
  axes?: { labelsX: string[]; unit: string; decimals?: number };
  /** Texto accesible que resume la gráfica. */
  tag: string;
  className?: string;
};

/** Ancho real del contenedor, para dibujar en píxeles (textos y marcas sin deformar). */
function useWidth(isInitial = 240) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(isInitial);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const obs = new ResizeObserver(([e]) => setWidth(Math.max(60, Math.round(e.contentRect.width))));
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return { ref, width };
}

function domainOf(values: (number | null)[], extras: (number | null | undefined)[], domain?: [number, number]) {
  if (domain) return domain;
  const everyone = [...values, ...extras].filter((v): v is number => v != null && Number.isFinite(v));
  if (everyone.length === 0) return [0, 1] as [number, number];
  let lo = Math.min(...everyone);
  let hi = Math.max(...everyone);
  if (hi - lo < 1e-9) {
    lo -= 1;
    hi += 1;
  }
  const margin = (hi - lo) * 0.12;
  return [lo - margin, hi + margin] as [number, number];
}

/**
 * Bordes de la banda que entran en la escala: solo los que quedan cerca de los
 * datos (a menos de un rango de datos). Si no, una banda ancha (15–50 mca)
 * aplastaría una serie que varía 2 mca y no se vería su forma.
 */
function nearbyEdges(data: (number | null)[], band?: Band): number[] {
  const v = data.filter((x): x is number => x != null && Number.isFinite(x));
  if (!band || v.length === 0) return [];
  const lo = Math.min(...v);
  const hi = Math.max(...v);
  const range = Math.max(hi - lo, Math.abs(hi) * 0.05, 1e-6);
  return [band.min, band.max].filter((b): b is number => b != null && b >= lo - range && b <= hi + range);
}

/** Tramos continuos de la serie (los null cortan la línea). */
function stretches(values: (number | null)[], x: (i: number) => number, y: (v: number) => number): string[] {
  const out: string[] = [];
  let current = "";
  values.forEach((v, i) => {
    if (v == null) {
      if (current) out.push(current);
      current = "";
      return;
    }
    current += `${current ? "L" : "M"}${x(i).toFixed(2)},${y(v).toFixed(2)}`;
  });
  if (current) out.push(current);
  return out;
}

export default function Series({
  values,
  comparison,
  band,
  reference,
  outOfBand = { low: "alarm", high: "warning" },
  domain,
  height = 44,
  axes,
  tag,
  className = "",
}: SeriesProps) {
  const id = useId();
  const { ref, width: WIDTH } = useWidth();
  const left = axes ? 34 : 2;
  const der = axes ? 6 : 2;
  const up = axes ? 8 : 4;
  const down = axes ? 20 : 4;
  const data = [...values, ...(comparison ?? [])];
  const [lo, hi] = domainOf(data, [...nearbyEdges(data, band), reference?.value], domain);
  const n = Math.max(values.length, 2);
  const x = (i: number) => left + (i / (n - 1)) * (WIDTH - left - der);
  const y = (v: number) => up + (1 - (v - lo) / (hi - lo)) * (height - up - down);
  const yc = (v: number) => Math.min(height - down, Math.max(up, y(v)));

  // Tramos fuera de banda: índices consecutivos por debajo del mínimo o por encima del máximo.
  const side = (v: number | null): "low" | "high" | null =>
    v == null ? null : band?.min != null && v < band.min ? "low" : band?.max != null && v > band.max ? "high" : null;
  const outsideStretches: { side: "low" | "high"; from: number; to: number }[] = [];
  values.forEach((v, i) => {
    const l = side(v);
    const last = outsideStretches[outsideStretches.length - 1];
    if (l && last && last.side === l && last.to === i - 1) last.to = i;
    else if (l) outsideStretches.push({ side: l, from: i, to: i });
  });

  const marks = axes ? [lo + (hi - lo) * 0.1, (lo + hi) / 2, hi - (hi - lo) * 0.1] : [];
  const everyX = axes ? Math.max(1, Math.ceil(axes.labelsX.length / 6)) : 1;

  return (
    <div ref={ref} className={`w-full ${className}`}>
    <svg
      width={WIDTH}
      height={height}
      viewBox={`0 0 ${WIDTH} ${height}`}
      role="img"
      aria-label={tag}
      className="block overflow-visible"
    >
      <title>{tag}</title>
      {band && (band.min != null || band.max != null) && (
        <rect
          x={left}
          width={WIDTH - left - der}
          y={yc(band.max ?? hi)}
          height={Math.max(0, yc(band.min ?? lo) - yc(band.max ?? hi))}
          className="fill-line-strong/35"
        >
          <title>Banda normal</title>
        </rect>
      )}
      {axes &&
        marks.map((m) => (
          <g key={m}>
            <line x1={left} x2={WIDTH - der} y1={y(m)} y2={y(m)} className="stroke-line" strokeWidth={1} />
            <text x={left - 4} y={y(m)} dy="0.32em" textAnchor="end" className="fill-fg-subtle text-[12px]" style={{ fontSize: 12 }}>
              {fmtNum(m, axes.decimals ?? 0)}
            </text>
          </g>
        ))}
      {axes &&
        axes.labelsX.map((t, i) =>
          i % everyX === 0 ? (
            <text key={`${t}-${i}`} x={x(i)} y={height - 4} textAnchor="middle" className="fill-fg-subtle" style={{ fontSize: 12 }}>
              {t}
            </text>
          ) : null
        )}
      {reference && (
        <g>
          <line
            x1={left}
            x2={WIDTH - der}
            y1={yc(reference.value)}
            y2={yc(reference.value)}
            className="stroke-line-strong"
            strokeWidth={1.25}
            strokeDasharray="4 3"
           
          />
          <text x={WIDTH - der} y={yc(reference.value) - 4} textAnchor="end" className="fill-fg-muted" style={{ fontSize: 12 }}>
            {reference.label}
          </text>
        </g>
      )}
      {comparison &&
        stretches(comparison, x, y).map((d, k) => (
          <path key={`c${k}`} d={d} fill="none" className="stroke-data-alt" strokeWidth={1.5} strokeDasharray="3 2" />
        ))}
      {stretches(values, x, y).map((d, k) => (
        <path
          key={`${id}${k}`}
          d={d}
          fill="none"
          className="serie-trazo stroke-fg"
          strokeWidth={1.75}
          strokeLinejoin="round"
          strokeLinecap="round"
         
        />
      ))}
      {outsideStretches.map((t) => {
        const sev = outOfBand[t.side];
        const v0 = values[t.from] as number;
        const cx = x(t.from);
        const cy = y(v0);
        const stroke = sev === "alarm" ? "stroke-status-alarm" : "stroke-status-warning";
        const d = values
          .slice(t.from, t.to + 1)
          .map((v, k) => `${k ? "L" : "M"}${x(t.from + k).toFixed(2)},${y(v as number).toFixed(2)}`)
          .join("");
        return (
          <g key={`f${t.from}`}>
            {t.to > t.from && <path d={d} fill="none" className={stroke} strokeWidth={2} strokeLinejoin="round" />}
            {sev === "alarm" ? (
              <rect x={cx - 3} y={cy - 3} width={6} height={6} className="fill-status-alarm" />
            ) : (
              <path d={`M${cx},${cy - 4.5} L${cx + 4.5},${cy + 3} L${cx - 4.5},${cy + 3} Z`} className="fill-surface-card stroke-status-warning" strokeWidth={1.5} />
            )}
          </g>
        );
      })}
    </svg>
    </div>
  );
}
