// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import type { Anomaly } from "@/hooks/useAnomalies";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { fmtHour, timeAgo } from "@/lib/format";
import { alertTypeName } from "@/hooks/useActiveAlerts";

const TYPE_BY_NAME: Record<Anomaly["type"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
  caudal_nocturno_alto: "Caudal nocturno alto",
  residuo_persistente: "Posible fuga por diferencia con el modelo",
};

// Operating priority: 1 critical, 2 warning, 3 informative.
const PRIORITY: Record<Anomaly["severity"], number> = { critical: 1, warning: 2, info: 3 };

type Filter = "pendientes" | "reconocidas" | "todas";

type Props = {
  anomalies: Anomaly[];
  networkId: number;
};

/** Priority box: filled for an alarm, outlined for a warning, neutral for informative. */
function PriorityBadge({ severity, blinking }: { severity: Anomaly["severity"]; blinking: boolean }) {
  const base = "grid h-11 w-11 shrink-0 place-items-center text-xl font-bold tabular-nums";
  const tone =
    severity === "critical"
      ? "bg-status-alarm text-surface-base"
      : severity === "warning"
        ? "border-2 border-status-warning text-status-warning"
        : "border border-line-strong text-fg-muted";
  return (
    <div className={`${base} ${tone} ${blinking ? "alarm-unack" : ""}`} aria-hidden>
      {PRIORITY[severity]}
    </div>
  );
}

/**
 * Alarm queue of the shift, sorted by priority and age. Each row says what is happening, where and
 * since when, and offers to acknowledge or go to the asset.
 */
export default function AlarmQueue({ anomalies, networkId }: Props) {
  const router = useRouter();
  const acks = useAlarmAckStore((s) => s.acks);
  const acknowledge = useAlarmAckStore((s) => s.acknowledge);
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const [filter, setFilter] = useState<Filter>("pendientes");

  const sorted = useMemo(
    () =>
      [...anomalies].sort(
        (a, b) =>
          PRIORITY[a.severity] - PRIORITY[b.severity] ||
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      ),
    [anomalies]
  );

  const pending = sorted.filter((a) => !acks[a.id]);
  const alarmCount = useUIStore((s) => s.activeAlarmCount);
  const otherCurrent = Math.max(0, alarmCount - pending.length);
  const acknowledged = sorted.filter((a) => acks[a.id]);
  const visible = filter === "pendientes" ? pending : filter === "reconocidas" ? acknowledged : sorted;

  const goToActive = (a: Anomaly) => {
    setNetworkId(networkId);
    if (a.lon != null && a.lat != null) {
      setMapFocusTarget({ center: [a.lon, a.lat], zoom: 16 });
    }
    router.push("/map");
  };

  const tabs: Array<{ id: Filter; label: string; count?: number }> = [
    { id: "pendientes", label: "Sin reconocer", count: pending.length },
    { id: "reconocidas", label: "Reconocidas", count: acknowledged.length },
    { id: "todas", label: "Todas" },
  ];

  return (
    <section aria-label="Cola de alarmas" className="flex min-w-0 flex-col rounded-lg bg-surface-card">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <h1 className="text-lg font-bold">Cola de alarmas</h1>
        <div role="group" aria-label="Filtrar alarmas" className="flex gap-1.5 text-sm">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              aria-pressed={filter === t.id}
              onClick={() => setFilter(t.id)}
              className={`h-9 rounded-md px-3 transition-colors ${
                filter === t.id ? "bg-line font-semibold text-fg" : "text-fg-muted hover:text-fg"
              }`}
            >
              {t.label}
              {t.count !== undefined && <span className="ml-1.5 tabular-nums">{t.count}</span>}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <div className="px-4 py-10 text-fg-muted">
          {filter === "pendientes" ? (
            <>
              <p className="font-semibold text-fg">No hay alarmas sin reconocer en esta cola.</p>
              {/* F27b: the counter of the bar also adds the acknowledged ones and the pressure
                  alerts of the simulation */}
              {otherCurrent > 0 ? (
                <p className="mt-1" data-testid="alarmas-fuera-de-cola">
                  El contador de la barra suma {otherCurrent} {otherCurrent === 1 ? "alarma vigente" : "alarmas vigentes"} que no
                  {otherCurrent === 1 ? " está pendiente" : " están pendientes"} aquí (ya reconocidas o alertas de presión de la última
                  simulación): véalas en el mapa.
                </p>
              ) : (
                <p className="mt-1">Las nuevas aparecerán aquí, ordenadas por prioridad.</p>
              )}
            </>
          ) : filter === "reconocidas" ? (
            <p>Aún no se ha reconocido ninguna alarma en este puesto.</p>
          ) : (
            <>
              <p className="font-semibold text-fg">La red no tiene alarmas activas.</p>
              <p className="mt-1">Cuando el detector de anomalías encuentre algo, aparecerá aquí.</p>
            </>
          )}
        </div>
      ) : (
        <ul className="flex-1 overflow-y-auto">
          {visible.map((a) => {
            const ackAt = acks[a.id];
            const tone =
              a.severity === "critical"
                ? "text-status-alarm"
                : a.severity === "warning"
                  ? "text-status-warning"
                  : "text-fg-muted";
            return (
              <li
                key={a.id}
                className={`grid grid-cols-[44px_minmax(0,1fr)] gap-x-3.5 border-b border-surface-raised px-4 py-3 last:border-b-0 ${
                  ackAt ? "text-fg-muted" : ""
                }`}
              >
                <PriorityBadge severity={a.severity} blinking={!ackAt && a.severity !== "info"} />
                {/* The text and the actions share a column: if they do not fit in one line, the
                    actions go down aligned with the text, not under the priority box. */}
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-2.5">
                  <div className="min-w-0 flex-1 basis-72">
                    <div className="flex flex-wrap items-baseline gap-x-2.5">
                      <h2 className={`text-[17px] text-fg ${ackAt ? "font-semibold" : "font-bold"}`}>
                        {TYPE_BY_NAME[a.type] ?? alertTypeName(a.type)}
                      </h2>
                      <span className="font-mono text-[13px] text-fg-muted">{a.node_id}</span>
                      <span className="text-[13px] text-fg-subtle">{timeAgo(a.created_at)}</span>
                    </div>
                    <p className={`mt-0.5 ${ackAt ? "" : tone}`}>{a.description}</p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    {ackAt ? (
                      <span className="text-sm">Reconocida {fmtHour(ackAt)}</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => acknowledge(a.id)}
                        className="h-11 rounded-md bg-fg px-3.5 font-bold text-surface-base transition-colors hover:bg-fg/90"
                      >
                        Reconocer
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => goToActive(a)}
                      className="h-11 rounded-md border border-line-strong px-3.5 font-semibold text-fg transition-colors hover:border-fg-subtle"
                    >
                      Ir al activo
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
