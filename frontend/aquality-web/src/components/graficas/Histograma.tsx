// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import { fmtInt, fmtNum } from "@/lib/format";

type Props = {
  valores: number[];
  /** Ancho de cada intervalo, en la unidad de los valores. */
  paso: number;
  /** Banda normal; las barras fuera de ella toman el color de su severidad. */
  banda: { min: number | null; max: number | null };
  fueraDeBanda?: { bajo: "alarm" | "warning"; alto: "alarm" | "warning" };
  unidad: string;
  decimales?: number;
  etiqueta: string;
};

/**
 * Distribución de un valor por nudo (F24b): cuántos nudos caen en cada
 * intervalo. Escala con redes de miles de nudos (no dibuja una barra por nudo).
 * Barras neutras dentro de la banda normal; fuera de ella, alarma rellena o
 * advertencia en contorno, como el resto de la interfaz.
 */
export default function Histograma({
  valores,
  paso,
  banda,
  fueraDeBanda = { bajo: "alarm", alto: "warning" },
  unidad,
  decimales = 1,
  etiqueta,
}: Props) {
  if (valores.length === 0) return <p className="py-3 text-fg-muted">Sin datos.</p>;
  const lo = Math.floor(Math.min(...valores, banda.min ?? Infinity) / paso) * paso;
  const hiDato = Math.max(...valores);
  const n = Math.min(40, Math.max(1, Math.floor((hiDato - lo) / paso) + 1));
  const cuentas = new Array<number>(n).fill(0);
  for (const v of valores) cuentas[Math.min(n - 1, Math.max(0, Math.floor((v - lo) / paso)))] += 1;
  const maximo = Math.max(...cuentas);

  return (
    <figure aria-label={etiqueta} className="m-0">
      <div className="flex h-32 items-end gap-[2px] border-b border-line-strong" role="img" aria-label={etiqueta}>
        {cuentas.map((c, i) => {
          const desde = lo + i * paso;
          const hasta = desde + paso;
          const bajo = banda.min != null && hasta <= banda.min;
          const alto = banda.max != null && desde >= banda.max;
          const sev = bajo ? fueraDeBanda.bajo : alto ? fueraDeBanda.alto : null;
          const clase =
            sev === "alarm"
              ? "bg-status-alarm"
              : sev === "warning"
                ? "border border-status-warning bg-transparent"
                : "bg-fg/75";
          return (
            <div
              key={i}
              className="flex h-full min-w-0 flex-1 flex-col justify-end"
              title={`${fmtNum(desde, decimales)}–${fmtNum(hasta, decimales)} ${unidad}: ${fmtInt(c)} nudos`}
            >
              {c > 0 && (
                <div className={`w-full rounded-t-[2px] ${clase}`} style={{ height: `${Math.max(4, (c / maximo) * 100)}%` }} />
              )}
            </div>
          );
        })}
      </div>
      {(banda.min != null || banda.max != null) && (
        <div className="relative mt-1 h-1.5 w-full" aria-hidden>
          <div
            className="absolute inset-y-0 rounded-sm bg-line-strong"
            style={{
              left: `${Math.max(0, (((banda.min ?? lo) - lo) / (n * paso)) * 100)}%`,
              right: `${Math.max(0, 100 - (((banda.max ?? lo + n * paso) - lo) / (n * paso)) * 100)}%`,
            }}
          />
        </div>
      )}
      <figcaption className="mt-1 flex justify-between text-[12px] text-fg-subtle">
        <span>
          {fmtNum(lo, decimales)} {unidad}
        </span>
        <span>nudos por intervalo de {fmtNum(paso, decimales)} {unidad} · barra gris: banda normal</span>
        <span>
          {fmtNum(lo + n * paso, decimales)} {unidad}
        </span>
      </figcaption>
    </figure>
  );
}
