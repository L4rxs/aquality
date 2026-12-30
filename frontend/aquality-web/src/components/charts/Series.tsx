// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React, { useEffect, useId, useRef, useState } from "react";
import { fmtNum } from "@/lib/format";

/**
 * Series charts of the visual language (F24b, DESIGN.md "Visualización de datos").
 *
 * - Main series in `fg`, second series in `data-alt`, normal band and references in `line-strong`.
 *   Only the points outside the band take colour, with their shape: ■ below the minimum (alarm) and
 *   ▲ above the maximum (warning), unless `outOfBand` says otherwise.
 * - A gap (null) cuts the line: data that does not exist is never interpolated.
 * - SVG with token classes: it follows the theme and does not depend on the canvas.
 */

export type Band = { min: number | null; max: number | null };

type Severity = "alarm" | "warning";

export type SeriesProps = {
  values: (number | null)[];
  /** Second neutral series (comparison), optional. */
  comparison?: (number | null)[];
  band?: Band;
  /** Reference line (e.g. a technical threshold), with its label. */
  reference?: { value: number; label: string };
  /** Severity below the minimum and above the maximum of the band. */
  outOfBand?: { low: Severity; high: Severity };
  /** Fixed vertical scale; otherwise it adjusts to the data and the band. */
  domain?: [number, number];
  height?: number;
  /** With axes: labels of the x axis ticks (same length as `values`) and unit of the y axis. */
  axes?: { labelsX: string[]; unit: string; decimals?: number };
  /** Accessible text that summarises the chart. */
  tag: string;
  className?: string;
};

/** Real width of the container, to draw in pixels (texts and marks without distortion). */
function useWidth(initial = 240) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(initial);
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
 * Edges of the band that enter the scale: only those close to the data (within one data range).
 * Otherwise a wide band (15–50 mca) would flatten a series that varies by 2 mca and its shape would
 * not be seen.
 */
function nearbyEdges(data: (number | null)[], band?: Band): number[] {
  const v = data.filter((x): x is number => x != null && Number.isFinite(x));
  if (!band || v.length === 0) return [];
  const lo = Math.min(...v);
  const hi = Math.max(...v);
  const range = Math.max(hi - lo, Math.abs(hi) * 0.05, 1e-6);
  return [band.min, band.max].filter((b): b is number => b != null && b >= lo - range && b <= hi + range);
}

/** Continuous stretches of the series (nulls cut the line). */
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

  // Stretches outside the band: consecutive indices below the minimum or above the maximum.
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
