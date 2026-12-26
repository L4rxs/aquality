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

export type Banda = { min: number | null; max: number | null };

type Severidad = "alarm" | "warning";

export type SerieProps = {
  valores: (number | null)[];
  /** Segunda serie neutra (comparación), opcional. */
  comparacion?: (number | null)[];
  banda?: Banda;
  /** Línea de referencia (p. ej. el límite SSPD), con su rótulo. */
  referencia?: { valor: number; rotulo: string };
  /** Severidad por debajo del mínimo y por encima del máximo de la banda. */
  fueraDeBanda?: { bajo: Severidad; alto: Severidad };
  /** Escala vertical fija; si no, se ajusta a los datos y a la banda. */
  dominio?: [number, number];
  alto?: number;
  /** Con ejes: rótulos de las marcas del eje x (mismo largo que `valores`) y unidad del eje y. */
  ejes?: { etiquetasX: string[]; unidad: string; decimales?: number };
  /** Texto accesible que resume la gráfica. */
  etiqueta: string;
  className?: string;
};

/** Ancho real del contenedor, para dibujar en píxeles (textos y marcas sin deformar). */
function useAncho(inicial = 240) {
  const ref = useRef<HTMLDivElement>(null);
  const [ancho, setAncho] = useState(inicial);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const obs = new ResizeObserver(([e]) => setAncho(Math.max(60, Math.round(e.contentRect.width))));
    obs.observe(el);
    return () => obs.disconnect();
  }, []);
  return { ref, ancho };
}

function dominioDe(valores: (number | null)[], extras: (number | null | undefined)[], dominio?: [number, number]) {
  if (dominio) return dominio;
  const todos = [...valores, ...extras].filter((v): v is number => v != null && Number.isFinite(v));
  if (todos.length === 0) return [0, 1] as [number, number];
  let lo = Math.min(...todos);
  let hi = Math.max(...todos);
  if (hi - lo < 1e-9) {
    lo -= 1;
    hi += 1;
  }
  const margen = (hi - lo) * 0.12;
  return [lo - margen, hi + margen] as [number, number];
}

/**
 * Bordes de la banda que entran en la escala: solo los que quedan cerca de los
 * datos (a menos de un rango de datos). Si no, una banda ancha (15–50 mca)
 * aplastaría una serie que varía 2 mca y no se vería su forma.
 */
function bordesCercanos(datos: (number | null)[], banda?: Banda): number[] {
  const v = datos.filter((x): x is number => x != null && Number.isFinite(x));
  if (!banda || v.length === 0) return [];
  const lo = Math.min(...v);
  const hi = Math.max(...v);
  const rango = Math.max(hi - lo, Math.abs(hi) * 0.05, 1e-6);
  return [banda.min, banda.max].filter((b): b is number => b != null && b >= lo - rango && b <= hi + rango);
}

/** Tramos continuos de la serie (los null cortan la línea). */
function tramos(valores: (number | null)[], x: (i: number) => number, y: (v: number) => number): string[] {
  const out: string[] = [];
  let actual = "";
  valores.forEach((v, i) => {
    if (v == null) {
      if (actual) out.push(actual);
      actual = "";
      return;
    }
    actual += `${actual ? "L" : "M"}${x(i).toFixed(2)},${y(v).toFixed(2)}`;
  });
  if (actual) out.push(actual);
  return out;
}

export default function Serie({
  valores,
  comparacion,
  banda,
  referencia,
  fueraDeBanda = { bajo: "alarm", alto: "warning" },
  dominio,
  alto = 44,
  ejes,
  etiqueta,
  className = "",
}: SerieProps) {
  const id = useId();
  const { ref, ancho: ANCHO } = useAncho();
  const izq = ejes ? 34 : 2;
  const der = ejes ? 6 : 2;
  const arriba = ejes ? 8 : 4;
  const abajo = ejes ? 20 : 4;
  const datos = [...valores, ...(comparacion ?? [])];
  const [lo, hi] = dominioDe(datos, [...bordesCercanos(datos, banda), referencia?.valor], dominio);
  const n = Math.max(valores.length, 2);
  const x = (i: number) => izq + (i / (n - 1)) * (ANCHO - izq - der);
  const y = (v: number) => arriba + (1 - (v - lo) / (hi - lo)) * (alto - arriba - abajo);
  const yc = (v: number) => Math.min(alto - abajo, Math.max(arriba, y(v)));

  // Tramos fuera de banda: índices consecutivos por debajo del mínimo o por encima del máximo.
  const lado = (v: number | null): "bajo" | "alto" | null =>
    v == null ? null : banda?.min != null && v < banda.min ? "bajo" : banda?.max != null && v > banda.max ? "alto" : null;
  const tramosFuera: { lado: "bajo" | "alto"; desde: number; hasta: number }[] = [];
  valores.forEach((v, i) => {
    const l = lado(v);
    const ultimo = tramosFuera[tramosFuera.length - 1];
    if (l && ultimo && ultimo.lado === l && ultimo.hasta === i - 1) ultimo.hasta = i;
    else if (l) tramosFuera.push({ lado: l, desde: i, hasta: i });
  });

  const marcas = ejes ? [lo + (hi - lo) * 0.1, (lo + hi) / 2, hi - (hi - lo) * 0.1] : [];
  const cadaX = ejes ? Math.max(1, Math.ceil(ejes.etiquetasX.length / 6)) : 1;

  return (
    <div ref={ref} className={`w-full ${className}`}>
    <svg
      width={ANCHO}
      height={alto}
      viewBox={`0 0 ${ANCHO} ${alto}`}
      role="img"
      aria-label={etiqueta}
      className="block overflow-visible"
    >
      <title>{etiqueta}</title>
      {banda && (banda.min != null || banda.max != null) && (
        <rect
          x={izq}
          width={ANCHO - izq - der}
          y={yc(banda.max ?? hi)}
          height={Math.max(0, yc(banda.min ?? lo) - yc(banda.max ?? hi))}
          className="fill-line-strong/35"
        >
          <title>Banda normal</title>
        </rect>
      )}
      {ejes &&
        marcas.map((m) => (
          <g key={m}>
            <line x1={izq} x2={ANCHO - der} y1={y(m)} y2={y(m)} className="stroke-line" strokeWidth={1} />
            <text x={izq - 4} y={y(m)} dy="0.32em" textAnchor="end" className="fill-fg-subtle text-[12px]" style={{ fontSize: 12 }}>
              {fmtNum(m, ejes.decimales ?? 0)}
            </text>
          </g>
        ))}
      {ejes &&
        ejes.etiquetasX.map((t, i) =>
          i % cadaX === 0 ? (
            <text key={`${t}-${i}`} x={x(i)} y={alto - 4} textAnchor="middle" className="fill-fg-subtle" style={{ fontSize: 12 }}>
              {t}
            </text>
          ) : null
        )}
      {referencia && (
        <g>
          <line
            x1={izq}
            x2={ANCHO - der}
            y1={yc(referencia.valor)}
            y2={yc(referencia.valor)}
            className="stroke-line-strong"
            strokeWidth={1.25}
            strokeDasharray="4 3"
           
          />
          <text x={ANCHO - der} y={yc(referencia.valor) - 4} textAnchor="end" className="fill-fg-muted" style={{ fontSize: 12 }}>
            {referencia.rotulo}
          </text>
        </g>
      )}
      {comparacion &&
        tramos(comparacion, x, y).map((d, k) => (
          <path key={`c${k}`} d={d} fill="none" className="stroke-data-alt" strokeWidth={1.5} strokeDasharray="3 2" />
        ))}
      {tramos(valores, x, y).map((d, k) => (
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
      {tramosFuera.map((t) => {
        const sev = fueraDeBanda[t.lado];
        const v0 = valores[t.desde] as number;
        const cx = x(t.desde);
        const cy = y(v0);
        const trazo = sev === "alarm" ? "stroke-status-alarm" : "stroke-status-warning";
        const d = valores
          .slice(t.desde, t.hasta + 1)
          .map((v, k) => `${k ? "L" : "M"}${x(t.desde + k).toFixed(2)},${y(v as number).toFixed(2)}`)
          .join("");
        return (
          <g key={`f${t.desde}`}>
            {t.hasta > t.desde && <path d={d} fill="none" className={trazo} strokeWidth={2} strokeLinejoin="round" />}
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
