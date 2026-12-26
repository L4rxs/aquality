// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";

type Props = {
  label: string;
  /** Value already formatted for display. */
  display: string;
  unit?: string;
  /** null = no data: the pointer is not drawn and the band is not evaluated. */
  value: number | null;
  /** Ends of the scale. */
  min: number;
  max: number;
  /** Normal band within the scale; `null` if the network does not have that limit configured. */
  bandFrom: number | null;
  bandTo: number | null;
  /** Range observed in the network (drawn as a bracket), optional. */
  observed?: { from: number; to: number };
  /** Severity the indicator takes if the value leaves the normal band. */
  outOfBand?: "alarm" | "warning";
  /** Short text when it is outside the band, e.g. "alto". */
  outLabel?: string;
  caption: string;
};

const clampPct = (v: number, min: number, max: number) =>
  Math.min(100, Math.max(0, ((v - min) / (max - min)) * 100));

/**
 * Analogue indicator: a scale with the normal band marked and a pointer. The pointer and the figure
 * only take colour when the value leaves the band.
 */
export default function RangeIndicator({
  label, display, unit, value, min, max, bandFrom, bandTo, observed, outOfBand = "alarm", outLabel, caption,
}: Props) {
  const isOut = value != null && ((bandFrom != null && value < bandFrom) || (bandTo != null && value > bandTo));
  const tone = isOut ? (outOfBand === "alarm" ? "text-status-alarm" : "text-status-warning") : "text-fg";
  const pointer = isOut ? (outOfBand === "alarm" ? "bg-status-alarm" : "bg-status-warning") : "bg-fg";
  const mark = outOfBand === "alarm" ? "■" : "▲";

  return (
    <div className="border-b border-surface-raised py-2.5 last:border-b-0 last:pb-0">
      <div className="flex items-baseline justify-between gap-2.5">
        <span>{label}</span>
        <span className="whitespace-nowrap">
          <span className={`metric-value text-[26px] font-bold ${tone}`}>{display}</span>
          {unit && <span className="ml-1 text-fg-muted">{unit}</span>}
          {isOut && outLabel && (
            <span className={`ml-2 font-bold ${tone}`}>
              <span aria-hidden>{mark} </span>
              {outLabel}
            </span>
          )}
        </span>
      </div>
      <div
        className="relative mt-1.5 h-3.5 bg-surface-raised"
        role="img"
        aria-label={`${label}: ${display}${unit ? ` ${unit}` : ""}. ${caption}${isOut ? ". Fuera de la banda normal" : ""}`}
      >
        {(bandFrom != null || bandTo != null) && (
          <div
            className="absolute inset-y-0 bg-line-strong"
            style={{
              left: `${clampPct(bandFrom ?? min, min, max)}%`,
              width: `${clampPct(bandTo ?? max, min, max) - clampPct(bandFrom ?? min, min, max)}%`,
            }}
          />
        )}
        {observed && (
          <div
            className="absolute top-[3px] h-2 border border-fg-muted"
            style={{
              left: `${clampPct(observed.from, min, max)}%`,
              width: `${clampPct(observed.to, min, max) - clampPct(observed.from, min, max)}%`,
            }}
          />
        )}
        {value != null && (
          <div
            data-testid="puntero"
            className={`absolute -inset-y-[5px] w-1 -translate-x-1/2 ${pointer}`}
            style={{ left: `${clampPct(value, min, max)}%` }}
          />
        )}
      </div>
      <div className="metric-value mt-1.5 flex justify-between text-[13px] text-fg-subtle">
        <span>{min}</span>
        <span className="text-fg-muted">{caption}</span>
        <span>{max}</span>
      </div>
    </div>
  );
}
