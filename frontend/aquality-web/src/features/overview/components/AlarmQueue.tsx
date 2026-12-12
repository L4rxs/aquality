// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import type { Anomalia } from "@/hooks/useAnomalias";
import { useAlarmAckStore } from "@/store/alarmAckStore";
import { useUIStore } from "@/store/uiStore";
import { useMapStore } from "@/store/mapStore";
import { fmtHour, timeAgo } from "@/lib/format";
import { nombreTipoAlerta } from "@/hooks/useAlertasActivas";

const TIPO_NOMBRE: Record<Anomalia["tipo"], string> = {
  presion_baja: "Presión baja",
  rotura_probable: "Rotura probable",
  demanda_anomala: "Demanda anómala",
  patron_atipico: "Patrón atípico",
};

// Prioridad operativa: 1 crítica, 2 advertencia, 3 informativa.
const PRIORIDAD: Record<Anomalia["severidad"], number> = { critical: 1, warning: 2, info: 3 };

type Filtro = "pendientes" | "reconocidas" | "todas";

type Props = {
  anomalias: Anomalia[];
  networkId: number;
};

/** Cuadro de prioridad: relleno para alarma, contorno para advertencia, neutro para informativa. */
function PriorityBadge({ severidad, blinking }: { severidad: Anomalia["severidad"]; blinking: boolean }) {
  const base = "grid h-11 w-11 shrink-0 place-items-center text-xl font-bold tabular-nums";
  const tone =
    severidad === "critical"
      ? "bg-status-alarm text-surface-base"
      : severidad === "warning"
        ? "border-2 border-status-warning text-status-warning"
        : "border border-line-strong text-fg-muted";
  return (
    <div className={`${base} ${tone} ${blinking ? "alarm-unack" : ""}`} aria-hidden>
      {PRIORIDAD[severidad]}
    </div>
  );
}

/**
 * Cola de alarmas del turno, ordenada por prioridad y antigüedad.
 * Cada fila dice qué pasa, dónde y desde cuándo, y ofrece reconocer o ir al activo.
 */
export default function AlarmQueue({ anomalias, networkId }: Props) {
  const router = useRouter();
  const acks = useAlarmAckStore((s) => s.acks);
  const acknowledge = useAlarmAckStore((s) => s.acknowledge);
  const setMapFocusTarget = useUIStore((s) => s.setMapFocusTarget);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const [filtro, setFiltro] = useState<Filtro>("pendientes");

  const ordenadas = useMemo(
    () =>
      [...anomalias].sort(
        (a, b) =>
          PRIORIDAD[a.severidad] - PRIORIDAD[b.severidad] ||
          new Date(b.creada_en).getTime() - new Date(a.creada_en).getTime()
      ),
    [anomalias]
  );

  const pendientes = ordenadas.filter((a) => !acks[a.id]);
  const alarmCount = useUIStore((s) => s.activeAlarmCount);
  const otrasVigentes = Math.max(0, alarmCount - pendientes.length);
  const reconocidas = ordenadas.filter((a) => acks[a.id]);
  const visibles = filtro === "pendientes" ? pendientes : filtro === "reconocidas" ? reconocidas : ordenadas;

  const irAlActivo = (a: Anomalia) => {
    setNetworkId(networkId);
    if (a.lon != null && a.lat != null) {
      setMapFocusTarget({ center: [a.lon, a.lat], zoom: 16 });
    }
    router.push("/mapa");
  };

  const tabs: Array<{ id: Filtro; label: string; count?: number }> = [
    { id: "pendientes", label: "Sin reconocer", count: pendientes.length },
    { id: "reconocidas", label: "Reconocidas", count: reconocidas.length },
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
              aria-pressed={filtro === t.id}
              onClick={() => setFiltro(t.id)}
              className={`h-9 rounded-md px-3 transition-colors ${
                filtro === t.id ? "bg-line font-semibold text-fg" : "text-fg-muted hover:text-fg"
              }`}
            >
              {t.label}
              {t.count !== undefined && <span className="ml-1.5 tabular-nums">{t.count}</span>}
            </button>
          ))}
        </div>
      </div>

      {visibles.length === 0 ? (
        <div className="px-4 py-10 text-fg-muted">
          {filtro === "pendientes" ? (
            <>
              <p className="font-semibold text-fg">No hay alarmas sin reconocer en esta cola.</p>
              {/* F27b: el contador de la barra también suma las reconocidas y las alertas de presión de la simulación */}
              {otrasVigentes > 0 ? (
                <p className="mt-1" data-testid="alarmas-fuera-de-cola">
                  El contador de la barra suma {otrasVigentes} {otrasVigentes === 1 ? "alarma vigente" : "alarmas vigentes"} que no
                  {otrasVigentes === 1 ? " está" : " están"} pendientes aquí (ya reconocidas o alertas de presión de la última
                  simulación): véalas en el mapa.
                </p>
              ) : (
                <p className="mt-1">Las nuevas aparecerán aquí, ordenadas por prioridad.</p>
              )}
            </>
          ) : filtro === "reconocidas" ? (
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
          {visibles.map((a) => {
            const ackAt = acks[a.id];
            const tone =
              a.severidad === "critical"
                ? "text-status-alarm"
                : a.severidad === "warning"
                  ? "text-status-warning"
                  : "text-fg-muted";
            return (
              <li
                key={a.id}
                className={`grid grid-cols-[44px_minmax(0,1fr)] gap-x-3.5 border-b border-surface-raised px-4 py-3 last:border-b-0 ${
                  ackAt ? "text-fg-muted" : ""
                }`}
              >
                <PriorityBadge severidad={a.severidad} blinking={!ackAt && a.severidad !== "info"} />
                {/* El texto y las acciones comparten columna: si no caben en una línea,
                    las acciones bajan alineadas con el texto, no bajo el cuadro de prioridad. */}
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-2.5">
                  <div className="min-w-0 flex-1 basis-72">
                    <div className="flex flex-wrap items-baseline gap-x-2.5">
                      <h2 className={`text-[17px] text-fg ${ackAt ? "font-semibold" : "font-bold"}`}>
                        {TIPO_NOMBRE[a.tipo] ?? nombreTipoAlerta(a.tipo)}
                      </h2>
                      <span className="font-mono text-[13px] text-fg-muted">{a.nodo_id}</span>
                      <span className="text-[13px] text-fg-subtle">{timeAgo(a.creada_en)}</span>
                    </div>
                    <p className={`mt-0.5 ${ackAt ? "" : tone}`}>{a.descripcion}</p>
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
                      onClick={() => irAlActivo(a)}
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
