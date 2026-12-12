// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useState } from "react";
import type { Anomalia } from "@/hooks/useAnomalias";
import type { TimelineEvent } from "@/hooks/useTimeline";
import { fmtHour, timeAgo } from "@/lib/format";
import { nombreTipoAlerta } from "@/hooks/useAlertasActivas";

const VENTANA_MS = 24 * 60 * 60 * 1000;

const TIPO_NOMBRE: Record<Anomalia["tipo"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
};

type Props = {
  anomalias: Anomalia[];
  eventos: TimelineEvent[];
};

/**
 * Cinta de las últimas 24 horas: alarmas, advertencias y eventos del sistema
 * colocados en el instante en que ocurrieron. El borde derecho es "ahora".
 */
export default function EventTape({ anomalias, eventos }: Props) {
  // "Ahora" se fija en el cliente y avanza cada minuto.
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    tick();
    const id = setInterval(tick, 60000);
    return () => clearInterval(id);
  }, []);

  const ultimoEvento = eventos[0];

  const pct = (iso: string) => {
    if (now === null) return null;
    const offset = now - new Date(iso).getTime();
    if (offset < 0 || offset > VENTANA_MS) return null;
    return 100 - (offset / VENTANA_MS) * 100;
  };

  // Marcas de hora: cada 3 h hacia atrás desde ahora
  const ticks =
    now === null
      ? []
      : Array.from({ length: 9 }, (_, i) => {
          const t = now - (8 - i) * 3 * 60 * 60 * 1000;
          return i === 8 ? "Ahora" : fmtHour(new Date(t).toISOString());
        });

  return (
    <section aria-label="Últimas 24 horas" className="shrink-0 border-t border-line bg-surface-card px-5 pt-2.5 pb-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="text-[15px] font-bold">Últimas 24 horas</h2>
        <p className="text-[13px] text-fg-subtle">
          {ultimoEvento
            ? `Último evento del sistema: ${ultimoEvento.mensaje} · ${timeAgo(ultimoEvento.timestamp, now ?? undefined)}`
            : "Sin eventos del sistema registrados"}
        </p>
      </div>

      <div className="relative mt-2 h-11 bg-surface-base">
        {/* Eventos del sistema: marca neutra */}
        {eventos.map((e) => {
          const left = pct(e.timestamp);
          if (left === null) return null;
          return (
            <span
              key={e.id}
              title={`${fmtHour(e.timestamp)} · ${e.mensaje}`}
              className="absolute top-[17px] h-2.5 w-2.5 -translate-x-1/2 rounded-full border border-fg-muted"
              style={{ left: `${left}%` }}
            />
          );
        })}
        {/* Alarmas: forma y color por severidad */}
        {anomalias.map((a) => {
          const left = pct(a.creada_en);
          if (left === null) return null;
          const title = `${fmtHour(a.creada_en)} · ${TIPO_NOMBRE[a.tipo] ?? nombreTipoAlerta(a.tipo)} · ${a.nodo_id}`;
          if (a.severidad === "critical") {
            return (
              <span
                key={a.id}
                title={title}
                className="absolute top-[15px] h-3.5 w-3.5 -translate-x-1/2 bg-status-alarm"
                style={{ left: `${left}%` }}
              />
            );
          }
          if (a.severidad === "warning") {
            return (
              <span
                key={a.id}
                title={title}
                className="absolute top-[13px] -translate-x-1/2 text-sm leading-none text-status-warning"
                style={{ left: `${left}%` }}
              >
                ▲
              </span>
            );
          }
          return (
            <span
              key={a.id}
              title={title}
              className="absolute top-[17px] h-2.5 w-2.5 -translate-x-1/2 border border-fg-muted"
              style={{ left: `${left}%` }}
            />
          );
        })}
        <div className="absolute inset-y-0 right-0 w-0.5 bg-fg" aria-hidden />
      </div>

      <div className="metric-value mt-1.5 flex justify-between text-[13px] text-fg-subtle" aria-hidden>
        {ticks.length > 0 ? ticks.map((t, i) => <span key={i} className={i === 8 ? "font-semibold text-fg" : ""}>{t}</span>) : <span>&nbsp;</span>}
      </div>

      {/* Equivalente textual para lectores de pantalla */}
      <ul className="sr-only">
        {anomalias.map((a) => (
          <li key={a.id}>{`${fmtHour(a.creada_en)}: ${TIPO_NOMBRE[a.tipo] ?? nombreTipoAlerta(a.tipo)} en ${a.nodo_id}`}</li>
        ))}
        {eventos.map((e) => (
          <li key={e.id}>{`${fmtHour(e.timestamp)}: ${e.mensaje}`}</li>
        ))}
      </ul>
    </section>
  );
}
