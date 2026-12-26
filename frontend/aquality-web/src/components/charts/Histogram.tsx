// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { fmtInt, fmtNum } from "@/lib/format";

type Props = {
  values: number[];
  /** Ancho de cada intervalo, en la unidad de los valores. */
  step: number;
  /** Banda normal; las barras fuera de ella toman el color de su severidad. */
  band: { min: number | null; max: number | null };
  outOfBand?: { low: "alarm" | "warning"; high: "alarm" | "warning" };
  unit: string;
  decimals?: number;
  tag: string;
};

/**
 * Distribución de un valor por nudo (F24b): cuántos nudos caen en cada
 * intervalo. Escala con redes de miles de nudos (no dibuja una barra por nudo).
 * Barras neutras dentro de la banda normal; fuera de ella, alarma rellena o
 * advertencia en contorno, como el resto de la interfaz.
 */
export default function Histogram({
  values,
  step,
  band,
  outOfBand = { low: "alarm", high: "warning" },
  unit,
  decimals = 1,
  tag,
}: Props) {
  if (values.length === 0) return <p className="py-3 text-fg-muted">Sin datos.</p>;
  const lo = Math.floor(Math.min(...values, band.min ?? Infinity) / step) * step;
  const hiValue = Math.max(...values);
  const n = Math.min(40, Math.max(1, Math.floor((hiValue - lo) / step) + 1));
  const accounts = new Array<number>(n).fill(0);
  for (const v of values) accounts[Math.min(n - 1, Math.max(0, Math.floor((v - lo) / step)))] += 1;
  const maximum = Math.max(...accounts);

  return (
    <figure aria-label={tag} className="m-0">
      <div className="flex h-32 items-end gap-[2px] border-b border-line-strong" role="img" aria-label={tag}>
        {accounts.map((c, i) => {
          const from = lo + i * step;
          const to = from + step;
          const isLow = band.min != null && to <= band.min;
          const isHigh = band.max != null && from >= band.max;
          const sev = isLow ? outOfBand.low : isHigh ? outOfBand.high : null;
          const barClass =
            sev === "alarm"
              ? "bg-status-alarm"
              : sev === "warning"
                ? "border border-status-warning bg-transparent"
                : "bg-fg/75";
          return (
            <div
              key={i}
              className="flex h-full min-w-0 flex-1 flex-col justify-end"
              title={`${fmtNum(from, decimals)}–${fmtNum(to, decimals)} ${unit}: ${fmtInt(c)} nudos`}
            >
              {c > 0 && (
                <div className={`w-full rounded-t-[2px] ${barClass}`} style={{ height: `${Math.max(4, (c / maximum) * 100)}%` }} />
              )}
            </div>
          );
        })}
      </div>
      {(band.min != null || band.max != null) && (
        <div className="relative mt-1 h-1.5 w-full" aria-hidden>
          <div
            className="absolute inset-y-0 rounded-sm bg-line-strong"
            style={{
              left: `${Math.max(0, (((band.min ?? lo) - lo) / (n * step)) * 100)}%`,
              right: `${Math.max(0, 100 - (((band.max ?? lo + n * step) - lo) / (n * step)) * 100)}%`,
            }}
          />
        </div>
      )}
      <figcaption className="mt-1 flex justify-between text-[12px] text-fg-subtle">
        <span>
          {fmtNum(lo, decimals)} {unit}
        </span>
        <span>nudos por intervalo de {fmtNum(step, decimals)} {unit} · barra gris: banda normal</span>
        <span>
          {fmtNum(lo + n * step, decimals)} {unit}
        </span>
      </figcaption>
    </figure>
  );
}
