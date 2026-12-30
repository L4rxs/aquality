// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useEffect, useState } from "react";
import type { Anomaly } from "@/hooks/useAnomalies";
import type { TimelineEvent } from "@/hooks/useTimeline";
import { fmtHour, timeAgo } from "@/lib/format";
import { alertTypeName } from "@/hooks/useActiveAlerts";

const WINDOW_MS = 24 * 60 * 60 * 1000;

const TYPE_BY_NAME: Record<Anomaly["type"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
  caudal_nocturno_alto: "Caudal nocturno alto",
  residuo_persistente: "Posible fuga por diferencia con el modelo",
};

type Props = {
  anomalies: Anomaly[];
  events: TimelineEvent[];
};

/**
 * Tape of the last 24 hours: alarms, warnings and system events placed at the instant they
 * happened. The right edge is "now".
 */
export default function EventTape({ anomalies, events }: Props) {
  // "Now" is set in the client and moves forward every minute.
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    tick();
    const id = setInterval(tick, 60000);
    return () => clearInterval(id);
  }, []);

  const lastEvent = events[0];

  const pct = (iso: string) => {
    if (now === null) return null;
    const offset = now - new Date(iso).getTime();
    if (offset < 0 || offset > WINDOW_MS) return null;
    return 100 - (offset / WINDOW_MS) * 100;
  };

  // Hour marks: every 3 h backwards from now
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
          {lastEvent
            ? `Último evento del sistema: ${lastEvent.message} · ${timeAgo(lastEvent.timestamp, now ?? undefined)}`
            : "Sin eventos del sistema registrados"}
        </p>
      </div>

      <div className="relative mt-2 h-11 bg-surface-base">
        {/* System events: neutral mark */}
        {events.map((e) => {
          const left = pct(e.timestamp);
          if (left === null) return null;
          return (
            <span
              key={e.id}
              title={`${fmtHour(e.timestamp)} · ${e.message}`}
              className="absolute top-[17px] h-2.5 w-2.5 -translate-x-1/2 rounded-full border border-fg-muted"
              style={{ left: `${left}%` }}
            />
          );
        })}
        {/* Alarms: shape and colour by severity */}
        {anomalies.map((a) => {
          const left = pct(a.created_at);
          if (left === null) return null;
          const title = `${fmtHour(a.created_at)} · ${TYPE_BY_NAME[a.type] ?? alertTypeName(a.type)} · ${a.node_id}`;
          if (a.severity === "critical") {
            return (
              <span
                key={a.id}
                title={title}
                className="absolute top-[15px] h-3.5 w-3.5 -translate-x-1/2 bg-status-alarm"
                style={{ left: `${left}%` }}
              />
            );
          }
          if (a.severity === "warning") {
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

      {/* Textual equivalent for screen readers */}
      <ul className="sr-only">
        {anomalies.map((a) => (
          <li key={a.id}>{`${fmtHour(a.created_at)}: ${TYPE_BY_NAME[a.type] ?? alertTypeName(a.type)} en ${a.node_id}`}</li>
        ))}
        {events.map((e) => (
          <li key={e.id}>{`${fmtHour(e.timestamp)}: ${e.message}`}</li>
        ))}
      </ul>
    </section>
  );
}
